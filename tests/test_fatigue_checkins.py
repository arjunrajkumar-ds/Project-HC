"""
test_fatigue_checkins.py — one-tap check-ins that lapse, and the data they keep (D69)
=====================================================================================
  * A check-in is fresh / normal / sore, one per group per training day.
    Sore stretches the group's drain 15%, fresh shortens it 15%, from the
    moment it is made, for 72 h or until the group's next working T1 (or its
    next check-in), whichever comes first. Nothing compounds, and the past is
    never redrawn.
  * Every answer is stored in gym_checkins with the model's view the moment
    before it counted (load, freshness, time since the work, the week's
    ratio, the drain time in force), and later labelled with the next T1's
    performance: the data a learner can fit.
  * The old D46 check-ins (permanent +/-15% nudges that multiplied) are no
    longer read; on first run they are copied into gym_checkins as labels.

Run:
    TZ=Australia/Melbourne python -m tests.test_fatigue_checkins
"""
import os
import sqlite3
import sys
import tempfile
import time
from datetime import date, datetime, timedelta

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

os.environ['TZ'] = os.environ.get('TRAIN_TEST_TZ', 'Australia/Melbourne')
try:
    time.tzset()
except AttributeError:
    pass

_fd, _DB = tempfile.mkstemp(suffix='.db')
os.close(_fd)
os.environ['GYMTRACKER_DB'] = _DB

from gymtracker import gym_bank                    # noqa: E402
gym_bank.DB_PATH = _DB
from gymtracker import database                    # noqa: E402
database.DB_PATH = _DB
assert not gym_bank.DB_PATH.endswith('tracker.db') and not database.DB_PATH.endswith('tracker.db')
from gymtracker import fatigue as fz, programs     # noqa: E402
from gymtracker.app import app, api_gym_fatigue_checkin, api_gym_fatigue_checkins, api_gym_fatigue_series   # noqa: E402

FAILS = []


def check(label, cond, detail=''):
    print(("  ok  — " if cond else "  FAIL — ") + label + ('' if cond or not detail else '  [%s]' % (detail,)))
    if not cond:
        FAILS.append(label)


def _mkdb():
    conn = sqlite3.connect(_DB)
    conn.executescript("""
        CREATE TABLE gym_sessions (id INTEGER PRIMARY KEY AUTOINCREMENT,
            performed_at DATETIME DEFAULT CURRENT_TIMESTAMP, finished INTEGER NOT NULL DEFAULT 0, ended_at TEXT);
        CREATE TABLE gym_exercises (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,
            tier INTEGER NOT NULL, muscle_group TEXT NOT NULL, function TEXT,
            is_enabled INTEGER NOT NULL DEFAULT 1, engagement TEXT NOT NULL DEFAULT '{}', notes TEXT,
            reps_min INTEGER, reps_max INTEGER, sets INTEGER, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            is_weighted INTEGER NOT NULL DEFAULT 1, tracking_type TEXT NOT NULL DEFAULT 'weight_reps',
            archived_at TEXT, sort_order INTEGER NOT NULL DEFAULT 0, exercise_class TEXT NOT NULL DEFAULT 'strength');
        CREATE TABLE gym_functions (id INTEGER PRIMARY KEY AUTOINCREMENT, muscle_group TEXT NOT NULL,
            key TEXT NOT NULL, label TEXT NOT NULL, sort_order INTEGER NOT NULL DEFAULT 0, UNIQUE(muscle_group, key));
        CREATE TABLE gym_progression (id INTEGER PRIMARY KEY AUTOINCREMENT, exercise_id INTEGER NOT NULL,
            weight_kg REAL, sets INTEGER, reps INTEGER, successful INTEGER NOT NULL DEFAULT 1,
            recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, session_id INTEGER,
            duration_s INTEGER, distance_m INTEGER, setting TEXT);
        INSERT INTO gym_exercises (name, tier, muscle_group, function, tracking_type) VALUES
            ('Test Press', 1, 'shoulders', 'press', 'weight_reps'),
            ('BB Squat',   1, 'legs',      'compound', 'weight_reps'),
            ('Leg Ext',    3, 'legs',      'quads', 'weight_reps');
    """)
    conn.commit()
    conn.close()
    programs.ensure_schema()
    fz.ensure_schema()
    conn = sqlite3.connect(_DB)
    ids = {r[0]: r[1] for r in conn.execute("SELECT name, id FROM gym_exercises")}
    conn.close()
    return ids


