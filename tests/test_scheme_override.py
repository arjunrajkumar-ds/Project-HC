"""
test_scheme_override.py — an exercise's own allowed set schemes (D70)
====================================================================
  * engagement.schemes lists the cells of the grid one exercise climbs
    ("3×5", "4×5", ...). With at least three valid cells it replaces the
    tier's slice everywhere a ladder is read: the Train card, the cycle's
    supporting-T2 test, the Home grid, the finish recap, the bank.
  * Passes are recounted from the raw sets, so a rung that leaves the ladder
    keeps its history and counts again when it comes back.
  * The bank's editor reads and writes it through /api/gym/exercise/<id>/schemes.

Also B81: the Home grid counted passes by hand and missed the D64 two-set
credit the Train card gives (a T1 2×8 day banks 4×4). And B82: the editor
zipped grid-order cells against volume-order counts, so passes landed on the
wrong cells (a 5-rep day showed 2×10 banked).

Run:
    TZ=Australia/Melbourne python -m tests.test_scheme_override
"""
import json
import os
import sqlite3
import sys
import tempfile
import time
from datetime import date, timedelta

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
from gymtracker import accumulation as acc, fatigue as fz, programs   # noqa: E402
from gymtracker.programs import cycle               # noqa: E402
from gymtracker.app import (app, api_gym_exercise_schemes, _scheme_pass_counts,   # noqa: E402
                            _build_scheme_viz, _train_bank_entry)

FAILS = []


def check(label, cond, detail=''):
    print(("  ok  — " if cond else "  FAIL — ") + label + ('' if cond or not detail else '  [%s]' % (detail,)))
    if not cond:
        FAILS.append(label)


