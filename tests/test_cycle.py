"""
test_cycle.py — the cycle program (CYCLE_HOURS) + shared set accumulation
=======================================================================
Pins logic/shared/set-accumulation.md and logic/programs/cycle/*.md:

  * rungs are ordered by VOLUME (ties to fewer sets); time schema 3-6 x 30/45/60 s
  * a pass = >= S sets of >= R reps at ONE weight on one day; 5,5,4 does not pass 3x5
  * classification R0-R6 on the three worked examples (#26, #18, a planned day)
  * finish gate (T1 + T1 + T2), standing goals (SH via T1), active recovery
  * stamping at finish (recovery warm-ups resolve to 'rec'), banked history
    excludes warm-ups, overrides flip warm <-> work

Run:
    TZ=Australia/Melbourne python -m tests.test_cycle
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

from gymtracker import gym_bank          # noqa: E402
gym_bank.DB_PATH = _DB
from gymtracker import database          # noqa: E402
database.DB_PATH = _DB
from gymtracker import accumulation as acc, programs   # noqa: E402
from gymtracker.programs import cycle as C            # noqa: E402

FAILS = []


def check(label, cond):
    print(("  ok  — " if cond else "  FAIL — ") + label)
    if not cond:
        FAILS.append(label)


EXS = [  # name, tier, group, tracking
    ('BB Overhead Press', 1, 'shoulders', 'weight_reps'), ('Weighted Dips', 1, 'chest', 'weight_reps'),
    ('DB Bulgarian SS', 1, 'legs', 'weight_reps'), ('BB Squat', 1, 'legs', 'weight_reps'),
    ('Lat Pulldown', 3, 'back', 'weight_reps'), ('DB Row', 2, 'back', 'weight_reps'),
    ('DB Bench Press', 2, 'chest', 'weight_reps'), ('Leg Extensions', 2, 'legs', 'weight_reps'),
    ('Hamstring Curl', 2, 'legs', 'weight_reps'), ('DB Skullcrusher', 2, 'arms', 'weight_reps'),
    ('DB Hammer Curl', 2, 'arms', 'weight_reps'), ('EZ-Bar Curl', 2, 'arms', 'weight_reps'),
    ('Weighted Leg Raise', 2, 'core', 'weight_reps'), ('Ab Wheel', 2, 'core', 'reps'),
    ('DB Shoulder Press', 2, 'shoulders', 'weight_reps'), ('Fa Jin : Pushups', 4, 'chest', 'reps'),
    ('Plank', 2, 'core', 'time'), ('Rowing', 3, 'cardio', 'cardio'),
]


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
    """)
    ids = {}
    for name, tier, mg, tt in EXS:
        ids[name] = conn.execute("INSERT INTO gym_exercises (name, tier, muscle_group, tracking_type) VALUES (?,?,?,?)",
                                 (name, tier, mg, tt)).lastrowid
    conn.commit()
    conn.close()
    return ids


def _session(day, rows, ids):
    """rows: (name, weight, reps|seconds). Logged at noon + n minutes on `day`."""
    conn = sqlite3.connect(_DB)
    sid = conn.execute("INSERT INTO gym_sessions (performed_at, finished) VALUES (?, 0)", (day + ' 12:00:00',)).lastrowid
    for n, (name, w, v) in enumerate(rows):
        timed = dict((e[0], e[3]) for e in EXS).get(name) == 'time'
        conn.execute("INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, duration_s, session_id, recorded_at) "
                     "VALUES (?,?,1,?,?,?,?)", (ids[name], w, None if timed else v, v if timed else None, sid,
                                                '%s 12:%02d:00' % (day, n)))
    conn.commit()
    conn.close()
    return sid


def rep(name, w, v, k):
    return [(name, w, v)] * k


