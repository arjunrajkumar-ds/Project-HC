"""
test_fatigue_regressions.py — the fatigue review (20 Dec 2026)
==============================================================
Each bug from the fatigue review, as a check that fails if it comes back.
(B77, the group picker drawing a 40 h clock, is a browser check:
tests/browser/test_fatigue_ui.py.)

  * B78  The load sheet (/api/gym/fatigue/series) rebuilt the model without
         today's live tags: a warm-up deposited 100% there (40% everywhere
         else), and a hand-marked T1 ramp reset its group's due band.
  * B79  Back-dated sets were stamped with the literal 'day 14:00:00', which
         every reader takes as UTC: 1 AM the next local day, so back-filled
         work looked ~11 h more recent on the clock and in the load (D68).
  * B80  Learning (D47) judged a past session with drain times that included
         lessons from AFTER it — later check-ins and later sessions — so the
         verdict depended on the future (and re-stamping changed history).

Run:
    TZ=Australia/Melbourne python -m tests.test_fatigue_regressions
"""
import calendar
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
from gymtracker import fatigue as fz, programs     # noqa: E402
from gymtracker.programs import cycle as C         # noqa: E402
from gymtracker.app import app, api_gym_fatigue_series   # noqa: E402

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
            ('BB Row',     1, 'back',      'upper', 'weight_reps'),
            ('Ab Wheel',   2, 'core',      'flexion', 'reps');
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


def _session(day, rows, ids):
    """rows: (name, weight, reps) logged at 12:00 UTC + n minutes on `day`."""
    conn = sqlite3.connect(_DB)
    sid = conn.execute("INSERT INTO gym_sessions (performed_at, finished) VALUES (?, 0)", (day + ' 12:00:00',)).lastrowid
    for n, (name, w, v) in enumerate(rows):
        conn.execute("INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, session_id, recorded_at) "
                     "VALUES (?,?,1,?,?,?)", (ids[name], w, v, sid, '%s 12:%02d:00' % (day, n)))
    conn.commit()
    conn.close()
    return sid


def _utc(dt):
    return dt.strftime('%Y-%m-%d %H:%M:%S')


def _series():
    with app.test_request_context(method='GET'):
        rv = api_gym_fatigue_series()
    return rv[0] if isinstance(rv, tuple) else rv


def b79_series_uses_live_tags(ids):
    print("\n[B78] the load sheet reads today's sets with their live tags")
    _wipe()
    sid = gym_bank.get_or_create_today_gym_session()
    now = datetime.utcnow()
    # An Ab Wheel set with no T1 after it yet: a warm-up (D2), deposits 40%.
    gym_bank.log_gym_set(ids['Ab Wheel'], 0, 10, session_id=sid, recorded_at=_utc(now - timedelta(minutes=30)))
    st = fz.state(phases={s['id']: s['phase'] for s in gym_bank.get_live_session_state(None)['sets']})
    out = _series()
    i0 = (0 - out['start_h']) // out['step_h']          # the sample at "now"
    core_now = out['groups']['core'][i0]
    warm_now = 15 * fz.WARM - 0.5 / fz.REC_H['core'] * 100      # 6 deposited, 30 min of drain
    check("the warm-up deposits 40% in the state (6 of 15, drained 30 min)",
          abs(st['groups']['core']['load'] - warm_now) < 0.2, st['groups']['core']['load'])
    check("B78: the load sheet agrees with the state at 'now' (warm-up at 40%, not 100%)",
          abs(core_now - st['groups']['core']['load']) < 0.2, (core_now, st['groups']['core']['load']))
    check("the sheet's ready line is the model's", out['ready_line'] == fz.READY)

    # A T1 set hand-marked warm (D59) is a ramp: it must not reset legs' due band.
    rid = gym_bank.log_gym_set(ids['BB Squat'], 60, 5, session_id=sid, recorded_at=_utc(now - timedelta(minutes=20)))
    conn = sqlite3.connect(_DB)
    conn.execute("UPDATE gym_progression SET phase_override = 'warm' WHERE id = ?", (rid,))
    conn.commit()
    conn.close()
    out = _series()
    legs = out['clock']['legs']
    check("B78: a hand-marked T1 ramp is not a T1 mark on the due band", legs['t1'] == [], legs['t1'])
    check("B78: …so legs stays due right now", legs['due'][i0] is True)
    check("…matching the clock, which never started for legs", C.clock_hours(C.ramps_for(
        gym_bank.get_live_session_state(None)['sets']))['legs'] is None)
    # A working T1 does count.
    gym_bank.log_gym_set(ids['BB Row'], 60, 5, session_id=sid, recorded_at=_utc(now - timedelta(minutes=10)))
    out = _series()
    check("a working T1 does mark its band (back no longer due now)",
          len(out['clock']['back']['t1']) == 1 and out['clock']['back']['due'][i0] is False)