def L(pairs, tt='weight_reps'):
    return [acc.rung_label(p, tt) for p in pairs]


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
        INSERT INTO gym_exercises (name, tier, muscle_group, function, tracking_type, engagement) VALUES
            ('Test Press', 1, 'shoulders', 'press',  'weight_reps', '{"rest_s": 150}'),
            ('Test Curl',  2, 'arms',      'biceps', 'weight_reps', '{}'),
            ('Test Plank', 3, 'core',      'brace',  'time',        '{}'),
            ('Test FaJin', 4, 'arms',      'fajin',  'reps',        '{}');
    """)
    conn.commit()
    conn.close()
    programs.ensure_schema()
    fz.ensure_schema()
    conn = sqlite3.connect(_DB)
    ids = {r[0]: r[1] for r in conn.execute("SELECT name, id FROM gym_exercises")}
    conn.close()
    return ids


def d(n):
    return (date.today() - timedelta(days=n)).isoformat()


def _session(day, rows, ids):
    """rows: (name, weight, reps), logged at 12:00 UTC + n minutes on `day`."""
    conn = sqlite3.connect(_DB)
    sid = conn.execute("INSERT INTO gym_sessions (performed_at, finished) VALUES (?, 1)", (day + ' 12:00:00',)).lastrowid
    for n, (name, w, v) in enumerate(rows):
        conn.execute("INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, session_id, recorded_at) "
                     "VALUES (?,?,1,?,?,?)", (ids[name], w, v, sid, '%s 12:%02d:00' % (day, n)))
    conn.commit()
    conn.close()
    programs.stamp_session(sid)
    return sid


def _set_engagement(exid, eng):
    conn = sqlite3.connect(_DB)
    conn.execute("UPDATE gym_exercises SET engagement = ? WHERE id = ?", (json.dumps(eng), exid))
    conn.commit()
    conn.close()


def _call(fn, method='GET', body=None, *a):
    with app.test_request_context(method=method, json=body):
        rv = fn(*a)
    code = 200
    if isinstance(rv, tuple):
        rv, code = rv[0], rv[1]
    return rv, code


T1_DEFAULT = ['3×4', '3×5', '5×3', '4×4', '3×6', '4×5', '5×4', '3×7', '3×8', '4×6', '5×5', '4×7', '4×8']


def pure():
    print("\n[ladder] parse, override, fall back")
    check("the T1 slice in volume order (D19) is unchanged", L(acc.rungs(1)) == T1_DEFAULT, L(acc.rungs(1)))
    check("parse_scheme takes labels, x or ×, and pairs; drops off-grid cells and junk",
          acc.parse_scheme(['3x5', '4×5', [5, 5], '9×9', 'junk', None, '2×4']) == [(3, 5), (4, 5), (5, 5)])
    check("…timed labels carry seconds", acc.parse_scheme(['3×30s', '4×45s', '6×60s', '3×20s'], 'time') == [(3, 30), (4, 45), (6, 60)])
    check("…nothing usable, or not a list: None", acc.parse_scheme([]) is None and acc.parse_scheme('3×5') is None and acc.parse_scheme(['9×9']) is None)
    sc = acc.parse_scheme(['5×5', '3×5', '4×5'])
    check("an override of 3+ cells IS the ladder, in volume order", acc.rungs(1, 'weight_reps', sc) == [(3, 5), (4, 5), (5, 5)])
    check("…cells outside the tier's slice are allowed (the grid is the limit)",
          acc.rungs(1, 'weight_reps', [(2, 12), (3, 10), (4, 12)]) == [(2, 12), (3, 10), (4, 12)])
    check("fewer than MIN_RUNGS (3) falls back to the tier", acc.rungs(1, 'weight_reps', [(3, 5), (4, 5)]) == acc.rungs(1))
    check("a tier with no ladder never gets one from an override", acc.rungs(4, 'reps', sc) == [] and acc.rungs(None, 'weight_reps', sc) == [])
    check("scheme_of reads engagement as JSON text or a dict",
          acc.scheme_of({'tier': 1, 'engagement': '{"schemes": ["3×5","4×5","5×5"]}'}) == [(3, 5), (4, 5), (5, 5)]
          and acc.scheme_of({'tier': 1, 'engagement': {'schemes': ['3×5', '4×5', '5×5']}}) == [(3, 5), (4, 5), (5, 5)])
    check("…None with no key, under 3 cells, or no exercise",
          acc.scheme_of({'tier': 1, 'engagement': '{}'}) is None
          and acc.scheme_of({'tier': 1, 'engagement': {'schemes': ['3×5', '4×5']}}) is None and acc.scheme_of(None) is None)

    print("\n[passes] the rules follow the exercise's ladder")
    check("T1 default: no two-set rung, so 2×8 banks 4×4 by volume (D64)",
          acc.short_bar(1) is None and acc.day_passes(1, 'weight_reps', [8, 8])[T1_DEFAULT.index('4×4')] == 1)
    own = [(3, 5), (4, 5), (5, 5)]
    check("…on its own 3×5/4×5/5×5 ladder, 2×8 banks 3×5 (the highest that fits)",
          acc.day_passes(1, 'weight_reps', [8, 8], own) == [1, 0, 0])
    t2own = [(2, 12), (3, 12), (4, 12)]
    check("a T2 ladder starting at 2×12 makes 12 the two-set bar", acc.short_bar(2) == 10 and acc.short_bar(2, t2own) == 12)
    check("…so 2×10 passes nothing on it, but 2×10 on the T2 default",
          acc.day_passes(2, 'weight_reps', [10, 10], t2own) == [0, 0, 0]
          and acc.day_passes(2, 'weight_reps', [10, 10])[acc.rungs(2).index((2, 10))] == 1)
    b = acc.best_for_day(1, 'weight_reps', [{'weight_kg': 100, 'reps': 5}] * 4, own)
    check("best_for_day climbs the override (4×5 at 100 is rung 1 of 3)", b and b['hi'] == 1 and b['passes'] == [1, 1, 0], b)
    check("has_pass and passes_by_weight take it too",
          acc.has_pass(1, 'weight_reps', [{'weight_kg': 100, 'reps': 4}] * 3, own) is False
          and acc.passes_by_weight(1, 'weight_reps', [{'weight_kg': 100, 'reps': 5}] * 3, own) == {100.0: [1, 0, 0]})


def history_and_track(ids):
    print("\n[history] recounted from raw sets: removing a rung loses nothing")
    for day in (d(9), d(6)):
        _session(day, [('Test Curl', 20, 10)] * 3, ids)
    ex = gym_bank.get_gym_exercise(ids['Test Curl'])
    hist, _ = acc.history(ids['Test Curl'], 2, 'weight_reps')
    i3 = acc.rungs(2).index((3, 10))
    check("fixture: two days of 3×10 at 20 kg bank 3×10 twice", hist[20.0][i3] == 2, hist)
    without = [(2, 10), (4, 10), (4, 12)]
    hist, _ = acc.history(ids['Test Curl'], 2, 'weight_reps', scheme=without)
    check("take 3×10 off the ladder: the history reads only its rungs", hist[20.0] == [2, 0, 0], hist)
    back = [(2, 10), (3, 10), (4, 10)]
    hist, _ = acc.history(ids['Test Curl'], 2, 'weight_reps', scheme=back)
    check("…put it back: both days count again", hist[20.0] == [2, 2, 0], hist)

    t = acc.exercise_track(ex)
    check("the track without an override: tier default, custom False", t['custom'] is False and t['rungs'] == L(acc.rungs(2)))
    _set_engagement(ids['Test Curl'], {'schemes': L(back)})
    t = acc.exercise_track(gym_bank.get_gym_exercise(ids['Test Curl']))
    check("…with one: its own rungs and counts, custom True",
          t['custom'] is True and t['rungs'] == ['2×10', '3×10', '4×10'] and t['before'] == [2, 2, 0] and t['rung_pairs'] == back, t)
    check("…and the next target is its own: 3×10, banked 2 of 5", t['suggested_pair'] == (3, 10), t['suggested_pair'])
    _set_engagement(ids['Test Curl'], {})

    print("\n[cycle] the supporting T2 test (D64) uses the exercise's ladder")
    two10 = [{'weight_kg': 20, 'reps': 10}] * 2
    curl = {'id': ids['Test Curl'], 'tier': 2, 'tracking_type': 'weight_reps', 'engagement': '{}'}
    check("default T2: 2×10 is enough", cycle.enough(curl, two10) is True)
    curl['engagement'] = json.dumps({'schemes': L(t2own)})
    check("own ladder from 2×12: 2×10 is not", cycle.enough(curl, two10) is False)
    check("…2×12 is", cycle.enough(curl, [{'weight_kg': 20, 'reps': 12}] * 2) is True)
    check("_rung_at labels rungs on the exercise's own ladder", cycle._rung_at(curl, 1) == '3×12')

    print("\n[train] the bank the Train page reads carries the ladder")
    e = dict(gym_bank.get_gym_exercise(ids['Test Press']))
    e['engagement'] = json.dumps({'schemes': ['3×5', '4×5', '5×5']})
    entry = _train_bank_entry(e, {'key': 'press', 'label': 'Press'}, {}, {})
    check("an override rides as [sets, target] pairs", entry['schemes'] == [(3, 5), (4, 5), (5, 5)], entry['schemes'])
    e['engagement'] = '{}'
    check("…None when the exercise climbs its tier", _train_bank_entry(e, {'key': 'press', 'label': 'Press'}, {}, {})['schemes'] is None)


t2own = [(2, 12), (3, 12), (4, 12)]


def home_grid(ids):
    print("\n[home] the accumulation grid (and B81)")
    row = {'exercise_id': 1, 'name': 'X', 'tier': 1, 'day': d(3), 'weight_kg': 100.0, 'engagement': '{}'}
    pc = _scheme_pass_counts([dict(row, reps=8, n_sets=2)])[1]['pass_counts']
    check("B81: a T1 2×8 day banks 4×4 on the Home grid too (D64)", pc == {(T1_DEFAULT.index('4×4'), 100.0): 1}, pc)
    own = dict(row, engagement=json.dumps({'schemes': ['3×5', '4×5', '5×5']}))
    ex = _scheme_pass_counts([dict(own, reps=5, n_sets=4)])[1]
    check("an override sets the grid's columns and passes", ex['ladder'] == [(3, 5), (4, 5), (5, 5)]
          and ex['pass_counts'] == {(0, 100.0): 1, (1, 100.0): 1}, ex)
    _session(d(4), [('Test Press', 100, 5)] * 4, ids)
    _set_engagement(ids['Test Press'], {'rest_s': 150, 'schemes': ['3×5', '4×5', '5×5']})
    rows = [r for r in gym_bank.get_weight_rep_day_groups(max_tier=3) if r['exercise_id'] == ids['Test Press']]
    check("the day groups carry each exercise's engagement", rows and 'schemes' in json.loads(rows[0]['engagement']))
    viz = _build_scheme_viz()['data'][str(ids['Test Press'])]
    check("…so the Home panel draws its own ladder", [c['label'] for c in viz['cols']] == ['3×5', '4×5', '5×5'], viz['cols'])
    _set_engagement(ids['Test Press'], {'rest_s': 150})


def endpoint(ids):
    print("\n[api] /api/gym/exercise/<id>/schemes")
    pid = ids['Test Press']
    rv, code = _call(api_gym_exercise_schemes, 'GET', None, pid)
    ed = rv['editor']
    check("GET: the grid, the tier default, what is on", code == 200 and ed['default'] == T1_DEFAULT and ed['on'] == T1_DEFAULT
          and ed['custom'] is False and len(ed['cells']) == 2 + 7 + 7 + 3 and ed['min_rungs'] == 3, (code, ed))
    check("…and banked passes at the working weight", ed['weight'] == 100.0 and ed['passes'].get('4×5') == 1 and ed['passes'].get('3×4') == 1, ed['passes'])
    rv, code = _call(api_gym_exercise_schemes, 'POST', {'schemes': ['5×5', '4×5', '3×5', '9×9']}, pid)
    eng = gym_bank.get_gym_exercise(pid)['engagement']
    check("POST saves labels in ladder order, off-grid dropped", code == 200 and eng.get('schemes') == ['3×5', '4×5', '5×5'], (code, eng))
    check("…keeping the rest of engagement (rest timer)", eng.get('rest_s') == 150)
    check("…and answers with the new editor", rv['editor']['on'] == ['3×5', '4×5', '5×5'] and rv['editor']['custom'] is True)
    check("…which still shows passes on cells off the ladder", rv['editor']['passes'].get('3×4') == 1, rv['editor']['passes'])
    check("B82: each cell's count is its own (4 sets of 5 pass 3×4, 3×5, 4×4, 4×5 and nothing else)",
          {k: n for k, n in rv['editor']['passes'].items() if n} == {'3×4': 1, '3×5': 1, '4×4': 1, '4×5': 1}, rv['editor']['passes'])
    rv, code = _call(api_gym_exercise_schemes, 'POST', {'schemes': ['3×5', '4×5']}, pid)
    check("fewer than 3 is a 400 and changes nothing",
          code == 400 and gym_bank.get_gym_exercise(pid)['engagement'].get('schemes') == ['3×5', '4×5', '5×5'], (code, rv))
    rv, code = _call(api_gym_exercise_schemes, 'POST', {'schemes': list(reversed(T1_DEFAULT))}, pid)
    check("saving the tier's own slice removes the override", code == 200 and 'schemes' not in gym_bank.get_gym_exercise(pid)['engagement'])
    _call(api_gym_exercise_schemes, 'POST', {'schemes': ['3×5', '4×5', '5×5']}, pid)
    rv, code = _call(api_gym_exercise_schemes, 'POST', {'schemes': None}, pid)
    eng = gym_bank.get_gym_exercise(pid)['engagement']
    check("null resets to the tier", code == 200 and 'schemes' not in eng and eng.get('rest_s') == 150)
    rv, code = _call(api_gym_exercise_schemes, 'GET', None, ids['Test Plank'])
    check("a timed exercise edits sets × seconds", code == 200 and rv['editor']['timed'] and rv['editor']['targets'] == [30, 45, 60]
          and rv['editor']['cells'][0] == '3×30s')
    rv, code = _call(api_gym_exercise_schemes, 'GET', None, ids['Test FaJin'])
    check("Fa Jin (no ladder) is a 400", code == 400)
    rv, code = _call(api_gym_exercise_schemes, 'GET', None, 9999)
    check("an unknown exercise is a 404", code == 404)


def main():
    ids = _mkdb()
    pure()
    history_and_track(ids)
    home_grid(ids)
    endpoint(ids)
    try:
        os.unlink(_DB)
    except OSError:
        pass
    print("\n%d failure(s)" % len(FAILS))
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
