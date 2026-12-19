"""
test_backfill_composer.py — POST/GET /api/gym/session/backfill (D57, D58)
=========================================================================
The past-session composer posts STRUCTURED lines, never prose, and the server
writes the whole session in one call then finishes and stamps it.

What these checks pin:

  * **Row shape.** A line expands to `sets` INDIVIDUAL rows with a real
    session_id and a full timestamp — the modern shape. The legacy
    import_history shape (session_id NULL, bare date, `sets = 3` collapsed into
    one row) is why gym_bank still carries COALESCE(sets, 1) and the
    length(recorded_at) <= 10 branch, and nothing written here may add to it.
  * **Ordering (D56, D68).** Rows are stamped 2 PM local (stored as UTC) + n seconds across the whole
    receipt, so chronology holds by construction rather than by the `id`
    tie-break. Order is part of the logic: classify() reads the ordered list.
  * **Atomicity.** One bad line saves nothing. A half-written past session is
    worse than none.
  * **Stamping.** The session comes back finished, with a `kind` and a `phase`
    on every set — without which warm-ups would bank passes (D38).
  * **D58.** A back-fill re-stamps every LATER session, because their stored
    learned-recovery events were computed from a model that did not know about
    the inserted one.

Run:
    TZ=Australia/Melbourne python -m tests.test_backfill_composer
"""
import os
import sys
import sqlite3
import tempfile
import time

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
from gymtracker import fatigue                     # noqa: E402
from gymtracker.app import (app, api_gym_session_backfill,      # noqa: E402
                            api_gym_session_backfill_get)

FAILS = []


def _wall(stamp):
    """A stored (UTC) stamp as local wall time: what the clock and the receipt read."""
    import calendar as _cal
    from datetime import datetime as _dt
    t = _cal.timegm(_dt.strptime(stamp[:19], '%Y-%m-%d %H:%M:%S').timetuple())
    return _dt.fromtimestamp(t).strftime('%Y-%m-%d %H:%M:%S')


def check(label, cond):
    print(("  ok  — " if cond else "  FAIL — ") + label)
    if not cond:
        FAILS.append(label)


def _mkdb():
    conn = sqlite3.connect(_DB)
    conn.executescript("""
        CREATE TABLE gym_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            performed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            finished INTEGER NOT NULL DEFAULT 0, ended_at TEXT);
        CREATE TABLE gym_exercises (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,
            tier INTEGER NOT NULL, muscle_group TEXT NOT NULL, function TEXT,
            is_enabled INTEGER NOT NULL DEFAULT 1, engagement TEXT NOT NULL DEFAULT '{}',
            notes TEXT, reps_min INTEGER, reps_max INTEGER, sets INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            is_weighted INTEGER NOT NULL DEFAULT 1,
            tracking_type TEXT NOT NULL DEFAULT 'weight_reps',
            archived_at TEXT, sort_order INTEGER NOT NULL DEFAULT 0,
            exercise_class TEXT NOT NULL DEFAULT 'strength');
        CREATE TABLE gym_functions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            muscle_group TEXT NOT NULL, key TEXT NOT NULL, label TEXT NOT NULL,
            sort_order INTEGER NOT NULL DEFAULT 0, UNIQUE(muscle_group, key));
        CREATE TABLE gym_progression (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exercise_id INTEGER NOT NULL REFERENCES gym_exercises(id) ON DELETE CASCADE,
            weight_kg REAL, sets INTEGER, reps INTEGER,
            successful INTEGER NOT NULL DEFAULT 1,
            recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            session_id INTEGER REFERENCES gym_sessions(id) ON DELETE SET NULL,
            duration_s INTEGER, distance_m INTEGER, setting TEXT);
        INSERT INTO gym_functions (muscle_group, key, label) VALUES
            ('legs','compound','Compound'), ('chest','press','Press'),
            ('back','upper','Upper'), ('core','isometrics','Isometrics');
        INSERT INTO gym_exercises (name, tier, muscle_group, function, tracking_type) VALUES
            ('BB Squat',    1, 'legs',  'compound',   'weight_reps'),
            ('BB Bench',    1, 'chest', 'press',      'weight_reps'),
            ('BB Row',      1, 'back',  'upper',      'weight_reps'),
            ('Leg Press',   2, 'legs',  'compound',   'weight_reps'),
            ('Plank',       3, 'core',  'isometrics', 'time'),
            ('Rowing',      3, 'cardio','machine',    'cardio');
    """)
    conn.commit()
    conn.close()


