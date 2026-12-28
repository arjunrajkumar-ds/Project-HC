"""
test_stretch_db.py — Stage A + G (docs/PLAN-stretch-module.md § 10, § 16.6)

  * seed: 3 presets, 17/19/21 steps, 690/870/1455 s; re-seed is idempotent and leaves customs alone
  * multiplier: statics scale (round to 5, clamp 10–300), dynamics don't unless scale_dynamic
  * custom CRUD: presets read-only, duplicate keeps steps, ownership enforced
  * session: snapshot frozen against later edits; steps upsert on ord; finish → actual_s
  * streak rule (S19): finished and ≥ 50% non-skipped
  * settings: resolution order, validation, cross-rules, audit log, defaults == constants
  * ML: features deterministic, snapshot idempotent, export respects consent

Run:
    TZ=Australia/Melbourne python -m tests.test_stretch_db
"""
import json
import os
import sys
import tempfile

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

_fd, _DB = tempfile.mkstemp(suffix='.db')
os.close(_fd)
os.environ['GYMTRACKER_DB'] = _DB

from gymtracker import database  # noqa: E402
database.DB_PATH = _DB
from gymtracker import stretch_db as S, settings as ST  # noqa: E402
from gymtracker.ml import features as F  # noqa: E402

FAILS = []


def check(label, cond):
    print(("  ok  — " if cond else "  FAIL — ") + label)
    if not cond:
        FAILS.append(label)


def boot():
    c = database.get_db()
    c.execute("""CREATE TABLE IF NOT EXISTS profile_capabilities (profile_id INTEGER NOT NULL,
                 capability_key TEXT NOT NULL, granted_at TEXT, PRIMARY KEY (profile_id, capability_key))""")
    ST.ensure_schema(c)
    S.init_stretch(c)
    c.close()


def t_seed():
    print('seed')
    boot()
    rs = {r['slug']: r for r in S.list_routines(1)}
    check('3 presets', set(rs) == {'mt_warmup', 'mt_cooldown', 'mt_recovery'})
    check('step counts 17/19/21', [len(rs[k]['steps']) for k in ('mt_warmup', 'mt_cooldown', 'mt_recovery')] == [17, 19, 21])
    check('totals 690/870/1455', [rs[k]['total_s'] for k in ('mt_warmup', 'mt_cooldown', 'mt_recovery')] == [690, 870, 1455])
    c = database.get_db()
    check('35 moves', c.execute('SELECT COUNT(*) FROM stretch_moves').fetchone()[0] == 35)
    check('12 areas', c.execute('SELECT COUNT(*) FROM stretch_areas').fetchone()[0] == 12)
    check('every move has a primary area', c.execute(
        'SELECT COUNT(*) FROM stretch_moves m WHERE NOT EXISTS (SELECT 1 FROM stretch_move_areas a WHERE a.move_id=m.id AND a.weight>=1)').fetchone()[0] == 0)
    caps = {(r[0], r[1]) for r in c.execute('SELECT profile_id, capability_key FROM profile_capabilities')}
    check('stretch+admin granted to 1 only', caps == {(1, 'stretch'), (1, 'admin')})
    c.close()
    cool = rs['mt_cooldown']
    check('cooldown goes to the floor exactly once', sum(1 for s in cool['steps'] if s['to_floor']) == 1)


def t_multiplier():
    print('multiplier')
    check('static scales 30×1.25 → 40 (round 5)', S.effective_hold(30, 'static', 1.25) == 40)
    check('static clamps low', S.effective_hold(10, 'static', 0.5) == 10)
    check('static clamps high', S.effective_hold(200, 'static', 2.0) == 300)
    check('dynamic unscaled by default', S.effective_hold(30, 'dynamic', 2.0) == 30)
    check('dynamic scales when asked', S.effective_hold(30, 'dynamic', 2.0, True) == 60)
    w1 = S.get_routine('mt_warmup', 1, 1.0)['total_s']
    w2 = S.get_routine('mt_warmup', 1, 1.5)['total_s']
    check('warm-up (all dynamic) unchanged by multiplier', w1 == w2)
    c1 = S.get_routine('mt_cooldown', 1, 1.0)['total_s']
    c2 = S.get_routine('mt_cooldown', 1, 1.5)['total_s']
    check('cooldown longer at 1.5×', c2 > c1)


