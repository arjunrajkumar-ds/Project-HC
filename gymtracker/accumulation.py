"""Set accumulation: the shared progression system.

Spec: logic/shared/set-accumulation.md (the source of truth; keep this in step).

Every exercise climbs a ladder of RUNGS at each weight. A training day that
meets a rung's full prescription at one weight banks one PASS; MASTERY passes
MASTER the rung (3 for tier 1, 5 otherwise: D40). Programs only *read* passes ("did this phase get a pass?").

Rungs are ordered by VOLUME (total reps or seconds), ties to fewer sets (D19).
Fa Jin (tier 4) has no ladder; it is a set count, done at 2 (D21).
Timed exercises use 3-6 sets x 30/45/60 s (D29).
"""
import json

from . import gym_bank as gb

MASTERY = 5                             # tiers 2/3 and timed ladders
MASTERY_BY_TIER = {1: 3}                # D40: T1 lifts come round ~every 3 weeks


def mastery_for(tier):
    return MASTERY_BY_TIER.get(tier, MASTERY)

NEXT_WEIGHT_STEPS_KG = (5, 10)          # D31: offered when a weight is mastered
FAJIN_TARGET = 2                        # D21: count schema

# ── The master grid and the per-tier slices ─────────────────────────────────
# GRID is ONE ladder for the whole app: which rep targets exist at each set
# count. SCHEMES gives each tier a slice of it as {sets, reps}; the grid's own
# gaps prune the slice, so a tier never needs an exception list of its own.
#
# This shape replaces the old ((sets_min, sets_max), (reps_min, reps_max)) pair
# per tier, which could only describe a solid rectangle. The grid is not a
# rectangle: 2 sets exist only at high reps and 5 sets only at low ones.
# database.TIER_BOUNDS is the legacy ladder for the dead `schemes` table and is
# deliberately NOT mirrored.
# D64. 19 rungs. Two sets exist only at 10 and 12 reps (a short day counts only
# when the reps are high); five sets only at 3-5 (heavy work); no 9s or 11s.
GRID = {
    2: (10, 12),
    3: (4, 5, 6, 7, 8, 10, 12),
    4: (4, 5, 6, 7, 8, 10, 12),
    5: (3, 4, 5),
}
# Each slice is masterable by ONE day-shape, which is what keeps D31's
# +5 / +10 kg offer reachable: T1 at 5x8, T2 and T3 at 4x12.
SCHEMES = {
    1: {'sets': (3, 4, 5), 'reps': (3, 4, 5, 6, 7, 8)},            # 13 rungs
    2: {'sets': (2, 3, 4), 'reps': (6, 7, 8, 10, 12)},             # 12 rungs
    3: {'sets': (2, 3, 4), 'reps': (8, 10, 12)},                   #  8 rungs
}

# D64: the lowest TWO-SET rung in a tier's slice, or None when it has none.
# A two-set day counts exactly when it reaches this; T1 has none (the grid puts
# 2 sets only at 10 and 12 reps, outside T1's range) and uses the volume credit
# in `two_set_credit` instead. A per-exercise scheme (D70) decides for itself.
def short_bar(tier, scheme=None):
    twos = [r for (s, r) in rungs(tier, 'weight_reps', scheme) if s == 2]
    return min(twos) if twos else None
TIME_SETS = (3, 6)
TIME_SECS = (30, 45, 60)
MIN_RUNGS = 3                           # D70: an override keeps a ladder to climb


def is_timed(tracking_type):
    return tracking_type in ('time', 'weight_time')


def schema_kind(tier, tracking_type, muscle_group=None):
    """'ladder' | 'count' | None (cardio and unknowns have no schema)."""
    if muscle_group == 'cardio' or tracking_type == 'cardio':
        return None
    if tier == 4:
        return 'count'
    if tier in SCHEMES:
        return 'ladder'
    return None


def cells(tracking_type='weight_reps'):
    """Every scheme an exercise could allow: the master GRID, or the timed grid."""
    if is_timed(tracking_type):
        return [(s, sec) for s in range(TIME_SETS[0], TIME_SETS[1] + 1) for sec in TIME_SECS]
    return [(s, r) for s in sorted(GRID) for r in GRID[s]]


def _volume_order(pairs):
    return sorted(pairs, key=lambda p: (p[0] * p[1], p[0]))