def _wipe():
    conn = sqlite3.connect(_DB)
    for t in ('gym_progression', 'gym_sessions', 'gym_day_plans', 'gym_recovery_events', 'gym_checkins'):
        conn.execute("DELETE FROM %s" % t)
    conn.commit()
    conn.close()


def d(n):
    return (date.today() - timedelta(days=n)).isoformat()


def _utc(dt):
    return dt.strftime('%Y-%m-%d %H:%M:%S')


def _set(ex_id, w, reps, at, sid=None):
    conn = sqlite3.connect(_DB)
    conn.execute("INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, session_id, recorded_at) VALUES (?,?,1,?,?,?)",
                 (ex_id, w, reps, sid, _utc(at)))
    conn.commit()
    conn.close()


def _checkin_row(g, feel, at, day=None):
    conn = sqlite3.connect(_DB)
    conn.execute("INSERT INTO gym_checkins (muscle_group, day, feel, at) VALUES (?,?,?,?)", (g, day or _utc(at)[:10], feel, _utc(at)))
    conn.commit()
    conn.close()


def _session(day, rows, ids):
    """rows: (name, weight, reps) logged at 12:00 UTC + n minutes on `day`."""
    conn = sqlite3.connect(_DB)
    sid = conn.execute("INSERT INTO gym_sessions (performed_at, finished) VALUES (?, 1)", (day + ' 12:00:00',)).lastrowid
    for n, (name, w, v) in enumerate(rows):
        conn.execute("INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, session_id, recorded_at) "
                     "VALUES (?,?,1,?,?,?)", (ids[name], w, v, sid, '%s 12:%02d:00' % (day, n)))
    conn.commit()
    conn.close()
    return sid


def _call(fn, method='GET', body=None, qs=None, *a):
    with app.test_request_context(method=method, json=body, query_string=qs):
        rv = fn(*a)
    code = 200
    if isinstance(rv, tuple):
        rv, code = rv[0], rv[1]
    return rv, code


