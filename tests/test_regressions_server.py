"""
test_regressions_server.py — past server-side bugs, each pinned as a test
========================================================================
Every check names the bug it guards (B-numbers from the bug catalogue built
on 17 Dec 2026). The app runs through the Flask test client against a
throwaway database built from tests/fixtures (the production schema plus the
exercise catalogue, no history), so the full request path runs — profile
gate, CSRF check, view — and tracker.db is never opened.

  B20  home "Last session" card read the legacy tables (showed a July cardio
       session over a newer gym session)
  B21  a muscle group in neither taxonomy list is unreachable from /train
  B25  ACTUAL_TODAY must be the 4 AM training day, in the exact form sw.js
       rewrites offline
  B26  log-set: unknown exercise was a 500 the client retried forever; values
       were not range-checked
  B27  CSRF covered POST only (DELETE /api/gym/exercise/<id> was open)
  B28  coverage strip dropped a group whose exercises were all Fa Jin /
       disabled / archived
  B29  Fa Jin card read "LAST NEVER"; a timed Fa Jin lost its own target
  B31  a set queued before the 4 AM rollover and synced after lands on the
       day it was lifted
  B32  /api/gym/log-cardio rolled back its newly created exercise row
  B76  Stats' "Exercise Bank" button opened Train (it linked /train), and the
       legacy /exercises URL redirected to Train too (19 Dec 2026)
  B77-B80  The fatigue review (20 Dec 2026): the picker clock on 40 h, the load
       sheet ignoring live warm-up tags, back-dated stamps read 11 h late, and
       learning reading the future. Pinned in tests/browser/test_fatigue_ui.py,
       tests/test_fatigue_regressions.py and tests/test_train_backdate_endpoints.py.
  B84-B97  Muay Thai combo practice (20 Dec 2026): the live session's frozen
       clock and over-credited skip, then the review of the Yant page. Pinned in
       tests/test_mt_regressions.py, tests/js/mt_engine.test.js (via
       tests/test_mt_engine.py) and tests/browser/test_muay_thai.py.

Run:
    TZ=Australia/Melbourne python -m tests.test_regressions_server
"""
import json
import re
import time
from datetime import datetime, timedelta

from tests.browser.harness import build_db, check, db, done, ex_where, reset_gym, REPO  # noqa: F401

from gymtracker import app as app_mod
from gymtracker import gym_bank
from gymtracker.app import app
from gymtracker.gym_bank import training_today

CSRF = 'test-csrf-token'


def client(csrf=True):
    c = app.test_client()
    with c.session_transaction() as s:
        s['profile_id'] = 1
        if csrf:
            s['csrf_token'] = CSRF
    return c


def post(c, url, body, token=CSRF):
    h = {'X-CSRF-Token': token} if token else {}
    return c.post(url, json=body, headers=h)


class Capture:
    """Swap app.render_template for one that records the context."""
    def __enter__(self):
        self.orig = app_mod.render_template
        self.calls = []

        def fake(name, **kw):
            self.calls.append((name, kw))
            return ''
        app_mod.render_template = fake
        return self

    def __exit__(self, *a):
        app_mod.render_template = self.orig


def train_ctx(path='/train?ui=classic'):
    with Capture() as cap:
        r = client().get(path)
    assert r.status_code == 200, r.status_code
    return cap.calls[-1][1]