def _post(body):
    with app.test_request_context(method='POST', json=body):
        rv = api_gym_session_backfill()
    return (rv[1], rv[0]) if isinstance(rv, tuple) else (200, rv)


def _get(date):
    with app.test_request_context(method='GET', query_string={'date': date}):
        rv = api_gym_session_backfill_get()
    return (rv[1], rv[0]) if isinstance(rv, tuple) else (200, rv)


def _rows(session_id=None):
    conn = sqlite3.connect(_DB)
    conn.row_factory = sqlite3.Row
    q = "SELECT * FROM gym_progression"
    args = ()
    if session_id:
        q += " WHERE session_id = ?"
        args = (session_id,)
    q += " ORDER BY recorded_at, id"
    out = [dict(r) for r in conn.execute(q, args)]
    conn.close()
    return out


def main():
    _mkdb()
    conn = sqlite3.connect(_DB)
    today = conn.execute("SELECT " + gym_bank.TODAY_SQL).fetchone()[0]
    d3 = conn.execute("SELECT DATE(?, '-3 day')", (today,)).fetchone()[0]
    d7 = conn.execute("SELECT DATE(?, '-7 day')", (today,)).fetchone()[0]
    d10 = conn.execute("SELECT DATE(?, '-10 day')", (today,)).fetchone()[0]
    future = conn.execute("SELECT DATE(?, '+1 day')", (today,)).fetchone()[0]
    conn.close()

    print("\n[guards] a bad request writes nothing")
    for body, why in (
        ({'lines': [{'exercise_id': 1, 'sets': 3, 'reps': 5, 'weight_kg': 100}]}, 'no date'),
        ({'date': future, 'lines': [{'exercise_id': 1, 'sets': 3, 'reps': 5}]}, 'a future date'),
        ({'date': today, 'lines': [{'exercise_id': 1, 'sets': 3, 'reps': 5}]}, 'today (that is the live path)'),
        ({'date': d7, 'lines': []}, 'no lines'),
        ({'date': d7, 'lines': [{'exercise_id': 999, 'sets': 3, 'reps': 5}]}, 'an unknown exercise'),
        ({'date': d7, 'lines': [{'exercise_id': 1, 'sets': 0, 'reps': 5}]}, 'zero sets'),
        ({'date': d7, 'lines': [{'exercise_id': 1, 'sets': 99, 'reps': 5}]}, 'too many sets in a line'),
        ({'date': d7, 'lines': [{'exercise_id': 1, 'sets': 3, 'reps': 0}]}, 'no reps on a weight_reps lift'),
        ({'date': d7, 'lines': [{'exercise_id': 5, 'sets': 3}]}, 'no duration on a timed lift'),
        ({'date': d7, 'lines': [{'exercise_id': 6, 'sets': 1}]}, 'no duration on cardio'),
        ({'date': d7, 'lines': [{'exercise_id': 6, 'sets': 1, 'duration_s': 600, 'distance_m': -5}]}, 'a negative cardio distance'),
        ({'date': d7, 'lines': [{'exercise_id': 1, 'sets': 3, 'reps': 5, 'weight_kg': -5}]}, 'a negative weight'),
    ):
        st, r = _post(body)
        check("rejected: " + why, st == 400 and r.get('ok') is False)
    check("and nothing at all was written", _rows() == [])

    print("\n[atomic] one bad line in a good receipt saves none of it")
    st, r = _post({'date': d7, 'lines': [
        {'exercise_id': 1, 'sets': 3, 'reps': 5, 'weight_kg': 100},
        {'exercise_id': 999, 'sets': 3, 'reps': 8, 'weight_kg': 60}]})
    check("400", st == 400)
    check("the error names the line", 'line 2' in (r.get('errors') or [''])[0])
    check("the good line was NOT written", _rows() == [])

    print("\n[write] a receipt becomes one row per set")
    st, r = _post({'date': d7, 'lines': [
        {'exercise_id': 4, 'sets': 2, 'reps': 10, 'weight_kg': 80},    # Leg Press (warm-up)
        {'exercise_id': 1, 'sets': 3, 'reps': 5, 'weight_kg': 100},    # BB Squat  (T1)
        {'exercise_id': 2, 'sets': 3, 'reps': 5, 'weight_kg': 70},     # BB Bench  (T1)
        {'exercise_id': 5, 'sets': 3, 'duration_s': 45}]})             # Plank     (timed)
    check("200 ok", st == 200 and r.get('ok') is True)
    check("11 rows written", r.get('sets_written') == 11)
    rows = _rows()
    check("…and 11 rows exist", len(rows) == 11)
    check("every row is one set (never a collapsed sets=3)", all(x['sets'] == 1 for x in rows))
    check("every row has a session_id (not the legacy NULL)", all(x['session_id'] for x in rows))
    check("every row has a full timestamp (not a bare date)", all(len(x['recorded_at']) == 19 for x in rows))
    check("the timed line carries duration, not reps",
          [x['duration_s'] for x in rows[-3:]] == [45, 45, 45])

    print("\n[order] 2 PM local + n seconds across the whole receipt (D56, D68)")
    stamps = [x['recorded_at'] for x in rows]
    check("starts at 2 PM local", _wall(stamps[0]) == d7 + ' 14:00:00')
    check("stored as UTC, not the literal local time (D68)", stamps[0] != d7 + ' 14:00:00')
    check("one second per set, no repeats", stamps == sorted(stamps) and len(set(stamps)) == 11)
    check("the last set is 14:00:10 local", _wall(stamps[-1]) == d7 + ' 14:00:10')
    check("receipt order is preserved",
          [x['exercise_id'] for x in rows] == [4, 4, 1, 1, 1, 2, 2, 2, 5, 5, 5])

    print("\n[stamp] the session is finished and classified")
    conn = sqlite3.connect(_DB)
    conn.row_factory = sqlite3.Row
    srow = conn.execute("SELECT * FROM gym_sessions WHERE id = ?", (r['session_id'],)).fetchone()
    phases = [x['phase'] for x in conn.execute(
        "SELECT phase FROM gym_progression WHERE session_id = ? ORDER BY recorded_at, id",
        (r['session_id'],))]
    conn.close()
    check("finished", srow['finished'] == 1)
    check("stamped with the program", srow['program'] == 'cycle')
    check("kind = training (it has T1 sets)", srow['kind'] == 'training')
    check("every set has a phase", all(p for p in phases))
    check("the Leg Press before the first T1 is a warm-up (D2)", phases[0] == 'warm')
    check("the T1s fill both slots", phases[2] == 't1a' and phases[5] == 't1b')

    print("\n[read back] GET folds consecutive identical sets into lines")
    st, g = _get(d7)
    check("200 ok", st == 200 and g.get('ok') is True)
    check("4 lines back out of 11 rows", len(g['lines']) == 4)
    check("…with the right counts", [l['sets'] for l in g['lines']] == [2, 3, 3, 3])
    check("…and the names", [l['name'] for l in g['lines']]
          == ['Leg Press', 'BB Squat', 'BB Bench', 'Plank'])

    print("\n[append vs replace]")
    st, r2 = _post({'date': d7, 'lines': [{'exercise_id': 3, 'sets': 2, 'reps': 8, 'weight_kg': 60}]})
    check("append adds to the same session", st == 200 and r2['session_id'] == r['session_id'])
    check("13 rows now", len(_rows()) == 13)
    check("the appended rows continue the clock",
          _wall(_rows()[-1]['recorded_at']) == d7 + ' 14:00:12')
    st, r3 = _post({'date': d7, 'replace': True,
                    'lines': [{'exercise_id': 1, 'sets': 3, 'reps': 5, 'weight_kg': 105}]})
    check("replace wipes the day first", st == 200 and len(_rows()) == 3)
    check("…and restarts the clock", _wall(_rows()[0]['recorded_at']) == d7 + ' 14:00:00')
    check("…in the same session", r3['session_id'] == r['session_id'])

    print("\n[D58] a back-fill re-stamps every later session")
    # A later session that learned something, then an EARLIER one inserted
    # under it. The later session's perf events must be recomputed.
    _post({'date': d3, 'lines': [
        {'exercise_id': 1, 'sets': 3, 'reps': 5, 'weight_kg': 110},
        {'exercise_id': 2, 'sets': 3, 'reps': 5, 'weight_kg': 75},
        {'exercise_id': 4, 'sets': 3, 'reps': 10, 'weight_kg': 85}]})
    conn = sqlite3.connect(_DB)
    later_sid = conn.execute("SELECT id FROM gym_sessions WHERE performed_at LIKE ?",
                             (d3 + '%',)).fetchone()[0]
    conn.close()
    st, r4 = _post({'date': d7, 'replace': True, 'lines': [
        {'exercise_id': 1, 'sets': 3, 'reps': 5, 'weight_kg': 100},
        {'exercise_id': 2, 'sets': 3, 'reps': 5, 'weight_kg': 70},
        {'exercise_id': 4, 'sets': 3, 'reps': 10, 'weight_kg': 80}]})
    check("200 ok", st == 200)
    check("the cascade reached the later session too", r4.get('restamped', 0) >= 2)
    conn = sqlite3.connect(_DB)
    still = conn.execute("SELECT COUNT(*) FROM gym_sessions WHERE program IS NULL").fetchone()[0]
    conn.close()
    check("no session is left unstamped", still == 0)
    ids = __import__('gymtracker.programs', fromlist=['restamp_from']).restamp_from(d7)
    check("restamp_from is idempotent and covers both days", len(ids) >= 2 and later_sid in ids)
    check("restamp_from(today) does not reach back", later_sid not in
          __import__('gymtracker.programs', fromlist=['restamp_from']).restamp_from(today))

    print("\n[cardio] machine cardio carries duration, distance and setting")
    st, r5 = _post({'date': d10, 'lines': [
        {'exercise_id': 6, 'sets': 2, 'duration_s': 120, 'distance_m': 500, 'setting': 'damper 6',
         'reps': 9, 'weight_kg': 40}]})                                 # reps/kg are ignored for cardio
    check("200 ok", st == 200 and r5.get('sets_written') == 2)
    cr = _rows(r5.get('session_id'))
    check("two rows, each 120 s · 500 m · damper 6",
          len(cr) == 2 and all(x['duration_s'] == 120 and x['distance_m'] == 500
                               and x['setting'] == 'damper 6' for x in cr))
    check("no reps or weight stored on a cardio row", all(not x['reps'] and not x['weight_kg'] for x in cr))
    conn = sqlite3.connect(_DB)
    kind = conn.execute("SELECT kind FROM gym_sessions WHERE id = ?", (r5.get('session_id'),)).fetchone()[0]
    conn.close()
    check("a cardio-only day is stamped kind = cardio", kind == 'cardio')
    st, g5 = _get(d10)
    l5 = (g5.get('lines') or [{}])[0]
    check("loads back as one line with distance + setting",
          len(g5.get('lines') or []) == 1 and l5.get('sets') == 2 and l5.get('distance_m') == 500
          and l5.get('setting') == 'damper 6')

    print("\n" + "=" * 60)
    if FAILS:
        print("✗ %d check(s) failed:" % len(FAILS))
        for f in FAILS:
            print("   - " + f)
        return 1
    print("✓ All back-fill composer checks passed.")
    return 0


if __name__ == '__main__':
    try:
        code = main()
    finally:
        for suffix in ('', '-wal', '-shm'):
            try:
                os.unlink(_DB + suffix)
            except OSError:
                pass
    sys.exit(code)