def t_custom():
    print('custom')
    cool = S.get_routine('mt_cooldown', 1)
    try:
        S.save_routine(1, 'x', 'custom', [dict(move_id=cool['steps'][0]['move_id'], side='both', duration_s=30)], cool['id'])
        check('preset edit refused', False)
    except S.StretchError:
        check('preset edit refused', True)
    nid = S.duplicate_routine(1, cool['id'])
    d = S.get_routine(nid, 1)
    check('duplicate keeps steps', len(d['steps']) == 19 and d['total_s'] == 870 and not d['is_preset'])
    check('other profile cannot see custom', S.get_routine(nid, 2) is None)
    try:
        S.save_routine(2, 'hack', 'custom', [dict(move_id=d['steps'][0]['move_id'], side='both', duration_s=30)], nid)
        check('ownership enforced', False)
    except S.StretchError:
        check('ownership enforced', True)
    for bad in (4, 301):
        try:
            S.save_routine(1, 'b', 'custom', [dict(move_id=d['steps'][0]['move_id'], side='both', duration_s=bad)])
            check('hold %d rejected' % bad, False)
        except S.StretchError:
            check('hold %d rejected' % bad, True)
    mid = S.save_move(1, dict(name='Banded shoulder dislocates', position='standing', kind='dynamic', default_s=30,
                              areas=['shoulders', 'nope']))
    mv = [m for m in S.list_moves(1) if m['id'] == mid][0]
    check('custom move: unknown areas dropped', [a['area'] for a in mv['areas']] == ['shoulders'])
    check('custom move hidden from profile 2', all(m['id'] != mid for m in S.list_moves(2)))
    # reseed leaves custom alone
    c = database.get_db()
    S.seed_presets(c)
    c.close()
    check('reseed keeps custom routine', S.get_routine(nid, 1) is not None and len(S.get_routine(nid, 1)['steps']) == 19)
    return nid