def rungs(tier, tracking_type='weight_reps', scheme=None):
    """Ordered rungs as (sets, target) pairs; target is reps, or seconds if timed.

    scheme: a per-exercise override (D70), the pairs it allows. Cells off the
    grid are dropped; an override left with fewer than MIN_RUNGS falls back to
    the tier's slice, so a ladder always exists. Tiers without a ladder (Fa Jin,
    cardio) never get one from an override."""
    if tier not in SCHEMES:
        return []
    if scheme:
        valid = set(cells(tracking_type))
        pairs = {tuple(p) for p in scheme if tuple(p) in valid}
        if len(pairs) >= MIN_RUNGS:
            return _volume_order(pairs)
    if is_timed(tracking_type):
        pairs = cells(tracking_type)
    else:
        sl = SCHEMES[tier]
        pairs = [(s, r) for s in sl['sets'] for r in sl['reps'] if r in GRID.get(s, ())]
    return _volume_order(pairs)


def parse_scheme(value, tracking_type='weight_reps'):
    """engagement.schemes -> [(sets, target)] on the grid, or None.

    Accepts labels ("3×5", "3x5", "3×30s") or [sets, target] pairs. Anything
    off the grid is dropped; None when nothing usable is left."""
    if not isinstance(value, (list, tuple)):
        return None
    valid, out = set(cells(tracking_type)), set()
    for v in value:
        try:
            if isinstance(v, str):
                a, b = v.lower().replace('×', 'x').rstrip('s').split('x')
                pair = (int(a), int(b))
            else:
                pair = (int(v[0]), int(v[1]))
        except (TypeError, ValueError, IndexError):
            continue
        if pair in valid:
            out.add(pair)
    return _volume_order(out) or None


def scheme_of(ex):
    """The exercise's own allowed schemes (D70), or None for its tier's slice."""
    if not ex:
        return None
    sc = parse_scheme(_engagement(ex).get('schemes'), ex.get('tracking_type') or 'weight_reps')
    return sc if sc and len(sc) >= MIN_RUNGS else None


def rungs_for(ex):
    """The ladder one exercise climbs: its override, else its tier's slice."""
    return rungs(ex.get('tier'), ex.get('tracking_type') or 'weight_reps', scheme_of(ex))


def schemes_by_id(ids=None):
    """{exercise id: scheme or None} in one read, for callers holding only ids."""
    conn = gb._gym_db()
    rows = conn.execute("SELECT id, tier, tracking_type, engagement FROM gym_exercises").fetchall()
    conn.close()
    want = set(ids) if ids is not None else None
    return {r['id']: scheme_of(dict(r)) for r in rows if want is None or r['id'] in want}


def rung_label(rung, tracking_type='weight_reps'):
    s, v = rung
    return '%d×%d%s' % (s, v, 's' if is_timed(tracking_type) else '')


def wkey(w):
    """Normalise a weight for use as a dict key (quarter-kg resolution)."""
    return round(float(w or 0) * 4) / 4


def _value(s, tracking_type):
    if is_timed(tracking_type):
        return int(s.get('duration_s') or 0)
    return int(s.get('reps') or 0)


def two_set_credit(tier, tracking_type, values, scheme=None):
    """D64: the rung index a qualifying TWO-SET day banks, or None.

    Only for a tier whose slice has no two-set rung — in practice T1, because
    the grid puts 2 sets at 10 and 12 reps only, outside T1's range. T2 and T3
    have `2x10` / `2x12` on the ladder, so for them the rung IS the rule and no
    credit applies.

    The day qualifies when both sets reach the TOP of the tier's rep band (T1:
    8). It then banks ONE rung: the highest whose rep target and total volume
    both fit, ties going to fewer sets, mirroring the D19 ordering. So 2x8
    banks `4x4` and 2x10 banks `4x5` — equal volume, which is the whole
    justification; the tally will read as a 4-set rung on a 2-set day.
    """
    if is_timed(tracking_type) or short_bar(tier, scheme) is not None or len(values) != 2:
        return None
    rs = rungs(tier, tracking_type, scheme)
    if not rs:
        return None
    low = min(values)
    if low < max(r for _, r in rs):          # both sets must reach the band top
        return None
    vol = sum(values)
    fits = [(need * target, -need, i) for i, (need, target) in enumerate(rs)
            if target <= low and need * target <= vol]
    return max(fits)[2] if fits else None


def day_passes(tier, tracking_type, values, scheme=None):
    """0/1 per rung: does one day's list of rep (or second) values, all at ONE
    weight, meet each rung's full prescription?

    A qualifying two-set day additionally banks one rung by volume (D64, see
    two_set_credit) for tiers that have no two-set rung of their own."""
    out = [1 if sum(1 for v in values if v >= target) >= need else 0
           for (need, target) in rungs(tier, tracking_type, scheme)]
    credit = two_set_credit(tier, tracking_type, values, scheme)
    if credit is not None:
        out[credit] = 1
    return out