def b20_last_session():
    print("\n[B20] home 'Last session' reads gym_sessions, not the legacy tables")
    reset_gym()
    t1 = ex_where("tier = 1 AND tracking_type = 'weight_reps'")
    c = db()
    sid = c.execute("INSERT INTO gym_sessions (performed_at, finished) VALUES ('2026-10-12 09:02:00', 1)").lastrowid
    for i in range(3):
        c.execute("INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, recorded_at, session_id) "
                  "VALUES (?, 60, 1, 5, ?, ?)", (t1, '2026-10-12 09:%02d:00' % (5 + i), sid))
    c.commit()
    name = c.execute("SELECT name FROM gym_exercises WHERE id = ?", (t1,)).fetchone()['name']
    c.close()
    legacy = {'id': 82, 'type': 'cardio', 'date': '2026-07-18', 'cardio_name': 'Stairmaster',
              'exercise_names': [], 'total_sets': 0, 'total_volume': 0}
    r = gym_bank.get_last_session_multisource(1, legacy_fallback=legacy)
    check("B20 the newer gym session wins over the July legacy cardio row",
          r and r.get('date') == '2026-10-12' and r.get('type') == 'gym', r)
    check("B20 …and it names the lift that was done", r and name in (r.get('exercise_names') or []), r)
    reset_gym()
    r = gym_bank.get_last_session_multisource(1, legacy_fallback=legacy)
    check("B20 with no gym session the legacy row is the answer",
          r and r.get('cardio_name') == 'Stairmaster' and r.get('date') == '2026-07-18', r)


def _unreachable(tree):
    """Groups holding loggable (enabled, live, non-Fa-Jin) work that /train renders nowhere."""
    shown = set(app_mod._GYM_PRIMARY_MUSCLES + app_mod._GYM_CONSTANT_MUSCLES)
    out = []
    for g in tree:
        live = [e for fn in g['functions'] for e in fn['exercises']
                if e.get('is_enabled') and not e.get('archived_at') and e['tier'] != 4]
        if live and g['key'] not in shown:
            out.append(g['key'])
    return out


def b21_taxonomy():
    print("\n[B21] every loggable group is reachable from /train")
    check("B21 the catalogue has no group /train cannot render",
          _unreachable(gym_bank.get_gym_bank_grouped()) == [], _unreachable(gym_bank.get_gym_bank_grouped()))
    c = db()
    c.execute("INSERT INTO gym_exercises (name, tier, muscle_group, tracking_type) VALUES ('Teep drill', 3, 'muay_thai', 'reps')")
    c.commit()
    c.close()
    flagged = _unreachable(gym_bank.get_gym_bank_grouped())
    check("B21 …and the check flags a drill filed under muay_thai (the original bug)", 'muay_thai' in flagged, flagged)
    c = db()
    c.execute("DELETE FROM gym_exercises WHERE name = 'Teep drill'")
    c.commit()
    c.close()


def b25_actual_today_form():
    print("\n[B25] ACTUAL_TODAY is the training day, in the form sw.js rewrites")
    sw = open(REPO + '/static/js/sw.js').read()
    m = re.search(r"html\.match\(/(.+?)/\)", sw)
    check("B25 sw.js still carries its ACTUAL_TODAY regex", bool(m))
    rx = re.compile(m.group(1).replace('\\d', r'\d')) if m else None
    for path in ('/train?ui=classic', '/train?ui=cockpit', '/train/past'):
        html = client().get(path).get_data(as_text=True)
        hit = rx.search(html) if rx else None
        check("B25 %s: sw.js's regex finds ACTUAL_TODAY in the page" % path, bool(hit))
        check("B25 %s: …and it is the training day" % path, bool(hit) and hit.group(1) == training_today(),
              hit and hit.group(1))