def t_session(nid):
    print('session')
    sid = S.start_session(1, nid, '2026-12-26', 1.0, client_id='c-1')
    check('start idempotent on client_id', S.start_session(1, nid, '2026-12-26', client_id='c-1') == sid)
    check('open session found', S.open_session_for(1, '2026-12-26') == sid)
    # edit routine after start → snapshot unchanged
    r = S.get_routine(nid, 1)
    S.save_routine(1, r['name'], r['type'], [dict(move_id=r['steps'][0]['move_id'], side='both', duration_s=20)], nid)
    s = S.get_session(sid, 1)
    check('snapshot frozen (19 steps)', len(s['snapshot']['steps']) == 19)
    for st in s['snapshot']['steps']:
        out = 'skipped' if st['ord'] in (0, 1) else 'done'
        S.log_step(sid, 1, st['ord'], st['hold_s'], 0 if out == 'skipped' else st['hold_s'], out,
                   'pain' if st['ord'] == 5 else None)
    S.log_step(sid, 1, 2, s['snapshot']['steps'][2]['hold_s'], s['snapshot']['steps'][2]['hold_s'] + 10, 'extended')
    check('step upsert on ord', len(S.get_session(sid, 1)['steps']) == 19)
    S.log_events(sid, 1, [dict(ord=0, ts_ms=1, event='start', client_id='e1'), dict(ord=0, ts_ms=2, event='skip', client_id='e2'),
                          dict(ord=0, ts_ms=2, event='skip', client_id='e2'), dict(ord=0, ts_ms=3, event='bogus')])
    c = database.get_db()
    check('events dedupe + filter', c.execute('SELECT COUNT(*) FROM stretch_step_events WHERE session_id=?', (sid,)).fetchone()[0] == 2)
    c.close()
    S.save_ratings(sid, 1, 'pre', {'hip_flexors': 2, 'glutes': 2})
    try:
        S.save_ratings(sid, 1, 'post', {'glutes': 9})
        check('rating range enforced', False)
    except S.StretchError:
        check('rating range enforced', True)
    fin = S.finish_session(sid, 1, notes='good', ratings={'hip_flexors': 4, 'glutes': 3}, feel='sore', context='post-training')
    check('finished', fin['status'] == 'finished' and fin['actual_s'] > 0)
    try:
        S.log_step(sid, 1, 0, 30, 30, 'done')
        check('closed session refuses steps', False)
    except S.StretchError:
        check('closed session refuses steps', True)
    check('counts for streak (17/19 done)', S.counts_for_streak(fin))
    days = S.stretch_days(1, '2026-12-20', '2026-12-27')
    check('stretch_days has the date', '2026-12-26' in days)
    check('profile 2 has none', S.stretch_days(2, '2026-12-20', '2026-12-27') == {})
    # mostly-skipped session doesn't count
    sid2 = S.start_session(1, S.get_routine('mt_cooldown', 1)['id'], '2026-12-25')  # 19 steps; nid was cut to 1
    s2 = S.get_session(sid2, 1)
    S.log_step(sid2, 1, 0, s2['snapshot']['steps'][0]['hold_s'], 20, 'done')
    S.finish_session(sid2, 1)
    check('mostly-skipped session excluded from streak', '2026-12-25' not in S.stretch_days(1, '2026-12-20', '2026-12-27', streak_only=True))
    check('…but still shown on the calendar', '2026-12-25' in S.stretch_days(1, '2026-12-20', '2026-12-27'))
    return sid


def t_settings():
    print('settings')
    check('default', ST.resolve('stretch.hold_multiplier', 1) == (1.0, 'default'))
    ST.set_setting('stretch.hold_multiplier', 'global', 1.1, 1)
    check('global', ST.resolve('stretch.hold_multiplier', 1) == (1.1, 'global'))
    ST.set_setting('stretch.hold_multiplier', 2, '1.25', 1)
    check('profile beats global', ST.resolve('stretch.hold_multiplier', 2) == (1.25, 'profile'))
    check('other profile still global', ST.resolve('stretch.hold_multiplier', 3) == (1.1, 'global'))
    ST.reset_setting('stretch.hold_multiplier', 2, 1)
    check('reset falls back', ST.resolve('stretch.hold_multiplier', 2) == (1.1, 'global'))
    for k, v, sc in [('stretch.hold_multiplier', 9, 'global'), ('nope', 1, 'global'), ('cycle.hours', 48, 2),
                     ('stretch.voice', True, 'global'), ('stretch.sound', 'loud', 'global')]:
        try:
            ST.set_setting(k, sc, v)
            check('rejects %s=%r@%s' % (k, v, sc), False)
        except ST.SettingError:
            check('rejects %s=%r@%s' % (k, v, sc), True)
    try:
        ST.set_setting('fatigue.ready', 'global', 70)
        check('cross-rule ready<loaded', False)
    except ST.SettingError:
        check('cross-rule ready<loaded', True)
    check('audit log written', len(ST.recent_log()) >= 3)
    check('bool coercion', ST.set_setting('stretch.auto_advance', 1, 'off') is False)
    # defaults equal the constants they replace
    from gymtracker import gym_bank, accumulation, fatigue
    from gymtracker.programs import cycle
    pairs = [('day.rollover_hour', gym_bank.ROLLOVER_HOUR), ('day.backdate_hour', gym_bank.BACKDATE_HOUR),
             ('cycle.hours', cycle.CYCLE_HOURS), ('cycle.overdue_cap', cycle.OVERDUE_CAP),
             ('cycle.support_sets', cycle.SUPPORT_SETS), ('cycle.score_tie', cycle.SCORE_TIE),
             ('ladder.mastery', accumulation.MASTERY), ('ladder.fajin_target', accumulation.FAJIN_TARGET),
             ('ladder.min_rungs', accumulation.MIN_RUNGS), ('fatigue.warm_weight', fatigue.WARM),
             ('fatigue.ready', fatigue.READY), ('fatigue.loaded', fatigue.LOADED),
             ('fatigue.checkin_ttl_h', fatigue.CHECKIN_TTL_H),
             ('fatigue.learn_rate', database.FATIGUE_LEARN_RATE),
             ('fatigue.recovery_min_factor', database.FATIGUE_RECOVERY_MIN_FACTOR),
             ('fatigue.recovery_max_factor', database.FATIGUE_RECOVERY_MAX_FACTOR)]
    for k, const in pairs:
        check('default %s == %r' % (k, const), ST.SETTINGS[k]['default'] == const)