def windows_and_expiry(ids):
    print("\n[window] sore / fresh scale the drain from now, then lapse (D69)")
    _wipe()
    now = datetime.utcnow()
    for k in range(4):                                     # legs loaded: four squats 6 h ago
        _set(ids['BB Squat'], 100, 5, now - timedelta(hours=6, minutes=-k))
    base = fz.Model(now=now)
    L0, r0 = base.load('legs'), base.ready_in_h('legs')
    check("fixture: legs loaded and not ready", L0 > fz.READY and r0 > 0, (round(L0, 1), round(r0, 1)))
    snap = fz.set_checkin('legs', 'sore', now=now)
    m = fz.Model(now=now)
    check("sore: the window opens now at k = 1.15 for 72 h", m.wins['legs'] == [(m.now_h, m.now_h + 72.0, 1.15)], m.wins['legs'])
    check("…the load right now is unchanged (the past is never redrawn)", abs(m.load('legs') - L0) < 1e-9)
    check("…it drains slower from here (24 h ahead holds more)", m.load('legs', m.now_h + 24) > base.load('legs', base.now_h + 24))
    check("…ready time stretches 15% inside the window", abs(m.ready_in_h('legs') - r0 * 1.15) < 0.01, (m.ready_in_h('legs'), r0 * 1.15))
    s_base, s_sore = base.series(), m.series()
    i0 = -s_base['start_h'] // s_base['step_h']
    check("…the series' past half is identical, the future half is higher",
          s_base['groups']['legs'][:i0 + 1] == s_sore['groups']['legs'][:i0 + 1]
          and s_sore['groups']['legs'][i0 + 6] > s_base['groups']['legs'][i0 + 6])
    check("the snapshot is the model's view BEFORE the answer counted", snap['model_load'] == round(L0, 1), (snap['model_load'], L0))
    fz.set_checkin('legs', 'fresh', now=now)
    m = fz.Model(now=now)
    check("answering again replaces it (one per group per day) — fresh: k = 0.85",
          len(fz.checkin_log()) == 1 and m.wins['legs'][0][2] == 0.85 and fz.checkins()['legs'] == 'fresh')
    check("fresh: ready sooner than with no answer", m.ready_in_h('legs') < r0)

    _wipe()
    for k in range(4):
        _set(ids['BB Squat'], 100, 5, now - timedelta(hours=6, minutes=-k))
    _checkin_row('legs', 'sore', now - timedelta(hours=80))
    m = fz.Model(now=now)
    check("a check-in 80 h old has lapsed (72 h): no window in force now", 'legs' not in m.feel_now, m.feel_now)

    _wipe()
    _set(ids['BB Squat'], 100, 5, now - timedelta(hours=40))
    _checkin_row('legs', 'sore', now - timedelta(hours=30))
    _set(ids['BB Squat'], 100, 5, now - timedelta(hours=20))           # the next working T1
    m = fz.Model(now=now)
    w = m.wins['legs']
    check("the next working T1 ends the window early", len(w) == 1 and abs(w[0][1] - (m.now_h - 20)) < 1e-6 and 'legs' not in m.feel_now, w)

    _wipe()
    _set(ids['BB Squat'], 100, 5, now - timedelta(hours=40))
    _checkin_row('legs', 'sore', now - timedelta(hours=30))
    _set(ids['Leg Ext'], 40, 12, now - timedelta(hours=20))            # a T3 is not a T1
    m = fz.Model(now=now)
    check("…a T3 for the group does not end it", 'legs' in m.feel_now and m.feel_now['legs'][1] == 1.15)

    _wipe()
    _set(ids['BB Squat'], 100, 5, now - timedelta(hours=40))
    rid = None
    conn = sqlite3.connect(_DB)
    conn.execute("INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, recorded_at, phase) VALUES (?,?,1,?,?,'warm')",
                 (ids['BB Squat'], 40, 5, _utc(now - timedelta(hours=20))))
    conn.commit()
    conn.close()
    _checkin_row('legs', 'sore', now - timedelta(hours=30))
    check("…nor does a T1 warm-up (a ramp is not the next T1)", 'legs' in fz.Model(now=now).feel_now)

    _wipe()
    _set(ids['BB Squat'], 100, 5, now - timedelta(hours=40))
    _checkin_row('legs', 'sore', now - timedelta(hours=10), day=d(1))
    # Explicit day: in a Melbourne morning the UTC date of "5 h ago" is
    # yesterday's local date, which would collide with the row above.
    _checkin_row('legs', 'normal', now - timedelta(hours=5), day=d(0))
    m = fz.Model(now=now)
    check("'normal' opens no window, but ends the sore one before it",
          len(m.wins['legs']) == 1 and abs(m.wins['legs'][0][1] - (m.now_h - 5)) < 1e-6 and m.feel_now['legs'][:2] == ('normal', 1.0), (m.wins['legs'], m.feel_now))
    check("nothing compounds: a learned factor never moves on a check-in", fz.factors()['legs'] == 1.0)