def passes_by_weight(tier, tracking_type, sets, scheme=None):
    """{weight: [0/1 per rung]} for one exercise's working sets on one day."""
    by = {}
    for s in sets:
        by.setdefault(wkey(s.get('weight_kg')), []).append(_value(s, tracking_type))
    return {w: day_passes(tier, tracking_type, vals, scheme) for w, vals in by.items()}


def best_for_day(tier, tracking_type, sets, scheme=None):
    """The weight that got furthest today, for phase progress and display.

    Returns {weight, passes, q, hi} or None. `q` counts sets at that weight that
    meet the LOWEST rung's target (so 3 of them = the first pass), `hi` is the
    highest rung index passed (-1 if none)."""
    rs = rungs(tier, tracking_type, scheme)
    if not rs or not sets:
        return None
    by = {}
    for s in sets:
        by.setdefault(wkey(s.get('weight_kg')), []).append(_value(s, tracking_type))
    floor = rs[0][1]
    best_key, best = None, None
    for w, vals in by.items():
        p = day_passes(tier, tracking_type, vals, scheme)
        hi = max([i for i, x in enumerate(p) if x], default=-1)
        q = sum(1 for v in vals if v >= floor)
        k = (hi, q, w)
        if best_key is None or k > best_key:
            best_key, best = k, {'weight': w, 'passes': p, 'q': q, 'hi': hi}
    return best


def has_pass(tier, tracking_type, sets, scheme=None):
    b = best_for_day(tier, tracking_type, sets, scheme)
    return bool(b and b['hi'] >= 0)


# ── Banked history ───────────────────────────────────────────────────────────
def history(exercise_id, tier, tracking_type, before_day=None, scheme=None):
    """Banked passes per weight for training days strictly before `before_day`
    (default: today). Warm-up sets never count (stamped phase = 'warm').

    Returns (hist, days) where hist = {weight: [count per rung]} and days is a
    list of (day, weight, passed_any) newest-first, for the working weight.
    scheme: the exercise's override (D70). Passes are always recounted from the
    raw sets, so a rung that leaves the ladder keeps its history and counts
    again if it comes back."""
    from .programs import ensure_stamped
    ensure_stamped()
    day_rhs, params = gb._day_sql(before_day)
    conn = gb._gym_db()
    rows = conn.execute(
        "SELECT p.weight_kg, p.reps, p.duration_s, COALESCE(p.sets, 1) AS n, "
        "       {day} AS d "
        "FROM gym_progression p "
        "WHERE p.exercise_id = ? AND {day} < {rhs} "
        "  AND (p.phase IS NULL OR p.phase != 'warm') "
        "ORDER BY p.recorded_at, p.id".format(day=gb._training_day('p.recorded_at'), rhs=day_rhs),
        (exercise_id,) + tuple(params)
    ).fetchall()
    conn.close()
    per_day = {}
    for r in rows:
        bucket = per_day.setdefault(r['d'], [])
        for _ in range(int(r['n'] or 1)):
            bucket.append({'weight_kg': r['weight_kg'], 'reps': r['reps'], 'duration_s': r['duration_s']})
    n = len(rungs(tier, tracking_type, scheme))
    hist, days = {}, []
    for d in sorted(per_day):
        for w, p in passes_by_weight(tier, tracking_type, per_day[d], scheme).items():
            acc = hist.setdefault(w, [0] * n)
            for i, x in enumerate(p):
                acc[i] += x
            days.append((d, w, any(p)))
    days.sort(key=lambda t: (t[0], t[1]), reverse=True)
    return hist, days


def working_weight(hist, days, engagement=None):
    """Heaviest weight with a pass on the most recent day that had work; a
    mastered-weight choice (engagement.next_weight_kg) wins if it is newer."""
    nxt = (engagement or {}).get('next_weight_kg')
    top = max(hist) if hist else None
    if nxt is not None:
        try:
            nxt = wkey(nxt)
            if top is None or nxt > top:
                return nxt
        except (TypeError, ValueError):
            pass
    if not days:
        return None
    last = days[0][0]
    same = [(w, ok) for (d, w, ok) in days if d == last]
    passed = [w for w, ok in same if ok]
    return max(passed) if passed else max(w for w, _ in same)


def _engagement(ex):
    e = ex.get('engagement')
    if isinstance(e, dict):
        return e
    try:
        return json.loads(e or '{}') or {}
    except (TypeError, ValueError):
        return {}