def b80_backdated_reads_as_2pm_local(ids):
    print("\n[B79] a back-dated set reads as 2 PM local on the clock and in the load (D68)")
    _wipe()
    day = d(2)
    sid = gym_bank.get_or_create_today_gym_session(day)
    gym_bank.log_gym_set(ids['BB Row'], 60, 5, session_id=sid, recorded_at=gym_bank.backdate_stamp(day))
    two_pm_local = time.mktime(datetime.strptime(day + ' 14:00:00', '%Y-%m-%d %H:%M:%S').timetuple())
    expect_h = (time.time() - two_pm_local) / 3600.0
    got = C.clock_hours()['back']
    check("B79: hours since back's T1 = since 2 PM local that day", abs(got - expect_h) < 0.1, (got, round(expect_h, 2)))
    m = fz.Model()
    dep_h = [h for h, dd, _, _, g in m.deps if g == 'back'][0]
    check("B79: fatigue deposits it at 2 PM local, not 11 h later",
          abs(dep_h - two_pm_local / 3600.0) < 0.01, (dep_h, two_pm_local / 3600.0))
    conn = sqlite3.connect(_DB)
    filed = conn.execute("SELECT " + gym_bank._training_day('recorded_at') + " FROM gym_progression").fetchone()[0]
    conn.close()
    check("…and it still files on its own training day", filed == day)


def b81_learning_ignores_the_future(ids):
    print("\n[B80] learning judges a session with what was known when it began (D47)")
    _wipe()
    # Two days before: five heavy presses, enough to load shoulders to the cap.
    programs.stamp_session(_session(d(12), [('Test Press', 100, 5)] * 5, ids))
    # Later "feels sore" answers, none of them known on d(10): five old-style
    # (D46) permanent nudges, which would have doubled the drain time, and
    # today's D69 check-ins, which open a window from now.
    conn = sqlite3.connect(_DB)
    for k in range(1, 6):
        conn.execute("INSERT INTO gym_recovery_events (muscle_group, day, kind, delta, note) "
                     "VALUES ('shoulders', ?, 'checkin', 0.15, 'sore')", (d(k),))
    conn.commit()
    conn.close()
    for k in range(1, 6):
        fz.set_checkin('shoulders', 'sore', day=d(k))
    check("fixture: shoulders carry a sore window now; legacy nudges no longer move the factor (D69)",
          fz.Model().feel_now['shoulders'][1] == fz.CHECKIN_K['sore'] and fz.factors()['shoulders'] == 1.0)
    # d(10): same weight, well under its recent level, 48 h after the load.
    s = _session(d(10), [('Test Press', 100, 2)] * 3, ids)
    programs.stamp_session(s)
    conn = sqlite3.connect(_DB)
    ev = conn.execute("SELECT delta FROM gym_recovery_events WHERE kind = 'perf' AND session_id = ?", (s,)).fetchall()
    conn.close()
    check("B80: recovered by the drain time it had then, so under-performing teaches +5%",
          [r[0] for r in ev] == [fz.PERF_STEP], ev)
    t = datetime.strptime(d(10) + ' 12:00:00', '%Y-%m-%d %H:%M:%S')
    check("factors as known on d(10) exclude later check-ins",
          fz.factors(known_at=(t, d(10)))['shoulders'] == 1.0)
    check("…and that session's own lesson only counts from the next day on",
          fz.factors(known_at=(t + timedelta(days=1), d(9)))['shoulders'] == 1.0 + fz.PERF_STEP)
    # Re-stamping later must give the same verdict (no drift from new lessons).
    programs.stamp_session(_session(d(8), [('Test Press', 100, 5)] * 3, ids))
    programs.stamp_session(s)
    conn = sqlite3.connect(_DB)
    ev2 = conn.execute("SELECT delta FROM gym_recovery_events WHERE kind = 'perf' AND session_id = ?", (s,)).fetchall()
    conn.close()
    check("B80: re-stamping after more history gives the same verdict", ev2 == ev, ev2)


def main():
    ids = _mkdb()
    b79_series_uses_live_tags(ids)
    b80_backdated_reads_as_2pm_local(ids)
    b81_learning_ignores_the_future(ids)
    try:
        os.unlink(_DB)
    except OSError:
        pass
    print()
    if FAILS:
        print("✗ %d failing: %s" % (len(FAILS), '; '.join(FAILS)))
        sys.exit(1)
    print("✓ All fatigue regression checks passed.")


if __name__ == '__main__':
    main()