def snapshot_fields(ids):
    print("\n[snapshot] each answer keeps the model's view at that moment")
    _wipe()
    now = datetime.utcnow()
    for k in range(3):
        _set(ids['Test Press'], 60, 6, now - timedelta(hours=26, minutes=-k))
    m = fz.Model(now=now)
    snap = fz.set_checkin('shoulders', 'normal', now=now)
    row = fz.checkin_log()[0]
    check("'normal' is stored too (it says the model was right)", row['feel'] == 'normal' and row['muscle_group'] == 'shoulders')
    check("model_load / fresh / ready_in_h as the model had them",
          row['model_load'] == round(m.load('shoulders'), 1) and row['model_fresh'] == round(m.fresh('shoulders'), 3)
          and row['ready_in_h'] == round(m.ready_in_h('shoulders'), 1))
    check("hours since the T1 and since direct work (~26 h)",
          abs(row['hours_since_t1'] - 25.97) < 0.1 and abs(row['hours_since_direct'] - 25.97) < 0.1, (row['hours_since_t1'], row['hours_since_direct']))
    check("the last session's volume (3 sets) and effort", row['last_volume'] == 3.0 and row['last_effort'] is not None)
    a, c, ratio, _ = m.acwr('shoulders')
    check("the week's acute : chronic", row['acute'] == a and row['chronic'] == c and row['ratio'] == ratio)
    check("the drain time in force, and the model version",
          row['recovery_h'] == round(m.rec['shoulders'], 1) and row['factor'] == 1.0 and row['model_version'] == fz.CHECKIN_MODEL_VERSION)
    check("stamped now (UTC), filed on today's training day", row['at'] == _utc(now) and row['day'] == gym_bank.training_today())
    check("outcome columns wait for the next T1", row['outcome_perf'] is None and row['outcome_session'] is None)
    check("the snapshot returned is the row stored", snap['model_load'] == row['model_load'])
    fz.set_checkin('shoulders', None)
    check("clearing removes the answer", fz.checkin_log() == [])


def outcome_labels(ids):
    print("\n[outcome] the next T1 labels the check-ins before it (filled at finish)")
    _wipe()
    _checkin_row('shoulders', 'sore', datetime.strptime(d(4) + ' 08:00:00', '%Y-%m-%d %H:%M:%S'))    # A: before the d(3) session
    _checkin_row('shoulders', 'fresh', datetime.strptime(d(7) + ' 08:00:00', '%Y-%m-%d %H:%M:%S'))   # B: before the d(6) session
    _checkin_row('shoulders', 'sore', datetime.strptime(d(12) + ' 08:00:00', '%Y-%m-%d %H:%M:%S'))   # C: before any T1 here
    for day in (d(9), d(6), d(3)):
        programs.stamp_session(_session(day, [('Test Press', 100, 5)] * 3, ids))
    conn = sqlite3.connect(_DB)
    conn.row_factory = sqlite3.Row
    rows = {r['at'][:10]: dict(r) for r in conn.execute("SELECT * FROM gym_checkins")}
    sids = [r[0] for r in conn.execute("SELECT id FROM gym_sessions ORDER BY performed_at")]
    conn.close()
    s9, s6, s3 = sids
    check("A (day 4) is labelled by the day-3 session", rows[d(4)]['outcome_session'] == s3 and abs(rows[d(4)]['outcome_perf'] - 1.0) < 1e-6, rows[d(4)])
    check("B (day 7) by the day-6 session, not a later one", rows[d(7)]['outcome_session'] == s6, rows[d(7)])
    check("C (day 12) has no comparable earlier level, so no label", rows[d(12)]['outcome_session'] is None, rows[d(12)])
    programs.stamp_session(s3)
    conn = sqlite3.connect(_DB)
    again = conn.execute("SELECT outcome_session FROM gym_checkins WHERE substr(at, 1, 10) = ?", (d(4),)).fetchone()[0]
    conn.close()
    check("re-stamping gives the same label", again == s3)


