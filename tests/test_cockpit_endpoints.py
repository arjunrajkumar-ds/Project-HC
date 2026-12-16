"""
test_cockpit_endpoints.py — the two server reads the cockpit skin adds
=====================================================================
docs/PLAN-cockpit-train.md §6. Both are read-only:

  * gym_bank.get_recent_sessions(limit, before) feeds the recorder tape
    (W-04): sessions before the training day that have sets, newest first,
    each with set count, minutes, working volume, the T1 lifts and the runs
    of one exercise ("blocks") with the local time each started.
  * GET /api/gym/tracks?ids= returns several rung tracks in one call for the
    accumulation sequencer (W-03): de-duplicated, capped at 12, unknown ids
    skipped, the same ?date= contract as the prefill.

Views run inside app.test_request_context(), which skips before_request
(profiles / CSRF), so nothing here can reach tracker.db.

Run:
    TZ=Australia/Melbourne python -m tests.test_cockpit_endpoints
"""
import os
import sys
import sqlite3
import tempfile
import time
from datetime import datetime, timezone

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

from gymtracker import gym_bank          # noqa: E402
gym_bank.DB_PATH = _DB
from gymtracker import database          # noqa: E402
database.DB_PATH = _DB
from gymtracker.app import app, api_gym_tracks   # noqa: E402

FAILS = []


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
            finished INTEGER NOT NULL DEFAULT 0,
            ended_at TEXT, program TEXT, kind TEXT, plan_json TEXT);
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
            duration_s INTEGER, distance_m INTEGER, setting TEXT,
            phase TEXT, phase_override TEXT, client_id TEXT);
        INSERT INTO gym_functions (muscle_group, key, label) VALUES
            ('shoulders','press','Press'), ('shoulders','raise','Raise');
        INSERT INTO gym_exercises (name, tier, muscle_group, function) VALUES
            ('BB Overhead Press', 1, 'shoulders', 'press'),
            ('DB Lateral Raise', 2, 'shoulders', 'raise');
    """)
    conn.commit()
    conn.close()


def _day(conn, offset):
    return conn.execute("SELECT DATE(" + gym_bank.TODAY_SQL + ", ?)", ('%+d day' % offset,)).fetchone()[0]


def _session(conn, day, sets):
    """A session on training day `day` (UTC stamps at 08:00 + i minutes, which
    is 18:00/19:00 local in Melbourne: inside that training day)."""
    cur = conn.execute("INSERT INTO gym_sessions (performed_at, finished, kind) VALUES (?, 1, 'gym')",
                       (day + ' 08:00:00',))
    sid = cur.lastrowid
    for i, (ex, w, r, phase) in enumerate(sets):
        conn.execute("INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, recorded_at, session_id, phase) "
                     "VALUES (?, ?, 1, ?, ?, ?, ?)", (ex, w, r, '%s 08:%02d:00' % (day, i * 4), sid, phase))
    return sid


def _get(view, qs):
    with app.test_request_context(method='GET', query_string=qs):
        rv = view()
    if isinstance(rv, tuple):
        return rv[1], rv[0]
    return 200, rv


def main():
    _mkdb()
    conn = sqlite3.connect(_DB)
    today, yday, d3, d5, fut = (_day(conn, 0), _day(conn, -1), _day(conn, -3), _day(conn, -5), _day(conn, 1))
    s_today = _session(conn, today, [(1, 60, 5, 't1a')])
    s_y = _session(conn, yday, [(1, 50, 5, 't1a'), (1, 55, 5, 't1a'), (2, 10, 12, 't2'), (2, 10, 12, 't2')])
    _session(conn, d3, [])                                       # opened, nothing logged
    s_5 = _session(conn, d5, [(2, 8, 15, 'warm'), (1, 45, 6, 't1a')])
    conn.commit()
    conn.close()

    print("\n[recent sessions] the recorder tape's data")
    rs = gym_bank.get_recent_sessions()
    ids = [s['id'] for s in rs]
    check("today's session is not on the tape (it is the live one)", s_today not in ids)
    check("a session with no sets is skipped", len(rs) == 2)
    check("newest first", ids == [s_y, s_5])
    y = rs[0]
    check("day is the training day", y['day'] == yday)
    check("set count", y['sets'] == 4)
    check("minutes from first to last set", y['mins'] == 12)
    check("volume is working weight x reps", y['vol'] == 50 * 5 + 55 * 5 + 10 * 12 * 2)
    check("T1 summary: lift, set count, top weight",
          y['t1'] == [{'g': 'shoulders', 'name': 'BB Overhead Press', 'n': 2, 'top': 55}])
    check("blocks are the runs of one exercise, in order",
          [(b['name'], b['n'], b['phase']) for b in y['blocks']]
          == [('BB Overhead Press', 2, 't1a'), ('DB Lateral Raise', 2, 't2')])
    local = datetime.strptime(yday + ' 08:00:00', '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc).astimezone()
    check("a block's time is the local HH:MM of its first set", y['blocks'][0]['ts'] == local.strftime('%H:%M'))
    check("warm-up sets are left out of volume", rs[1]['vol'] == 45 * 6)
    check("limit", [s['id'] for s in gym_bank.get_recent_sessions(limit=1)] == [s_y])
    # Review finding: an unstamped session (phase NULL) still shows its T1s.
    conn = sqlite3.connect(_DB)
    s_raw = _session(conn, _day(conn, -7), [(1, 40, 8, None), (1, 42, 8, None), (2, 9, 12, None)])
    conn.commit()
    conn.close()
    raw = [s for s in gym_bank.get_recent_sessions() if s['id'] == s_raw][0]
    check("an unstamped session takes its T1s from tier 1",
          raw['t1'] == [{'g': 'shoulders', 'name': 'BB Overhead Press', 'n': 2, 'top': 42}])
    check("before= a past day: only sessions before it",
          [s['id'] for s in gym_bank.get_recent_sessions(before=yday)] == [s_5, s_raw])

    print("\n[/api/gym/tracks] several rung tracks in one call")
    st, body = _get(api_gym_tracks, {'ids': '1,2,1,999'})
    check("200 + ok", st == 200 and body.get('ok') is True)
    check("unknown ids skipped, duplicates collapsed", sorted(body['tracks']) == ['1', '2'])
    t = body['tracks']['1']
    check("a track has the rung data the prefill has", isinstance(t, dict) and 'rungs' in t)
    conn = sqlite3.connect(_DB)
    conn.executemany("INSERT INTO gym_exercises (name, tier, muscle_group, function) VALUES (?, 3, 'shoulders', 'raise')",
                     [('Raise %d' % i,) for i in range(3, 16)])          # ids 3..15: 15 exercises in all
    conn.commit()
    conn.close()
    st, body = _get(api_gym_tracks, {'ids': ','.join(str(i) for i in range(1, 16))})
    check("at most 12 ids are read (15 asked, 15 exist)",
          st == 200 and sorted(body['tracks'], key=int) == [str(i) for i in range(1, 13)])
    st, body = _get(api_gym_tracks, {'ids': '1,x'})
    check("non-numeric ids: 400", st == 400 and body.get('ok') is False)
    st, body = _get(api_gym_tracks, {'ids': '1', 'date': fut})
    check("a future date: 400", st == 400)
    st, body = _get(api_gym_tracks, {'ids': '1', 'date': yday})
    check("a past day: 200", st == 200 and '1' in body['tracks'])
    st, body = _get(api_gym_tracks, {'ids': ''})
    check("no ids: an empty map", st == 200 and body['tracks'] == {})

    os.unlink(_DB)
    print("\n%d failure(s)" % len(FAILS))
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