def t_live():
    print('live settings (B2)')
    from gymtracker import gym_bank, accumulation
    from gymtracker.programs import cycle
    ST.apply_live()
    check('empty table → constants unchanged', cycle.CYCLE_HOURS == 48 and gym_bank.ROLLOVER_HOUR == 4 and accumulation.MASTERY == 5)
    ST.set_setting('cycle.hours', 'global', 40)
    ST.set_setting('day.rollover_hour', 'global', 3)
    ST.apply_live()
    check('cycle.hours live', cycle.CYCLE_HOURS == 40 and cycle.LABEL == '40-hour cycle')
    check('rollover live + TODAY_SQL rebuilt', gym_bank.ROLLOVER_HOUR == 3 and "'-3 hours'" in gym_bank.TODAY_SQL)
    ST.reset_setting('cycle.hours', 'global'); ST.reset_setting('day.rollover_hour', 'global'); ST.apply_live()
    check('reset restores', cycle.CYCLE_HOURS == 48 and "'-4 hours'" in gym_bank.TODAY_SQL)


def t_ml(sid):
    print('ml')
    c = database.get_db()
    a = F.build_session_features(c, sid)
    b = F.build_session_features(c, sid)
    c.close()
    check('features deterministic', json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True))
    check('delta computed', a['delta__hip_flexors'] == 2 and a['delta__glutes'] == 1)
    check('pain counted on some area', sum(v for k, v in a.items() if k.startswith('pain__')) >= 1)
    check('skip_rate 2/19', a['skip_rate'] == round(2 / 19, 3))
    n1 = F.backfill()
    n2 = F.backfill()
    c = database.get_db()
    check('backfill idempotent', n1 == n2 and c.execute('SELECT COUNT(*) FROM ml_feature_snapshots').fetchone()[0] == n1)
    c.close()
    check('export blocked without consent', F.export_rows() == [])
    F.set_consent(1, export=True)
    check('export after consent', len(F.export_rows()) == n1)
    F.set_consent(1, collect=False)
    sid3 = S.start_session(1, S.get_routine('mt_warmup', 1)['id'], '2026-12-24')
    S.finish_session(sid3, 1)
    c = database.get_db()
    check('collect=0 → no snapshot', c.execute(
        "SELECT COUNT(*) FROM ml_feature_snapshots WHERE entity_id=?", (sid3,)).fetchone()[0] == 0)
    c.close()


if __name__ == '__main__':
    try:
        t_seed()
        t_multiplier()
        nid = t_custom()
        sid = t_session(nid)
        t_settings()
        t_live()
        t_ml(sid)
    finally:
        os.unlink(_DB)
    print('\n%d failure(s)' % len(FAILS))
    sys.exit(1 if FAILS else 0)