def legacy_migration(ids):
    print("\n[legacy] D46 check-ins stop compounding, and survive as labels")
    _wipe()
    conn = sqlite3.connect(_DB)
    conn.execute("DROP TABLE gym_checkins")
    conn.execute("INSERT INTO gym_recovery_events (muscle_group, day, kind, delta, note) VALUES ('back', ?, 'checkin', 0.15, 'sore')", (d(3),))
    conn.execute("INSERT INTO gym_recovery_events (muscle_group, day, kind, delta, note) VALUES ('back', ?, 'checkin', -0.15, 'fresh')", (d(2),))
    conn.commit()
    conn.close()
    fz.ensure_schema()
    log = sorted((r['day'], r['feel']) for r in fz.checkin_log())
    check("old answers copied into gym_checkins once", log == [(d(3), 'sore'), (d(2), 'fresh')] or log == sorted([(d(3), 'sore'), (d(2), 'fresh')]), log)
    check("…and no longer move the learned factor", fz.factors()['back'] == 1.0)
    fz.ensure_schema()
    check("…a second run copies nothing again", len(fz.checkin_log()) == 2)


def endpoints(ids):
    print("\n[api] /api/gym/fatigue/checkin, /checkins, /series")
    _wipe()
    now = datetime.utcnow()
    for k in range(4):
        _set(ids['BB Squat'], 100, 5, now - timedelta(hours=6, minutes=-k))
    rv, code = _call(api_gym_fatigue_checkin, 'POST', {'group': 'legs', 'feel': 'normal', 'view': 'home'})
    check("POST normal with view=home answers with the recovery overview",
          code == 200 and rv['ok'] and rv['fatigue']['now']['legs']['checkin'] == 'normal', (code, rv.get('error')))
    ov = rv['fatigue']
    check("…which carries the series, each group's now and the check-in constants",
          set(ov['groups']) >= set(fz.GROUPS) | {'systemic'} and ov['checkin_k'] == fz.CHECKIN_K and ov['checkin_ttl_h'] == 72.0
          and ov['now']['legs']['load'] > 0 and 'now_utc' in ov)
    rv, code = _call(api_gym_fatigue_checkin, 'POST', {'group': 'legs', 'feel': 'sore'})
    check("POST without view answers with the Train state", code == 200 and 'workout_so_far' in rv)
    st = rv['workout_so_far']['program']['fatigue']['groups']['legs'] if rv['workout_so_far'].get('program') else None
    check("…whose fatigue carries the window for look-ahead (k, hours left)",
          st is None or (st['checkin'] == 'sore' and st['checkin_k'] == 1.15 and 71 < st['checkin_left_h'] <= 72), st)
    rv, code = _call(api_gym_fatigue_checkin, 'POST', {'group': 'legs', 'feel': 'meh'})
    check("an unknown feel is a 400", code == 400)
    rv, code = _call(api_gym_fatigue_checkins)
    check("GET /checkins lists answers with their snapshots", code == 200 and rv['checkins'][0]['feel'] == 'sore'
          and rv['checkins'][0]['model_load'] is not None)
    with app.test_request_context(method='GET', query_string={'format': 'csv'}):
        resp = api_gym_fatigue_checkins()
    body = resp.get_data(as_text=True)
    check("…and ?format=csv downloads them", resp.mimetype == 'text/csv' and body.splitlines()[0].startswith('id,') and 'model_load' in body.splitlines()[0])
    rv, code = _call(api_gym_fatigue_series)
    check("the load sheet's series keeps its old keys", all(k in rv for k in ('start_h', 'end_h', 'step_h', 'groups', 'clock', 'recovery_h', 'ready_line')))


def main():
    ids = _mkdb()
    windows_and_expiry(ids)
    snapshot_fields(ids)
    outcome_labels(ids)
    legacy_migration(ids)
    endpoints(ids)
    try:
        os.unlink(_DB)
    except OSError:
        pass
    print("\n%d failure(s)" % len(FAILS))
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