def b26_log_set_validation():
    print("\n[B26] log-set rejects bad input with a 4xx the outbox drops (never a 5xx it retries)")
    reset_gym()
    c = client()
    wr = ex_where("tracking_type = 'weight_reps'")
    tm = ex_where("tracking_type = 'time'")
    cases = [
        ("unknown exercise → 404", {'exercise_id': 999999, 'reps': 5}, 404, 'Exercise not found'),
        ("negative weight → 400", {'exercise_id': wr, 'weight_kg': -1, 'reps': 5}, 400, 'weight out of range'),
        ("1001 kg → 400", {'exercise_id': wr, 'weight_kg': 1001, 'reps': 5}, 400, 'weight out of range'),
        ("1001 reps → 400", {'exercise_id': wr, 'weight_kg': 20, 'reps': 1001}, 400, 'reps out of range'),
        ("0 reps on weight_reps → 400", {'exercise_id': wr, 'weight_kg': 20, 'reps': 0}, 400, 'reps required'),
        ("a day-long hold → 400", {'exercise_id': tm, 'duration_s': 86401}, 400, 'duration out of range'),
        ("a timed set with no time → 400", {'exercise_id': tm}, 400, 'duration required'),
        ("a future date → 400", {'exercise_id': wr, 'weight_kg': 20, 'reps': 5, 'date': '2999-01-01'}, 400, None),
        ("no exercise_id → 400", {'reps': 5}, 400, 'Missing exercise_id'),
    ]
    for label, body, status, err in cases:
        r = post(c, '/api/gym/log-set', body)
        j = r.get_json() or {}
        check("B26 " + label, r.status_code == status and (err is None or j.get('error') == err),
              (r.status_code, j.get('error')))
    n = db().execute("SELECT COUNT(*) FROM gym_progression").fetchone()[0]
    check("B26 none of the rejected sets was stored", n == 0, n)
    cardio = ex_where("tracking_type = 'cardio'")
    r = post(c, '/api/gym/log-set', {'exercise_id': cardio, 'duration_s': 600, 'setting': 'x' * 100})
    row = db().execute("SELECT setting FROM gym_progression ORDER BY id DESC LIMIT 1").fetchone()
    check("B26 an over-long cardio setting is clipped to 60 chars, not rejected",
          r.status_code == 200 and row and len(row['setting']) == 60, (r.status_code, row and row['setting']))
    reset_gym()


def b27_csrf_all_methods():
    print("\n[B27] the CSRF check covers every mutating method")
    victim = ex_where("tier = 3")
    r = client().open('/api/gym/exercise/%d' % victim, method='DELETE')
    check("B27 DELETE with no token → 403", r.status_code == 403, r.status_code)
    # No route takes PUT/PATCH today (routing would answer 405 first, and an
    # unmatched request has endpoint None, which is exempt), so bind a real
    # mutating rule onto the request and call the guard: a future PUT/PATCH
    # route must not arrive unprotected.
    from flask import request as frequest, session as fsession
    from werkzeug.exceptions import Forbidden
    rule = next(r for r in app.url_map.iter_rules() if r.endpoint == 'api_gym_exercise_update')
    for method in ('PUT', 'PATCH'):
        with app.test_request_context('/api/gym/exercise/%d' % victim, method=method):
            frequest.url_rule, frequest.routing_exception = rule, None
            fsession['csrf_token'] = CSRF
            fsession['profile_id'] = 1
            try:
                app_mod.require_profile()
                ok = False
            except Forbidden:
                ok = True
        check("B27 the guard refuses %s with no token" % method, ok)
    r = client().open('/api/gym/exercise/%d' % victim, method='DELETE', headers={'X-CSRF-Token': 'wrong'})
    check("B27 DELETE with a wrong token → 403", r.status_code == 403, r.status_code)
    alive = db().execute("SELECT 1 FROM gym_exercises WHERE id = ?", (victim,)).fetchone()
    check("B27 …and the exercise is still there", alive is not None)
    r = post(client(), '/api/gym/log-set', {'exercise_id': victim, 'reps': 5}, token=None)
    check("B27 POST log-set with no token → 403", r.status_code == 403, r.status_code)