def main():
    ids = _mkdb()
    print("\n[rungs] volume order, ties to fewer sets")
    check("T1 slice of the grid (D64: sets 3-5 × reps 3-8)", [acc.rung_label(r) for r in acc.rungs(1)] ==
          ['3×4', '3×5', '5×3', '4×4', '3×6', '4×5', '5×4', '3×7', '3×8', '4×6', '5×5', '4×7', '4×8'])
    check("mastery: T1 = 3, T2/T3 = 5 (D40)", acc.mastery_for(1) == 3 and acc.mastery_for(2) == 5 and acc.mastery_for(3) == 5)
    check("T2 slice (D64: sets 2-4 × reps 6-12)", [acc.rung_label(r) for r in acc.rungs(2)] ==
          ['3×6', '2×10', '3×7', '2×12', '3×8', '4×6', '4×7', '3×10', '4×8', '3×12', '4×10', '4×12'])
    check("T3 has 8 rungs, starts 2×10", len(acc.rungs(3)) == 8 and acc.rungs(3)[0] == (2, 10))
    # D64: the grid is not a rectangle — 2 sets only at high reps, 5 only at low.
    check("no 9s or 11s anywhere", not any(r in (9, 11) for t in (1, 2, 3) for _, r in acc.rungs(t)))
    check("two sets exist only at 10 and 12 reps",
          {r for t in (1, 2, 3) for s_, r in acc.rungs(t) if s_ == 2} == {10, 12})
    check("five sets exist only at 3-5 reps",
          {r for t in (1, 2, 3) for s_, r in acc.rungs(t) if s_ == 5} == {3, 4, 5})
    # Each slice must stay masterable by ONE day-shape, or D31's +5/+10 kg
    # offer could never fire again.
    for t, shape in ((1, (5, 8)), (2, (4, 12)), (3, (4, 12))):
        rs = acc.rungs(t)
        check("T%d is mastered by %d×%d" % (t, *shape),
              sum(acc.day_passes(t, 'weight_reps', [shape[1]] * shape[0])) == len(rs))
    check("the two-set bar: T1 none, T2/T3 at 10 reps",
          acc.short_bar(1) is None and acc.short_bar(2) == 10 and acc.short_bar(3) == 10)
    check("time schema 3-6 × 30/45/60 = 12 rungs", len(acc.rungs(2, 'time')) == 12 and acc.rungs(2, 'time')[0] == (3, 30))
    check("Fa Jin is a count schema", acc.schema_kind(4, 'reps') == 'count' and acc.rungs(4) == [])
    check("cardio has no schema", acc.schema_kind(3, 'cardio', 'cardio') is None)

    print("\n[passes] full prescription at ONE weight")
    p = acc.day_passes(1, 'weight_reps', [6, 6, 6])
    check("3×6 passes 3×4, 3×5, 3×6 but not 4×4 or 5×3",
          p == [1, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0])
    check("5,5,4 passes 3×4 only", acc.day_passes(1, 'weight_reps', [5, 5, 4]) ==
          [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    check("4 × 5 fills 3×4 3×5 4×4 4×5", acc.day_passes(1, 'weight_reps', [5, 5, 5, 5]) ==
          [1, 1, 0, 1, 0, 1, 0, 0, 0, 0, 0, 0, 0])

    # ── D64: two-set days ───────────────────────────────────────────────────
    print("\n[two sets] high reps count, short heavy days do not")
    lab = lambda t, v: [acc.rung_label(r) for r, x in zip(acc.rungs(t), acc.day_passes(t, 'weight_reps', v)) if x]
    check("T2 2×10 banks its own rung", lab(2, [10, 10]) == ['2×10'])
    check("T2 2×12 banks 2×10 and 2×12", lab(2, [12, 12]) == ['2×10', '2×12'])
    check("T2 2×8 banks nothing — below the bar", lab(2, [8, 8]) == [])
    check("T3 2×10 banks its own rung", lab(3, [10, 10]) == ['2×10'])
    # T1 has no two-set rung (the grid puts 2 sets outside its rep range), so it
    # takes the volume credit instead: 2×8 = 16 reps = 4×4.
    check("T1 2×8 takes the volume credit onto 4×4", lab(1, [8, 8]) == ['4×4'])
    check("T1 2×10 credits 4×5", lab(1, [10, 10]) == ['4×5'])
    check("T1 2×6 is below the band top — nothing", lab(1, [6, 6]) == [])
    check("the credit needs BOTH sets at the bar", lab(1, [8, 5]) == [])
    check("the credit is two sets only, never three", acc.two_set_credit(1, 'weight_reps', [8, 8, 8]) is None)
    check("a tier with its own two-set rung takes no credit",
          acc.two_set_credit(2, 'weight_reps', [10, 10]) is None)
    check("timed work has no two-set rule", acc.two_set_credit(2, 'time', [60, 60]) is None)

    # cycle.enough is what the supporting T2 and the standing goals ask.
    T2EX = {'tier': 2, 'tracking_type': 'weight_reps'}
    ss = lambda r, n: [{'weight_kg': 20, 'reps': r} for _ in range(n)]
    check("enough: 3 sets, whatever the reps", C.enough(T2EX, ss(6, 3)))
    check("enough: 2 sets at 10 reps", C.enough(T2EX, ss(10, 2)))
    check("enough: 2 sets at 8 reps is NOT", not C.enough(T2EX, ss(8, 2)))
    check("enough: one set is never enough", not C.enough(T2EX, ss(12, 1)))
    check("3 reps no longer passes a T1 rung", not any(acc.day_passes(1, 'weight_reps', [3, 3, 3, 3])))
    split = acc.passes_by_weight(1, 'weight_reps', [{'weight_kg': 45, 'reps': 5}, {'weight_kg': 45, 'reps': 5},
                                                    {'weight_kg': 47.5, 'reps': 5}])
    check("weights never combine", not any(split[45.0]) and not any(split[47.5]))
    check("plank 3 × 45 s passes 3×30s and 3×45s", acc.day_passes(2, 'time', [45, 45, 45])[:3] == [1, 1, 0] or
          [acc.rung_label(acc.rungs(2, 'time')[i], 'time') for i, x in enumerate(acc.day_passes(2, 'time', [45, 45, 45])) if x] == ['3×30s', '3×45s'])

    today = sqlite3.connect(_DB).execute("SELECT " + gym_bank.TODAY_SQL).fetchone()[0]
    d = lambda n: sqlite3.connect(_DB).execute("SELECT DATE(?, ?)", (today, '-%d day' % n)).fetchone()[0]

    print("\n[#26] warm-ups before the first T1, arms/core to goals")
    s26 = (rep('Lat Pulldown', 58, 10, 2) + rep('DB Row', 30, 6, 3) + rep('BB Overhead Press', 45, 6, 3)
           + rep('DB Skullcrusher', 30, 6, 3) + rep('DB Hammer Curl', 15, 6, 3) + [('Weighted Leg Raise', 25, 5)])
    _session(d(4), s26, ids)
    live = gym_bank.get_live_session_state(d(4))
    tags = [s['phase'] for s in live['sets']]
    check("tags", tags == ['warm'] * 5 + ['t1a'] * 3 + ['goal:ar'] * 6 + ['goal:co'])
    P = live['program']
    check("T1 #1 done with best 3×6", P['slots'][0]['done'] and P['slots'][0]['best'] == '3×6')
    check("gate missing T1 #2 and T2", P['gate']['missing'] == ['T1 #2', 'T2'])
    check("SH via T1 #1", P['goals']['sh']['ok'] and P['goals']['sh']['via'] == 'T1 #1')
    check("AR met, CO not", P['goals']['ar']['ok'] and not P['goals']['co']['ok'])
    check("kind training", P['kind'] == 'training')
    rows = [s for s in live['sets'] if s['exercise_name'] == 'DB Row']     # the receipt flips the whole block
    for r in rows:
        programs.set_phase_override(r['id'], 'work')
    P2 = gym_bank.get_live_session_state(d(4))['program']
    check("override DB Row → work makes it T2 and passes 3×6", P2['t2']['done'] and P2['t2']['what']['rung'] == '3×6')
    check("gate now only misses T1 #2", P2['gate']['missing'] == ['T1 #2'])
    for r in rows:
        programs.set_phase_override(r['id'], None)

    print("\n[#18] no T1 → active recovery; stamped as working")
    sid18 = _session(d(6), rep('Lat Pulldown', 50, 10, 3), ids)
    P18 = gym_bank.get_live_session_state(d(6))['program']
    check("provisional warm, kind recovery", P18['warm']['provisional'] and P18['kind'] == 'recovery')
    check("recovery stamp", programs.stamp_session(sid18) == 'recovery')
    phases = [r[0] for r in sqlite3.connect(_DB).execute("SELECT phase FROM gym_progression WHERE session_id=?", (sid18,))]
    check("recovery sets resolve to 'rec' (they bank passes)", phases == ['rec'] * 3)

    print("\n[planned day] Chest + Legs, the gate is met")
    day = d(2)
    programs.save_plan({'groups': ['chest', 'legs'], 'lifts': {'chest': ids['Weighted Dips'], 'legs': ids['DB Bulgarian SS']},
                        'skips': []}, day)
    plan_rows = (rep('DB Bench Press', 14, 12, 2) + rep('Leg Extensions', 30, 12, 2) + rep('Fa Jin : Pushups', 0, 15, 2)
                 + rep('Weighted Dips', 15, 5, 3) + rep('DB Bulgarian SS', 20, 5, 3) + rep('Hamstring Curl', 40, 8, 3)
                 + rep('EZ-Bar Curl', 30, 8, 3) + rep('DB Skullcrusher', 30, 8, 3) + rep('DB Shoulder Press', 18, 10, 3)
                 + rep('Ab Wheel', 0, 10, 2))
    sidp = _session(day, plan_rows, ids)
    PP = gym_bank.get_live_session_state(day)['program']
    tags = PP['tags']
    check("warm ×4, fj1 ×2, t1a ×3, t1b ×3, t2 ×3", tags[:15] == ['warm'] * 4 + ['fj1'] * 2 + ['t1a'] * 3 + ['t1b'] * 3 + ['t2'] * 3)
    check("shoulders not a T1 group → goal:sh", tags[21:24] == ['goal:sh'] * 3)
    check("gate ready", PP['gate']['ready'])
    check("Fa Jin #1 done, #2 n/a (no legs Fa Jin)", PP['fajin'][0]['done'] and PP['fajin'][1]['na'])
    # D64: Ab Wheel 2 × 10 is a T2 at its two-set rung, so Core now counts.
    check("goals SH ✓ AR ✓ CO ✓ (Ab Wheel 2 × 10 banks 2×10)",
          PP['goals']['sh']['ok'] and PP['goals']['ar']['ok'] and PP['goals']['co']['ok'])
    check("T2 supports legs on the outer ring", PP['t2']['by_group'].get('legs') == 3)
    programs.stamp_session(sidp)

    print("\n[history] warm-ups never bank; today excluded")
    ex = gym_bank.get_gym_exercise(ids['DB Bench Press'])
    hist, _ = acc.history(ex['id'], 2, 'weight_reps')
    check("DB Bench Press warm-up 2 × 12 banked nothing", not any(sum(v) for v in hist.values()))
    ex = gym_bank.get_gym_exercise(ids['BB Overhead Press'])
    t = acc.exercise_track(ex)
    check("OHP track at 45 kg with 3 passes, suggested 3×6", t['weight'] == 45.0 and sum(t['before']) == 3 and t['rungs'][t['suggested']] == '3×6')
    ex = gym_bank.get_gym_exercise(ids['Lat Pulldown'])
    t = acc.exercise_track(ex)
    check("recovery Lat Pulldown 3 × 10 @ 50 banked (D30)",
          t['weight'] == 50.0 and t['before'][:4] == [1, 0, 1, 1])      # 2×10, 2×12, 3×8, 3×10

    print("\n[clock] T1 sets only")
    h = C.clock_hours()
    check("chest/legs/shoulders have hours, back never", h['back'] is None and all(h[g] is not None for g in ('chest', 'legs', 'shoulders')))
    check("never-trained back ranks first", C._rank(h)[0] == 'back')

    # D55 (supersedes D7). CYCLE_HOURS drives the arc, the due/overdue states,
    # the recommendation score and the week board's coverage bands, and until
    # now nothing pinned it — the threshold could have been changed by accident
    # with every test still green.
    check("the cycle is 48 h (D55)", C.CYCLE_HOURS == 48)
    check("the label is derived, not written out", C.LABEL == '48-hour cycle')
    check("overdue is hours / CYCLE_HOURS", abs(C.overdue(24.0) - 0.5) < 1e-9 and abs(C.overdue(48.0) - 1.0) < 1e-9)
    check("overdue caps at 3 cycles", C.overdue(10_000.0) == C.OVERDUE_CAP == 3.0)
    check("a group never trained is maximally overdue", C.overdue(None) == C.OVERDUE_CAP)
    check("the program key is the neutral 'cycle'", C.KEY == 'cycle')
    from gymtracker import programs as _P
    check("the pre-D55 key still resolves to this program", _P.get_program('cycle_40h') is C)
    check("an unknown key still falls back to the default", _P.get_program('nope') is C)

    print("\n[ramp-ups] D41 detector, kept as a pure function (retired from classification by D59)")
    S_ = lambda i, e, w, r, ov=None: {'id': i, 'exercise_id': e, 'tier': 1, 'weight_kg': w, 'reps': r, 'phase_override': ov}
    A, B = 901, 902
    check("ramp to a heavier set of the same lift", C.ramp_ids([S_(1, A, 40, 5), S_(2, A, 50, 5)], {A: 50}) == {1})
    check("light lift before another T1's work is a warm-up (DB Row 30 Oct)",
          C.ramp_ids([S_(1, A, 30, 6), S_(2, A, 30, 6), S_(3, B, 45, 6)], {A: 35, B: 52.5}) == {1, 2})
    check("light sets with nothing after are a light DAY, they count (OHP 30 Oct)",
          C.ramp_ids([S_(1, B, 45, 6), S_(2, B, 45, 6), S_(3, B, 45, 6)], {B: 52.5}) == set())
    check("> 6 reps with no reference, then other T1 work: warm-up (DB Bench 29 Oct)",
          C.ramp_ids([S_(1, A, 20, 10), S_(2, B, 70, 5)], {B: 70}) == {1})
    check("7 reps AT the reference is a strong T1 set, not a ramp-up",
          C.ramp_ids([S_(1, A, 50, 7), S_(2, B, 70, 5)], {A: 50, B: 70}) == set())
    check("back-off after the first working set stays working",
          C.ramp_ids([S_(1, A, 50, 5), S_(2, A, 40, 8), S_(3, B, 70, 5)], {A: 50, B: 70}) == set())
    check("overrides win both ways",
          C.ramp_ids([S_(1, A, 30, 6, 'work'), S_(2, A, 50, 5, 'warm'), S_(3, B, 70, 5)], {A: 50, B: 70}) == {2})
    ramp = {1, 2}
    rs = [dict(S_(1, A, 20, 10), muscle_group='chest'), dict(S_(2, A, 20, 10), muscle_group='chest'),
          dict(S_(3, B, 70, 5), muscle_group='back')]
    tg = C.classify(rs, ['back', 'legs'], ramp)
    check("ramp-ups tag warm and the next T1 takes slot 1", tg == ['warm', 'warm', 't1a'])
    check("a day of only ramp-ups is not training", C.session_kind(rs[:2], ['warm', 'warm']) == 'recovery')

    print("\n[focus] stay on a T1 until it masters a rung (D42)")
    conn = sqlite3.connect(_DB)
    ids['BB Incline Bench'] = conn.execute("INSERT INTO gym_exercises (name, tier, muscle_group) VALUES ('BB Incline Bench', 1, 'chest')").lastrowid
    conn.commit(); conn.close()
    rot = C.rotation('chest')
    check("the last-worked lift is the focus, ahead of a never-logged one",
          rot[0]['name'] == 'Weighted Dips' and rot[0]['role'] == 'focus' and rot[1]['name'] == 'BB Incline Bench')
    for n in (9, 7):
        programs.stamp_session(_session(d(n), rep('Weighted Dips', 15, 5, 3), ids))
    rot = C.rotation('chest')
    check("a rung mastered on its last day moves the focus on",
          rot[0]['name'] == 'BB Incline Bench' and rot[0]['role'] == 'next' and rot[-1]['role'] == 'done'
          and '3×5' in (rot[-1]['mastered'] or []))
    check("recommend() suggests the next lift", C.recommend()['lifts']['chest'] == ids['BB Incline Bench'])

    print("\n[stamps stay current] review fixes")
    sidx = _session(d(12), rep('Lat Pulldown', 50, 10, 3), ids)
    programs.stamp_session(sidx)
    ph = lambda sid: [r[0] for r in sqlite3.connect(_DB).execute("SELECT phase FROM gym_progression WHERE session_id=? ORDER BY id", (sid,))]
    check("recovery stamp first", ph(sidx) == ['rec'] * 3)
    for _ in range(3):
        gym_bank.log_gym_set(ids['BB Overhead Press'], 40, 5, session_id=sidx, recorded_at=d(12) + ' 13:00:00')
    k = sqlite3.connect(_DB).execute("SELECT kind FROM gym_sessions WHERE id=?", (sidx,)).fetchone()[0]
    check("a set added to a stamped session re-stamps it (warm-ups + T1, training)",
          ph(sidx) == ['warm'] * 3 + ['t1a'] * 3 and k == 'training')
    first = sqlite3.connect(_DB).execute("SELECT MIN(id) FROM gym_progression WHERE session_id=?", (sidx,)).fetchone()[0]
    programs.set_phase_override(first, 'work')
    check("a receipt flip re-stamps a stamped session", ph(sidx)[0] == 't2')
    sidw = _session(d(13), rep('Lat Pulldown', 50, 10, 2), ids)
    for r in sqlite3.connect(_DB).execute("SELECT id FROM gym_progression WHERE session_id=?", (sidw,)).fetchall():
        programs.set_phase_override(r[0], 'warm')
    programs.stamp_session(sidw)
    check("in a recovery session a hand-marked warm-up stays warm", ph(sidw) == ['warm', 'warm'])

    print("\n[fatigue] load, effort, spill, blend, learning (logic/shared/fatigue.md)")
    from gymtracker import fatigue as fz
    check("effort: at failure 1.2, far from it 0.6, ~2 in reserve 1.0",
          fz.effort({'weight_kg': 80, 'reps': 8}, 100) == 1.2 and fz.effort({'weight_kg': 60, 'reps': 5}, 100) == 0.6
          and abs(fz.effort({'weight_kg': 80, 'reps': 5}, 100) - 0.95) < 1e-9)
    check("no e1RM yet: effort 1.0", fz.effort({'weight_kg': 80, 'reps': 5}, None) == 1.0)
    check("linear drain: 66 into chest (60 h) is 16 after 30 h", abs(fz._level([(0, 66.0)], 60.0, 30) - 16.0) < 1e-9)
    check("load caps at 100 and never goes negative", fz._level([(0, 80), (1, 80)], 60, 1) == 100 and fz._level([(0, 10)], 60, 99) == 0)
    dep = fz.deposits([{'id': 1, 'muscle_group': 'chest', 'function': 'press', 'tier': 1, 'tracking_type': 'weight_reps',
                        'weight_kg': 0, 'reps': 5, 'n': 1, 'phase': 't1a', 'recorded_at': '2026-11-01 10:00:00',
                        'exercise_id': 1, 'day': '2026-11-01'}])
    check("a chest press spills into arms (0.5) and shoulders (0.4)",
          dep[0][1] == {'chest': 22.0, 'arms': 11.0, 'shoulders': 8.8} and dep[0][4] == 'chest')
    check("warm-ups deposit 40%", fz.deposits([dict({'id': 2, 'muscle_group': 'core', 'function': 'flexion', 'tier': 2,
          'tracking_type': 'reps', 'weight_kg': 0, 'reps': 10, 'n': 1, 'phase': 'warm', 'recorded_at': '2026-11-01 10:00:00',
          'exercise_id': 2, 'day': '2026-11-01'})])[0][1] == {'core': 6.0})
    H = {'chest': 524.0, 'back': 118.0, 'legs': 198.0, 'shoulders': 92.0}
    fresh = {'groups': {g: {'fresh': 1.0} for g in C.CYCLE_GROUPS}}
    check("all fresh: ties go to whoever waited longest (chest, legs)", C.blend(H, fresh)[0][:2] == ['chest', 'legs'])
    loaded = {'groups': dict(fresh['groups'], legs={'fresh': 0.28})}
    check("legs still loaded from accessories: back takes the slot", C.blend(H, loaded)[0][:2] == ['chest', 'back'])
    fz.set_checkin('legs', 'sore')
    m = fz.Model()
    check("feels sore (D69): legs drain 15% slower for now, never as a learned factor",
          fz.checkins()['legs'] == 'sore' and m.feel_now['legs'][1] == 1.15 and fz.factors()['legs'] == 1.0)
    fz.set_checkin('legs', None)
    check("cleared check-in: no window left", 'legs' not in fz.Model().feel_now and fz.checkins().get('legs') is None)
    conn = sqlite3.connect(_DB)
    ids['Test Press'] = conn.execute("INSERT INTO gym_exercises (name, tier, muscle_group, function) VALUES ('Test Press', 1, 'shoulders', 'press')").lastrowid
    conn.commit(); conn.close()
    for n in (40, 35):
        programs.stamp_session(_session(d(n), rep('Test Press', 100, 5, 3), ids))
    sidl = _session(d(20), rep('Test Press', 100, 2, 3), ids)
    programs.stamp_session(sidl)
    programs.stamp_session(sidl)
    ev = sqlite3.connect(_DB).execute("SELECT muscle_group, delta FROM gym_recovery_events WHERE kind='perf' AND session_id=?", (sidl,)).fetchall()
    check("fresh but 9% under its recent level at the same weight: shoulders drain +5%, once", ev == [('shoulders', 0.05)])
    sidk = _session(d(18), rep('Test Press', 80, 2, 3), ids)
    programs.stamp_session(sidk)
    check("a deliberately lighter day teaches nothing",
          not sqlite3.connect(_DB).execute("SELECT 1 FROM gym_recovery_events WHERE kind='perf' AND session_id=?", (sidk,)).fetchone())
    st = fz.state()
    check("state carries every group, systemic and the ready line",
          set(st['groups']) == set(fz.GROUPS) and 'systemic' in st and st['ready_line'] == 35.0)
    live = gym_bank.get_live_session_state(d(2))
    check("live program carries fatigue + blended ranking",
          live['program']['fatigue'] and set(live['program']['recommend']['score']) == set(C.CYCLE_GROUPS))

    print("\n[skeleton] the plan keeps the Fa Jin picked on its node (D51)")
    dsk = d(25)
    programs.save_plan({'groups': ['chest', 'legs'], 'lifts': {'chest': ids['Weighted Dips']}, 'fj': {'chest': ids['Fa Jin : Pushups']}, 'skips': []}, dsk)
    _session(dsk, rep('Lat Pulldown', 40, 10, 1), ids)
    Pk = gym_bank.get_live_session_state(dsk)['program']
    check("chosen Fa Jin is the slot's Fa Jin, marked chosen", Pk['fajin'][0]['exercise_id'] == ids['Fa Jin : Pushups'] and Pk['fajin'][0]['chosen'])
    check("legs has none: n/a, not chosen", Pk['fajin'][1]['na'] and not Pk['fajin'][1]['chosen'])

    print("\n[D59-D61] T1 sets always count, rings follow the plan, the new day's goal")
    W_ = lambda i, name, w, r, ov=None: {'id': i, 'exercise_id': ids[name], 'tier': dict((e[0], e[1]) for e in EXS)[name],
                                         'muscle_group': dict((e[0], e[2]) for e in EXS)[name], 'tracking_type': 'weight_reps',
                                         'weight_kg': w, 'reps': r, 'phase_override': ov, 'exercise_name': name}
    seq = [W_(1, 'BB Squat', 60, 5), W_(2, 'BB Squat', 60, 5), W_(3, 'BB Overhead Press', 50, 5)]
    check("a light T1 followed by another T1 is NOT a warm-up any more (10 Nov)", C.ramps_for(seq) == set())
    check("...unless marked warm by hand", C.ramps_for([W_(1, 'BB Squat', 60, 5, 'warm')]) == {1})
    plan_ = {'groups': ['shoulders', 'legs'], 'lifts': {}}
    sg = C.slot_groups(seq, plan_)
    check("rings follow the plan, not the log order", sg == ['shoulders', 'legs'])
    check("so the squat is T1 #2 and OHP T1 #1", C.classify(seq, sg) == ['t1b', 't1b', 't1a'])
    sg2 = C.slot_groups([W_(1, 'Weighted Dips', 15, 5)], plan_)
    check("an unplanned group's T1 takes the slot nobody has started", sg2 == ['chest', 'legs'])
    dG = d(30)
    programs.save_plan({'groups': ['shoulders', 'legs'], 'lifts': {}, 'closed': ['t1a']}, dG)
    _session(dG, rep('BB Squat', 60, 5, 1) + rep('BB Overhead Press', 50, 5, 1) + rep('Leg Extensions', 40, 10, 2), ids)
    Pg = gym_bank.get_live_session_state(dG)['program']
    check("one set in each T1 group = both T1s done (passes are the bonus)",
          Pg['slots'][0]['done'] and Pg['slots'][1]['done'] and not Pg['slots'][0]['passed'])
    # D64: Leg Extensions 2 × 10 is a T2 at its two-set rung, so it counts.
    check("a two-set T2 at 10 reps completes the supporting slot",
          Pg['t2']['done'] and Pg['t2']['n'] == 2 and Pg['gate']['missing'] == [])
    check("Finished state rides on the plan", Pg['slots'][0]['closed'] and not Pg['slots'][1]['closed'] and not Pg['flow']['phase2'])
    conn = sqlite3.connect(_DB)
    sidG = conn.execute("SELECT id FROM gym_sessions WHERE performed_at LIKE ?", (dG + '%',)).fetchone()[0]
    for n, (name, w, v) in enumerate(rep('Leg Extensions', 40, 10, 1) + rep('DB Hammer Curl', 12, 10, 3)):
        conn.execute("INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, session_id, recorded_at) VALUES (?,?,1,?,?,?)",
                     (ids[name], w, v, sidG, '%s 12:%02d:00' % (dG, 10 + n)))
    conn.commit(); conn.close()
    Pg = gym_bank.get_live_session_state(dG)['program']
    check("3rd T2 set: the day's goal is met", Pg['t2']['done'] and Pg['gate']['ready'])
    check("standing goal: 3 sets of an arms T2/T3", Pg['goals']['ar']['ok'] and Pg['goals']['ar']['n'] == 3)
    check("SH covered by the shoulder T1's sets", Pg['goals']['sh']['ok'] and Pg['goals']['sh']['via'] == 'T1 #1')
    programs.save_plan({'groups': ['shoulders', 'legs'], 'lifts': {}, 'closed': ['t1a', 't1b'], 'fj': {'legs': ids['Hamstring Curl']}}, dG)
    Pg = gym_bank.get_live_session_state(dG)['program']
    check("Finished on both T1s opens phase 2", Pg['flow']['phase2'])
    check("a same-group T2/T3 can be the primer (counted as a planned warm-up)",
          Pg['fajin'][1]['kind'] == 'warmup' and Pg['fajin'][1]['exercise_id'] == ids['Hamstring Curl'])

    print("\n[D59-D61] the plan endpoint carries Finished + phase 2; 10 Nov replay; the warm freeze")
    from gymtracker.app import app, api_gym_plan

    def plan_call(body):
        with app.test_request_context(method='POST', json=body):
            rv = api_gym_plan()
        return rv if not isinstance(rv, tuple) else rv[0]
    r = plan_call({'date': dG, 'groups': ['shoulders', 'legs'], 'lifts': {}, 'closed': ['t1a', 't1b', 'bogus'],
                   'p2': {'t2': ids['Leg Extensions'], 'goals': {'ar': ids['DB Hammer Curl'], 'co': ids['DB Row']}}})
    pl = programs.get_plan(dG)
    check("closed is filtered to known steps", pl['closed'] == ['t1a', 't1b'])
    check("p2 keeps a T2 and only group-matched goal picks", pl['p2'] == {'t2': ids['Leg Extensions'], 'goals': {'ar': ids['DB Hammer Curl']}})
    check("...and the live state says phase 2 is open", r['ok'] and r['workout_so_far']['program']['flow']['phase2'])
    plan_call({'date': dG, 'groups': ['shoulders', 'legs'], 'lifts': {}})
    check("omitting closed/p2 keeps them", programs.get_plan(dG)['closed'] == ['t1a', 't1b'] and programs.get_plan(dG)['p2'].get('t2'))
    plan_call({'date': dG, 'groups': ['chest', 'legs'], 'lifts': {}})
    check("re-planning other groups clears the Finished taps", programs.get_plan(dG)['closed'] == [])
    r = plan_call({'date': dG, 'groups': ['shoulders', 'legs'], 'fj': {'shoulders': ids['DB Shoulder Press'], 'legs': ids['BB Squat']}})
    check("primer may be a same-group T2, never a T1", programs.get_plan(dG)['fj'] == {'shoulders': ids['DB Shoulder Press']})

    # 10 Nov 2026 as logged: plan back + shoulders, Face Pulls x2 as the primer,
    # Weighted Pullups 15x4 x4, then BB OHP 50x5 x2 and nothing else would log.
    conn = sqlite3.connect(_DB)
    for nm, gname in (('Weighted Pullups', 'back'), ('Face Pulls', 'shoulders')):
        ids[nm] = conn.execute("INSERT INTO gym_exercises (name, tier, muscle_group) VALUES (?,?,?)",
                               (nm, 1 if nm == 'Weighted Pullups' else 2, gname)).lastrowid
    conn.commit(); conn.close()
    dN = d(31)
    programs.save_plan({'groups': ['back', 'shoulders'], 'lifts': {'back': ids['Weighted Pullups'], 'shoulders': ids['BB Overhead Press']},
                        'fj': {'shoulders': ids['Face Pulls']}, 'skips': []}, dN)
    steps = rep('Face Pulls', 20, 12, 2) + rep('Weighted Pullups', 15, 4, 4) + rep('BB Overhead Press', 50, 5, 2)
    sidN = _session(dN, steps[:6], ids)
    P6 = gym_bank.get_live_session_state(dN)['program']
    conn = sqlite3.connect(_DB)
    for n, (name, w, v) in enumerate(steps[6:]):
        conn.execute("INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, session_id, recorded_at) VALUES (?,?,1,?,?,?)",
                     (ids[name], w, v, sidN, '%s 12:%02d:00' % (dN, 6 + n)))
    conn.commit(); conn.close()
    P8 = gym_bank.get_live_session_state(dN)['program']
    check("10 Nov: pullups are T1 #1 before and after OHP (never re-tagged warm)",
          P6['slots'][0]['sets'] == 4 and P8['slots'][0]['sets'] == 4 and P8['slots'][0]['group'] == 'back')
    check("10 Nov: OHP x2 counts as T1 #2 done", P8['slots'][1]['done'] and P8['slots'][1]['sets'] == 2)
    check("10 Nov: the face pulls are the planned warm-up", P8['fajin'][1]['kind'] == 'warmup' and P8['fajin'][1]['sets'] == 2)
    check("10 Nov: stage is post, so T2s and goals are open", P8['stage'] == 'post' and P8['gate']['missing'] == ['T2'])

    # pr1 -> T1 #1 -> pr2 -> T1 #2: the second primer is a warm-up, not the supporting T2
    dP = d(33)
    programs.save_plan({'groups': ['legs', 'shoulders'], 'lifts': {}, 'fj': {'shoulders': ids['DB Shoulder Press']}}, dP)
    _session(dP, rep('BB Squat', 60, 5, 3) + rep('DB Shoulder Press', 14, 10, 3) + rep('BB Overhead Press', 50, 5, 3)
             + rep('DB Shoulder Press', 14, 10, 1), ids)
    PP = gym_bank.get_live_session_state(dP)
    tg = [s['phase'] for s in PP['sets']]
    check("a T2 primer between the two T1s stays a warm-up", tg[3:6] == ['warm'] * 3 and PP['program']['fajin'][1]['sets'] == 3)
    check("...the same lift after its T1 is a working T2 again", tg[9] == 't2' and PP['program']['t2']['n'] == 1)

    conn = sqlite3.connect(_DB)
    sidF = _session(d(32), rep('BB Squat', 40, 5, 1), ids)
    conn.execute("UPDATE gym_progression SET phase = 'warm' WHERE session_id = ?", (sidF,))
    conn.execute("DELETE FROM gym_meta WHERE key = 'd59_t1_warm_frozen'")
    conn.commit(); conn.close()
    programs.ensure_schema()
    conn = sqlite3.connect(_DB)
    ov = conn.execute("SELECT phase_override FROM gym_progression WHERE session_id = ?", (sidF,)).fetchone()[0]
    mk = conn.execute("SELECT COUNT(*) FROM gym_meta WHERE key = 'd59_t1_warm_frozen'").fetchone()[0]
    conn.close()
    check("D59 freeze: a stamped T1 warm-up keeps its tag as an override, once", ov == 'warm' and mk == 1)

    print("\n[outbox] idempotent log-set, client timestamps, merged finish tracks")
    from gymtracker.app import app, api_gym_log_set, api_gym_session_finish
    def post(view, body):
        with app.test_request_context(json=body):
            r = view()
        return r[0] if isinstance(r, tuple) else r
    ts = (time.time() - 30 * 60) * 1000
    body = {'exercise_id': ids['BB Squat'], 'weight_kg': 100, 'reps': 5, 'client_id': 'abcdef1234567890', 'client_ts': ts}
    r1, r2 = post(api_gym_log_set, body), post(api_gym_log_set, body)
    n = sqlite3.connect(_DB).execute("SELECT COUNT(*) FROM gym_progression WHERE client_id='abcdef1234567890'").fetchone()[0]
    check("same client_id twice stores ONE set", r1['ok'] and r2['ok'] and r2.get('duplicate') and n == 1)
    rec = sqlite3.connect(_DB).execute("SELECT recorded_at FROM gym_progression WHERE client_id='abcdef1234567890'").fetchone()[0]
    import datetime as _dt
    want = _dt.datetime.fromtimestamp(ts / 1000, _dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    check("recorded_at = when it was lifted (client_ts), not when it synced", rec == want)
    bad = post(api_gym_log_set, dict(body, client_id='zzzzzzzz00000001', client_ts=(time.time() + 3600) * 1000))
    rec2 = sqlite3.connect(_DB).execute("SELECT recorded_at FROM gym_progression WHERE client_id='zzzzzzzz00000001'").fetchone()[0]
    check("a future client_ts is ignored (server time used)", bad['ok'] and rec2 != _dt.datetime.fromtimestamp(time.time() + 3600, _dt.timezone.utc).strftime('%Y-%m-%d %H:%M'))
    post(api_gym_log_set, dict(body, client_id='abcdef1234567891', client_ts=None))
    fin = post(api_gym_session_finish, {})
    check("finish returns a rung track per worked exercise", fin['ok'] and any(t['name'] == 'BB Squat' and sum(t['track']['today']) > 0 for t in fin['tracks']))

    print("\n" + "=" * 60)
    if FAILS:
        print("✗ %d check(s) failed" % len(FAILS))
        sys.exit(1)
    print("✓ All cycle checks passed.")


if __name__ == '__main__':
    try:
        main()
    finally:
        try:
            os.remove(_DB)
        except OSError:
            pass