def exercise_track(ex, today_sets=None, before_day=None, prefer_next=False):
    """Everything the rung track / card needs for one exercise (D32).

    ex: gym_exercises row (dict). today_sets: this day's WORKING sets for it.
    prefer_next: the card asks for the weight you are moving TO. After a +5/+10
    choice mid-session (D31), show the new weight's track rather than today's
    mastered one. The finish screen leaves it off so today's passes still show.
    Returns a JSON-safe dict, or {'kind': 'count'|None} when there is no ladder."""
    tier, tt, mg = ex.get('tier'), ex.get('tracking_type') or 'weight_reps', ex.get('muscle_group')
    kind = schema_kind(tier, tt, mg)
    if kind != 'ladder':
        return {'kind': kind, 'target': FAJIN_TARGET if kind == 'count' else None}
    sc = scheme_of(ex)
    rs = rungs(tier, tt, sc)
    M = mastery_for(tier)
    hist, days = history(ex['id'], tier, tt, before_day, sc)
    eng = _engagement(ex)
    today_sets = today_sets or []
    today_best = best_for_day(tier, tt, today_sets, sc)
    w = today_best['weight'] if today_best else working_weight(hist, days, eng)
    nxt = eng.get('next_weight_kg')
    if prefer_next and today_best and nxt is not None and eng.get('next_weight_day') == (before_day or gb.training_today()):
        try:
            if wkey(nxt) > (w or 0):
                w = wkey(nxt)
        except (TypeError, ValueError):
            pass
    before = list(hist.get(w, [0] * len(rs))) if w is not None else [0] * len(rs)
    add = passes_by_weight(tier, tt, today_sets, sc).get(w, [0] * len(rs)) if today_sets else [0] * len(rs)
    after = [b + a for b, a in zip(before, add)]

    def _hi(arr):
        return max([i for i, x in enumerate(arr) if x > 0], default=-1)

    hi = _hi(after)
    hi_before = _hi(before)
    if hi_before < 0:
        sug = 0
    elif before[hi_before] < M:
        sug = hi_before
    else:
        sug = next((i for i in range(hi_before + 1, len(rs)) if before[i] < M), hi_before)
    stretch = min(hi_before + 1, len(rs) - 1) if hi_before >= 0 else min(1, len(rs) - 1)
    mastered = all(x >= M for x in after)
    return {
        'kind': 'ladder', 'tier': tier, 'tracking_type': tt,
        'unit': 's' if is_timed(tt) else 'reps',
        'rungs': [rung_label(r, tt) for r in rs],
        'rung_pairs': rs,
        'weight': w, 'before': before, 'after': after, 'today': add,
        'hi': hi, 'suggested': sug, 'stretch': stretch,
        'suggested_pair': rs[sug], 'stretch_pair': rs[stretch],
        'mastered': mastered, 'mastered_before': all(x >= M for x in before),
        'mastery': M,
        'next_weights': [wkey((w or 0) + k) for k in NEXT_WEIGHT_STEPS_KG] if w is not None else [],
        'weights_known': sorted(hist),
        'custom': sc is not None,
    }


def scheme_editor(ex):
    """What the bank's scheme editor needs for one exercise (D70).

    Passes are counted at the working weight for EVERY cell of the grid, so
    toggling a cell can show its banked passes before it is saved. Cells on
    the current ladder take the track's own counts (which include the D64
    two-set credit where it applies)."""
    tier, tt = ex.get('tier'), ex.get('tracking_type') or 'weight_reps'
    if schema_kind(tier, tt, ex.get('muscle_group')) != 'ladder':
        return None
    t = exercise_track(ex)
    # history() counts in ladder (volume) order, so zip against that order,
    # not the grid's row order, or every count lands on the wrong cell.
    allc = rungs(tier, tt, cells(tt))
    hist, _ = history(ex['id'], tier, tt, None, allc)
    w = t['weight']
    grid_p = hist.get(w, [0] * len(allc)) if w is not None else [0] * len(allc)
    passes = {rung_label(c, tt): n for c, n in zip(allc, grid_p) if n}
    for lab, n in zip(t['rungs'], t['before']):
        passes[lab] = n
    timed = is_timed(tt)
    return {
        'id': ex['id'], 'tier': tier, 'tracking_type': tt, 'timed': timed,
        'sets': list(range(TIME_SETS[0], TIME_SETS[1] + 1)) if timed else sorted(GRID),
        'targets': list(TIME_SECS) if timed else sorted({r for v in GRID.values() for r in v}),
        'cells': [rung_label(c, tt) for c in cells(tt)],
        'default': [rung_label(c, tt) for c in rungs(tier, tt)],
        'on': t['rungs'], 'custom': t['custom'], 'passes': passes,
        'weight': w, 'mastery': t['mastery'], 'min_rungs': MIN_RUNGS,
    }