def b28_coverage_keeps_every_group():
    print("\n[B28] the coverage strip keeps a group with nothing pickable in it")
    c = db()
    saved = [dict(r) for r in c.execute(
        "SELECT id, is_enabled FROM gym_exercises WHERE muscle_group = 'core' AND tier != 4")]
    c.execute("UPDATE gym_exercises SET is_enabled = 0 WHERE muscle_group = 'core' AND tier != 4")
    c.commit()
    c.close()
    try:
        kw = train_ctx()
        keys = [r['key'] for r in kw['coverage']]
        check("B28 every coverage group is present, in order", keys == app_mod._GYM_COVERAGE_ORDER, keys)
        core = [r for r in kw['coverage'] if r['key'] == 'core']
        check("B28 the emptied core row renders as never-hit with no functions",
              core and core[0]['days_since'] is None and core[0]['functions'] == [], core)
        check("B28 …and is still an every-session group", core and core[0]['every_session'] is True)
    finally:
        c = db()
        for r in saved:
            c.execute("UPDATE gym_exercises SET is_enabled = ? WHERE id = ?", (r['is_enabled'], r['id']))
        c.commit()
        c.close()


def _local_noon_utc(days_ago):
    d = datetime.strptime(training_today(), '%Y-%m-%d') - timedelta(days=days_ago)
    local = d.replace(hour=12)
    return datetime.utcfromtimestamp(time.mktime(local.timetuple())).strftime('%Y-%m-%d %H:%M:%S')


def b29_fajin_projection():
    print("\n[B29] Fa Jin cards carry their own recency and target")
    reset_gym()
    c = db()
    fj_reps = c.execute("SELECT id FROM gym_exercises WHERE tier = 4 AND is_enabled = 1 AND tracking_type = 'reps' "
                        "ORDER BY id LIMIT 1").fetchone()
    fj_time = c.execute("SELECT id, engagement FROM gym_exercises WHERE tier = 4 AND is_enabled = 1 "
                        "AND tracking_type = 'time' ORDER BY id LIMIT 1").fetchone()
    added = []
    if fj_reps is None:
        fj_reps_id = c.execute("INSERT INTO gym_exercises (name, tier, muscle_group, tracking_type) "
                               "VALUES ('Test FJ reps', 4, 'core', 'reps')").lastrowid
        added.append(fj_reps_id)
    else:
        fj_reps_id = fj_reps['id']
    if fj_time is None:
        fj_time_id = c.execute("INSERT INTO gym_exercises (name, tier, muscle_group, tracking_type, engagement) "
                               "VALUES ('Test FJ hold', 4, 'core', 'time', '{\"target_s\": 45}')").lastrowid
        added.append(fj_time_id)
        old_eng = None
    else:
        fj_time_id, old_eng = fj_time['id'], fj_time['engagement']
        eng = json.loads(old_eng or '{}')
        eng['target_s'] = 45
        c.execute("UPDATE gym_exercises SET engagement = ? WHERE id = ?", (json.dumps(eng), fj_time_id))
    sid = c.execute("INSERT INTO gym_sessions (performed_at, finished) VALUES (?, 1)", (_local_noon_utc(3),)).lastrowid
    c.execute("INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, recorded_at, session_id) "
              "VALUES (?, 0, 1, 8, ?, ?)", (fj_reps_id, _local_noon_utc(3), sid))
    c.commit()
    c.close()
    try:
        kw = train_ctx()
        by = {e['id']: e for e in kw['fajin']}
        check("B29 a Fa Jin logged 3 training days ago reads days_since 3 (not LAST NEVER)",
              fj_reps_id in by and by[fj_reps_id].get('days_since') == 3, by.get(fj_reps_id, {}).get('days_since'))
        eng = (by.get(fj_time_id) or {}).get('engagement') or {}
        if isinstance(eng, str):
            eng = json.loads(eng or '{}')
        check("B29 a timed Fa Jin keeps its own 45 s target", eng.get('target_s') == 45, eng)
    finally:
        c = db()
        for i in added:
            c.execute("DELETE FROM gym_exercises WHERE id = ?", (i,))
        if old_eng is not None:
            c.execute("UPDATE gym_exercises SET engagement = ? WHERE id = ?", (old_eng, fj_time_id))
        c.commit()
        c.close()
        reset_gym()


def b31_rollover_queued_set():
    print("\n[B31] a set lifted before the 4 AM rollover and synced after keeps its day")
    reset_gym()
    today = training_today()
    yday = (datetime.strptime(today, '%Y-%m-%d') - timedelta(days=1)).strftime('%Y-%m-%d')
    lifted = datetime.strptime(today, '%Y-%m-%d').replace(hour=3, minute=30)   # 03:30 local = yesterday's training day
    ts_ms = int(time.mktime(lifted.timetuple()) * 1000)
    wr = ex_where("tracking_type = 'weight_reps'")
    r = post(client(), '/api/gym/log-set', {'exercise_id': wr, 'weight_kg': 40, 'reps': 8,
                                            'client_id': 'rollover-test-0001', 'client_ts': ts_ms})
    j = r.get_json() or {}
    check("B31 the response day is yesterday's training day", r.status_code == 200 and j.get('day') == yday,
          (r.status_code, j.get('day')))
    row = db().execute("SELECT p.recorded_at, s.performed_at FROM gym_progression p "
                       "JOIN gym_sessions s ON s.id = p.session_id WHERE p.client_id = 'rollover-test-0001'").fetchone()
    day_of = lambda utc: gym_bank._training_day_of(utc) if hasattr(gym_bank, '_training_day_of') else None  # noqa: E731
    stamped = datetime.utcfromtimestamp(ts_ms / 1000).strftime('%Y-%m-%d %H:%M:%S')
    check("B31 the row keeps the time it was lifted", row and row['recorded_at'] == stamped, row and dict(row))
    live_today = gym_bank.get_live_session_state()
    live_yday = gym_bank.get_live_session_state(yday)
    check("B31 the set is in yesterday's session, not today's",
          len(live_yday.get('sets') or []) == 1 and len(live_today.get('sets') or []) == 0,
          (len(live_yday.get('sets') or []), len(live_today.get('sets') or [])))
    del day_of
    reset_gym()


def b32_log_cardio_commits():
    print("\n[B32] /api/gym/log-cardio keeps the exercise row it creates")
    r = post(client(), '/api/gym/log-cardio', {'exercise_name': 'Regression Row Erg', 'duration_min': 12})
    check("B32 log-cardio → 200", r.status_code == 200, (r.status_code, r.get_data(as_text=True)[:200]))
    c = db()
    ex = c.execute("SELECT id FROM exercises WHERE name = 'Regression Row Erg'").fetchone()
    check("B32 the new cardio exercise row survived", ex is not None)
    tables = {t['name'] for t in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if ex is not None and 'session_cardio' in tables:
        n = c.execute("SELECT COUNT(*) FROM session_cardio WHERE exercise_id = ?", (ex['id'],)).fetchone()[0]
        check("B32 …and the logged cardio entry points at it", n == 1, n)
    c.close()


def b76_exercise_bank_links():
    print("\n[B76] the Exercise Bank button and URLs open the bank, not Train")
    html = client().get('/analytics').get_data(as_text=True)
    m = re.search(r'<a\s[^>]*href="([^"]+)"[^>]*>\s*Exercise Bank', html)
    check("B76 Stats has an Exercise Bank button", m is not None)
    check("B76 …and it opens /exercise-db", bool(m) and m.group(1) == '/exercise-db', m and m.group(1))
    for path in ('/exercises', '/exercise-bank'):
        r = client().get(path)
        check("B76 %s redirects to the bank" % path, r.status_code in (301, 302) and r.headers.get('Location', '').endswith('/exercise-db'),
              (r.status_code, r.headers.get('Location')))
    check("B76 the bank page itself renders", client().get('/exercise-db').status_code == 200)


def main():
    build_db()
    b20_last_session()
    b21_taxonomy()
    b25_actual_today_form()
    b26_log_set_validation()
    b27_csrf_all_methods()
    b28_coverage_keeps_every_group()
    b29_fajin_projection()
    b31_rollover_queued_set()
    b32_log_cardio_commits()
    b76_exercise_bank_links()
    done()


if __name__ == '__main__':
    main()
