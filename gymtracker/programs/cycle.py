"""Program: the cycle (key `cycle`, CYCLE_HOURS apart per group).

Spec: logic/programs/cycle/*.md. Every major group gets a T1 at least every
CYCLE_HOURS (48 h); each session is built around two T1s for the two most overdue groups;
warm-up, Fa Jin and supporting T2 exist to prime or support them; shoulders,
arms and core get a standing-goal touch every session.

Everything here is a pure function of (ordered sets, plan, DB snapshot).
"""
from .. import gym_bank as gb
from .. import accumulation as acc
from .. import fatigue as fz

# D55 supersedes D7: the cycle is 48 h, and the hours are config rather than
# part of the name. KEY stays neutral so changing the number renames nothing.
# 'cycle_40h' remains an alias in programs/__init__.py for rows, cached pages
# and service-worker copies written before the rename.
KEY = 'cycle'
CYCLE_GROUPS = ('chest', 'back', 'legs', 'shoulders')     # D5
CYCLE_HOURS = 48                                            # D55 (strict; was 40, D7)
LABEL = '%d-hour cycle' % CYCLE_HOURS
T2_GROUPS = ('chest', 'back', 'legs')                       # R5
STANDING = {'sh': 'shoulders', 'ar': 'arms', 'co': 'core'}  # D14
PART_OF = {v: k for k, v in STANDING.items()}
OVERDUE_CAP = 3.0          # D44: past 3 cycles, overdue stops growing and load can outrank it
SCORE_TIE = 0.15           # scores this close go to the rotation order
SUPPORT_SETS = 3           # D60: supporting T2 / standing goal need 3 sets of one exercise


def enough(ex, ss):
    """D64: has this exercise done enough today to count as the supporting T2
    or a standing goal?

    SUPPORT_SETS sets of it, OR two sets that bank a rung — a short day at high
    reps is a finished exercise, not an abandoned one. The ladder carries the
    bar (2x10 for T2/T3, the volume credit for T1), so there is no second
    threshold here to drift out of step with it."""
    if len(ss) >= SUPPORT_SETS:
        return True
    if len(ss) != 2:
        return False
    tt = ex.get('tracking_type') or 'weight_reps'
    b = acc.best_for_day(ex.get('tier', 2), tt, ss, acc.scheme_of(ex))
    return bool(b and b['hi'] >= 0)
STEPS = ('pr1', 'pr2', 't1a', 't1b', 't2', 'sh', 'ar', 'co')   # D61: what Finished can close
RAMP_FRACTION = 0.9        # D41 (retired by D59; kept for t1_refs callers)
RAMP_REF_DAYS = 3          # reference = heaviest set of <= RAMP_REF_MAX_REPS on the lift's last 3 days
RAMP_REF_MAX_REPS = 8


# ── Bank / history reads ─────────────────────────────────────────────────────
def _bank():
    conn = gb._gym_db()
    rows = conn.execute(
        "SELECT id, name, tier, muscle_group, function, tracking_type, engagement, sort_order, "
        "       is_enabled, archived_at FROM gym_exercises").fetchall()
    conn.close()
    return {r['id']: dict(r) for r in rows}


def _live(ex):
    return ex.get('is_enabled') and not ex.get('archived_at')


def clock_hours(exclude_ids=(), at=None):
    """{group: hours since its last WORKING tier-1 set (float) | None = never}.
    T1 warm-ups never reset a clock: stamped ones carry phase 'warm'; today's
    hand-marked ones (D59) are passed in as exclude_ids. `at` (a UTC
    'YYYY-MM-DD HH:MM:SS') reads the clock as it stood then, from sets before it."""
    ex = sorted(int(i) for i in exclude_ids if i is not None and int(i) > 0)
    ref = 'julianday(?)' if at else "julianday('now')"
    conn = gb._gym_db()
    rows = conn.execute(
        "SELECT e.muscle_group AS g, (" + ref + " - julianday(MAX(p.recorded_at))) * 24.0 AS h "
        "FROM gym_progression p JOIN gym_exercises e ON e.id = p.exercise_id "
        "WHERE e.tier = 1 AND (p.phase IS NULL OR p.phase != 'warm') "
        + ("AND p.recorded_at < ? " if at else '')
        + ("AND p.id NOT IN (%s) " % ','.join('?' * len(ex)) if ex else '')
        + "GROUP BY e.muscle_group", ((at, at) if at else ()) + tuple(ex)).fetchall()
    conn.close()
    got = {r['g']: max(0.0, r['h']) for r in rows if r['h'] is not None}
    return {g: (round(got[g], 2) if g in got else None) for g in CYCLE_GROUPS}


def _next_day(day):
    from datetime import date, timedelta
    return (date.fromisoformat(day) + timedelta(days=1)).isoformat()


def _rung_at(ex, i, tier=2):
    """Label of rung i on the exercise's own ladder (D70: its override, if any)."""
    tt = ex.get('tracking_type') or 'weight_reps'
    return acc.rung_label(acc.rungs(ex.get('tier', tier), tt, acc.scheme_of(ex))[i], tt)


def _mastered_on(ex, day):
    """Rung labels that reached mastery ON `day` (crossed T between before and after it)."""
    tier, tt, sc = ex['tier'], ex.get('tracking_type') or 'weight_reps', acc.scheme_of(ex)
    before, _ = acc.history(ex['id'], tier, tt, before_day=day, scheme=sc)
    after, _ = acc.history(ex['id'], tier, tt, before_day=_next_day(day), scheme=sc)
    T, rs = acc.mastery_for(tier), acc.rungs(tier, tt, sc)
    out = []
    for w, a in after.items():
        b = before.get(w, [0] * len(a))
        out += [acc.rung_label(rs[i], tt) for i in range(len(a)) if b[i] < T <= a[i]]
    return out


def rotation(group, bank=None):
    """T1 lifts for a group in suggestion order (D42).

    Stay on a lift until it masters a rung: the group's most recently worked T1
    lift (its FOCUS) is suggested first. Once its last session mastered a rung,
    the least-recent other lift comes first instead (never-logged first; ties
    sort_order, name) and the old focus drops to the back. Only days before today
    count, so the suggestion never shifts mid-session. Ramp-up sets don't count."""
    bank = bank or _bank()
    conn = gb._gym_db()
    last = {r['exercise_id']: r['last'] for r in conn.execute(
        "SELECT exercise_id, MAX({d}) AS last FROM gym_progression "
        "WHERE (phase IS NULL OR phase != 'warm') AND {d} < {today} GROUP BY exercise_id".format(
            d=gb._training_day('recorded_at'), today=gb.TODAY_SQL)).fetchall()}
    conn.close()
    lifts = [e for e in bank.values() if e['tier'] == 1 and e['muscle_group'] == group and _live(e)]
    lifts.sort(key=lambda e: (last.get(e['id']) is not None, last.get(e['id']) or '', e['sort_order'] or 0, e['name']))
    done = [e for e in lifts if last.get(e['id'])]
    focus = max(done, key=lambda e: last[e['id']]) if done else None
    mastered = _mastered_on(focus, last[focus['id']]) if focus else []
    if focus and not mastered:
        lifts = [focus] + [e for e in lifts if e is not focus]
    elif focus:
        lifts = [e for e in lifts if e is not focus] + [focus]
    out = []
    for e in lifts:
        role = None
        if focus and e is focus:
            role = 'done' if mastered else 'focus'
        elif focus and mastered and not out:
            role = 'next'
        out.append({'id': e['id'], 'name': e['name'], 'last_day': last.get(e['id']), 'role': role,
                    'mastered': mastered if role == 'done' else None})
    return out


def fajin_for(group, bank=None):
    bank = bank or _bank()
    fj = sorted((e for e in bank.values() if e['tier'] == 4 and e['muscle_group'] == group and _live(e)),
                key=lambda e: (e['sort_order'] or 0, e['name']))
    return fj[0] if fj else None


def _rank(hours):
    big = float('inf')
    return sorted(CYCLE_GROUPS, key=lambda g: (-(hours[g] if hours[g] is not None else big), CYCLE_GROUPS.index(g)))


def overdue(h):
    return OVERDUE_CAP if h is None else min(h / CYCLE_HOURS, OVERDUE_CAP)


def blend(hours, fatigue_state):
    """D44: rank = overdue x fresh^2. Scores within SCORE_TIE go round-robin:
    the group waiting longest since its T1 first (never-trained first, then the
    chest -> back -> legs -> shoulders order). The clock itself is
    untouched (strict, T1 only)."""
    fg = (fatigue_state or {}).get('groups') or {}
    score = {g: round(overdue(hours[g]) * (fg.get(g, {}).get('fresh', 1.0) ** 2), 3) for g in CYCLE_GROUPS}
    wait = lambda g: float('inf') if hours[g] is None else hours[g]
    left, out = list(CYCLE_GROUPS), []
    while left:
        top = max(score[g] for g in left)
        pick = max((g for g in left if top - score[g] < SCORE_TIE), key=lambda g: (wait(g), -CYCLE_GROUPS.index(g)))
        out.append(pick)
        left.remove(pick)
    return out, score


def recommend(hours=None, bank=None, fatigue_state=None):
    hours = hours if hours is not None else clock_hours()
    bank = bank or _bank()
    strict = _rank(hours)
    if fatigue_state is None:
        try:
            fatigue_state = fz.state()
        except Exception:
            fatigue_state = None
    ranked, score = blend(hours, fatigue_state) if fatigue_state else (strict, {})
    rot = {g: rotation(g, bank) for g in CYCLE_GROUPS}
    return {'groups': ranked[:2], 'ranked': ranked, 'strict': strict, 'score': score,
            'overdue': {g: round(overdue(hours[g]), 2) for g in CYCLE_GROUPS},
            'hours': hours, 'threshold_h': CYCLE_HOURS,
            'rotation': rot, 'lifts': {g: (rot[g][0]['id'] if rot[g] else None) for g in CYCLE_GROUPS},
            'fajin': {g: ((lambda f: {'id': f['id'], 'name': f['name']} if f else None)(fajin_for(g, bank)))
                      for g in CYCLE_GROUPS}}


# ── Classification (classification.md) ──────────────────────────────────────
def t1_refs(exercise_ids, before_day=None):
    """{exercise_id: reference kg} for the ramp-up rule (D41): the heaviest set of
    <= RAMP_REF_MAX_REPS reps on each lift's last RAMP_REF_DAYS training days before
    `before_day` (default today). Plain SQL on purpose: no stamping, no history(),
    so it is safe to call while stamping."""
    ids = sorted({int(i) for i in exercise_ids if i})
    if not ids:
        return {}
    rhs, params = gb._day_sql(before_day)
    conn = gb._gym_db()
    rows = conn.execute(
        "SELECT exercise_id AS e, {d} AS d, MAX(weight_kg) AS w FROM gym_progression "
        "WHERE exercise_id IN ({q}) AND {d} < {rhs} AND reps BETWEEN 1 AND ? AND weight_kg IS NOT NULL "
        "GROUP BY exercise_id, {d} ORDER BY d DESC".format(
            d=gb._training_day('recorded_at'), q=','.join('?' * len(ids)), rhs=rhs),
        tuple(ids) + tuple(params) + (RAMP_REF_MAX_REPS,)).fetchall()
    conn.close()
    seen, out = {}, {}
    for r in rows:
        n = seen.get(r['e'], 0)
        if n < RAMP_REF_DAYS:
            seen[r['e']] = n + 1
            out[r['e']] = max(out.get(r['e'], 0.0), float(r['w'] or 0))
    return out


def _light(s, ref, rep_max):
    w, r = float(s.get('weight_kg') or 0), int(s.get('reps') or 0)
    return (bool(ref) and w < RAMP_FRACTION * ref) or (r > rep_max and (not ref or w < ref))


def ramp_ids(sets, refs):
    """Set ids of T1 RAMP-UPS (D41, retired by D59: no longer called by
    classification; kept as a pure function and for its tests).

    A T1 set is LIGHT when it is under RAMP_FRACTION of the lift's reference
    weight, or above the T1 rep range (> 6) without reaching the reference (or
    with no reference yet). A light set is a ramp-up only if real work FOLLOWS it
    that day: a heavier working set of the same lift, or any working set of
    another T1 lift. A light set with nothing after it is a light day, and counts.
    Once a lift has a working set, its later sets are back-offs, never ramp-ups.
    Receipt overrides ('warm' / 'work') always win."""
    rep_max = max(acc.SCHEMES[1]['reps'])
    t1 = [s for s in sets if s.get('tier') == 1]
    ramp, later_max, later_lifts = set(), {}, set()
    for s in reversed(t1):                                   # what follows each set?
        e, ov = s['exercise_id'], s.get('phase_override')
        w = float(s.get('weight_kg') or 0)
        if ov == 'warm':
            ramp.add(s['id'])
            continue
        if ov != 'work' and _light(s, refs.get(e), rep_max) and (
                later_max.get(e, -1.0) > w or any(x != e for x in later_lifts)):
            ramp.add(s['id'])
            continue
        later_max[e] = max(later_max.get(e, -1.0), w)
        later_lifts.add(e)
    worked = set()
    for s in t1:                                             # back-offs stay working
        e = s['exercise_id']
        if s['id'] in ramp and e in worked and s.get('phase_override') != 'warm':
            ramp.discard(s['id'])
        if s['id'] not in ramp:
            worked.add(e)
    return ramp


def ramps_for(sets, day=None):
    """D59: T1 sets are never detected as ramp-ups any more (warm-ups are T2/T3
    sets before a T1; T1 lead-in sets aren't logged). Only a T1 set marked warm
    by hand counts as one; past ramp-ups were frozen as such (programs.ensure_schema)."""
    return {s['id'] for s in sets if s.get('tier') == 1 and s.get('phase_override') == 'warm' and s.get('id')}


def _t1_ids(sets, ramp=frozenset()):
    ids = []
    for s in sets:
        if s.get('tier') == 1 and s.get('id') not in ramp and s['exercise_id'] not in ids:
            ids.append(s['exercise_id'])
    return ids


def slot_groups(sets, plan, rec=None, ramp=frozenset(), at=None):
    """[group of slot 1, group of slot 2]: actual T1 if logged, else plan, else
    recommendation. For a past day pass `at` (its first set's time) so the
    fallback ranks by the clock as it stood that day, not by today's."""
    by_id = {}
    for s in sets:
        by_id.setdefault(s['exercise_id'], s.get('muscle_group'))
    actual = []
    for i in _t1_ids(sets, ramp):
        if by_id[i] not in actual:
            actual.append(by_id[i])
    planned = list((plan or {}).get('groups') or [])[:2]
    if len(planned) == 2:
        # D60: the rings follow the PLAN, never the order you log in. A T1 from
        # an unplanned group takes the planned slot nobody has started yet.
        out = list(planned)
        for g in actual:
            if g in out:
                continue
            free = [k for k, pg in enumerate(out) if pg not in actual]
            if not free:
                break
            out[free[0]] = g
        return out
    actual = actual[:2]
    pool = list(planned)
    if len(pool) < 2:
        # Only the clock ranking is needed here. Not recommend(): its lift
        # rotation reads history(), which stamps sessions, which calls this.
        pool += rec['ranked'] if rec else _rank(clock_hours(at=at))
    out = list(actual)
    for g in pool:
        if len(out) >= 2:
            break
        if g not in out:
            out.append(g)
    return out[:2]


def primers_for(plan):
    """{exercise_id: group} of the plan's primers (D61). Only a T2/T3 primer needs
    this: a Fa Jin is tier 4 and tags itself."""
    return {ex_id: g for g, ex_id in ((plan or {}).get('fj') or {}).items() if ex_id}


def classify(sets, slot_g, ramp=frozenset(), primers=None):
    """One phase tag per set (R0-R6). `ramp`: ids of sets marked warm by hand
    (D59). `primers`: {exercise_id: group} from the plan (D61); a T2/T3 primer
    logged before its group's first T1 set is a warm-up, even after the other
    T1 has started (pr1 -> T1 #1 -> pr2 -> T1 #2)."""
    first = next((i for i, s in enumerate(sets) if s.get('tier') == 1 and s.get('id') not in ramp), None)
    first_g = {}
    for i, s in enumerate(sets):
        if s.get('tier') == 1 and s.get('id') not in ramp:
            first_g.setdefault(s.get('muscle_group'), i)
    primers = primers or {}
    t1 = _t1_ids(sets, ramp)
    day_groups = set(slot_g)

    def working(s):
        g = s.get('muscle_group')
        if g in T2_GROUPS or g in day_groups:
            return 't2'
        if g in PART_OF:
            return 'goal:' + PART_OF[g]
        return None

    tags = []
    for i, s in enumerate(sets):
        tier, g, ov = s.get('tier'), s.get('muscle_group'), s.get('phase_override')
        if g == 'cardio' or s.get('tracking_type') == 'cardio':
            tags.append(None)
        elif tier == 4:
            tags.append('fj2' if (len(slot_g) > 1 and slot_g[1] == g and slot_g[0] != g) else 'fj1')
        elif tier == 1:
            if s.get('id') in ramp:
                tags.append('warm')
            elif g in slot_g[:2]:                     # D60: the slot is the group's, not the first lift's
                tags.append('t1a' if slot_g[0] == g else 't1b')
            else:
                tags.append('t1a' if s['exercise_id'] == t1[0] else 't1b')
        elif tier in (2, 3):
            if ov == 'work':
                tags.append(working(s))
            elif ov == 'warm' or first is None or i < first:
                tags.append('warm')
            elif primers.get(s['exercise_id']) == g and i < first_g.get(g, len(sets)):
                tags.append('warm')
            else:
                tags.append(working(s))
        else:
            tags.append(None)
    return tags


def session_kind(sets, tags=None):
    if not sets:
        return None
    worked_t1 = (any(t in ('t1a', 't1b') for t in tags) if tags is not None
                 else any(s.get('tier') == 1 for s in sets))
    if worked_t1:
        return 'training'
    if any(s.get('muscle_group') != 'cardio' and s.get('tracking_type') != 'cardio' for s in sets):
        return 'recovery'
    return 'cardio'


# ── Evaluation (completion-and-goals.md) ─────────────────────────────────────
def _ex_sets(sets, tags, tag, exercise_id=None):
    return [s for s, t in zip(sets, tags) if t == tag and (exercise_id is None or s['exercise_id'] == exercise_id)]


def _by_exercise(sets, tags, pred):
    out = {}
    for s, t in zip(sets, tags):
        if pred(t):
            out.setdefault(s['exercise_id'], []).append(s)
    return out


def evaluate(sets, plan=None, day=None):
    bank = _bank()
    ramp = ramps_for(sets, day)
    hours = clock_hours(ramp)
    # Fatigue needs each live set's phase; warm-ups don't depend on slot groups,
    # so a provisional classification is exact for what fatigue reads (warm or not).
    prelim = classify(sets, [], ramp)
    try:
        fstate = fz.state(phases={s['id']: t for s, t in zip(sets, prelim) if s.get('id')},
                          session_ids=[s['id'] for s in sets if s.get('id')])
    except Exception:
        fstate = None
    rec = recommend(hours, bank, fstate)
    past_at = sets[0].get('recorded_at') if (sets and day and day < gb.training_today()) else None
    groups = slot_groups(sets, plan, None if past_at else rec, ramp, at=past_at)
    tags = classify(sets, groups, ramp, primers_for(plan))
    plan = plan or {}
    skips = set(plan.get('skips') or [])
    closed = set(plan.get('closed') or [])
    # D64: exercises stopped early on purpose. They bank nothing and change no
    # count; the flag only lets the UI say "cut short" instead of leaving the
    # exercise looking outstanding.
    short = {int(i) for i in (plan.get('short') or []) if str(i).lstrip('-').isdigit()}
    p2 = plan.get('p2') or {}
    t1 = _t1_ids(sets, ramp)

    # T1 slots
    slots = []
    for i, key in enumerate(('t1a', 't1b')):
        g = groups[i] if i < len(groups) else None
        tagged = _by_exercise(sets, tags, lambda t, k=key: t == k)
        planned_id = (plan.get('lifts') or {}).get(g) or rec['lifts'].get(g)
        best_id, best, any_pass = None, None, False
        for ex_id, ss in tagged.items():
            ex = bank.get(ex_id, {})
            b = acc.best_for_day(ex.get('tier', 1), ex.get('tracking_type') or 'weight_reps', ss, acc.scheme_of(ex))
            if b and b['hi'] >= 0:
                any_pass = True
            k = (b['hi'] if b else -1, b['q'] if b else 0)
            if best is None or k > best[0]:
                best, best_id = (k, b), ex_id
        ex_id = best_id or (t1[i] if i < len(t1) else None) or planned_id
        ex = bank.get(ex_id) or {}
        b = best[1] if best else None
        track = acc.exercise_track(ex, tagged.get(ex_id, []), before_day=day) if ex else None
        n_sets = sum(len(v) for v in tagged.values())
        slots.append({
            'key': key, 'group': g, 'exercise_id': ex_id, 'name': ex.get('name'),
            'planned': not tagged, 'sets': n_sets,
            # D60: a T1 is DONE once it has a set; a rung pass is the bonus on top.
            'q': min(b['q'], 3) if b else 0, 'done': n_sets > 0, 'passed': any_pass,
            'closed': key in closed, 'short': ex_id in short,
            'best': _rung_at(bank.get(best_id) or {}, b['hi'], 1) if b and b['hi'] >= 0 else None,
            'weight': b['weight'] if b else (track or {}).get('weight'),
            'track': track,
        })

    # Fa Jin wedges
    fajin = []
    for i, key in enumerate(('fj1', 'fj2')):
        g = groups[i] if i < len(groups) else None
        pick = bank.get(((plan.get('fj') or {}).get(g)) or 0) if g else None      # chosen on the skeleton (D51)
        ok_pick = bool(pick and pick.get('muscle_group') == g and _live(pick) and pick.get('tier') in (2, 3, 4))
        fx = pick if ok_pick else (fajin_for(g, bank) if g else None)
        if fx and fx.get('tier') in (2, 3):         # D61: a same-group T2/T3 primer = a planned warm-up
            n = sum(1 for s, t in zip(sets, tags) if s['exercise_id'] == fx['id'] and t == 'warm')
        else:
            n = len(_ex_sets(sets, tags, key))
        fajin.append({'key': key, 'group': g, 'exercise_id': fx['id'] if fx else None,
                      'name': fx['name'] if fx else None, 'sets': n, 'target': acc.FAJIN_TARGET,
                      'chosen': bool(ok_pick), 'kind': 'warmup' if fx and fx.get('tier') in (2, 3) else 'fajin',
                      'closed': ('pr1', 'pr2')[i] in closed,
                      'done': n >= acc.FAJIN_TARGET, 'na': fx is None and n == 0,
                      'skipped': n == 0 and (key in skips or slots[i]['sets'] > 0)})

    # Supporting T2 (required): SUPPORT_SETS sets of one T2 (D60); a pass is the bonus.
    t2 = {'done': False, 'what': None, 'by_group': {}, 'other': 0, 'sets': 0, 'n': 0,
          'planned': p2.get('t2'), 'closed': 't2' in closed, 'passed': False}
    by_t2 = _by_exercise(sets, tags, lambda t: t == 't2')
    for ex_id, ss in sorted(by_t2.items(), key=lambda kv: (kv[0] != p2.get('t2'), -len(kv[1]))):
        ex = bank.get(ex_id, {})
        b = acc.best_for_day(ex.get('tier', 2), ex.get('tracking_type') or 'weight_reps', ss, acc.scheme_of(ex))
        passed = bool(b and b['hi'] >= 0)
        ok = enough(ex, ss)                       # D64: 3 sets, or a banking 2
        prog = SUPPORT_SETS if ok else min(len(ss), SUPPORT_SETS)
        t2['sets'] += len(ss)
        if t2['what'] is None or (ok and not t2['done']):
            t2['n'] = len(ss)
            t2['what'] = {'exercise_id': ex_id, 'name': ex.get('name'), 'sets': len(ss),
                          'short': ex_id in short,
                          'rung': _rung_at(ex, b['hi'], 2) if passed else None,
                          'weight': b['weight'] if b else None}
        if ok:
            t2['done'] = True
        t2['passed'] = t2['passed'] or passed
        g = ex.get('muscle_group')
        if g in groups:
            t2['by_group'][g] = max(t2['by_group'].get(g, 0), prog)
        else:
            t2['other'] = max(t2['other'], prog)

    # Standing goals
    goals = {}
    for p, g in STANDING.items():
        if g in groups:
            i = groups.index(g)
            goals[p] = {'group': g, 'ok': slots[i]['done'], 'via': 'T1 #%d' % (i + 1), 'what': None, 'n': slots[i]['sets'],
                        'planned': None, 'closed': p in closed}
            continue
        hit, best_n, g_ok = None, 0, False
        for ex_id, ss in sorted(_by_exercise(sets, tags, lambda t, p=p: t == 'goal:' + p).items(),
                                key=lambda kv: (kv[0] != (p2.get('goals') or {}).get(p), -len(kv[1]))):
            ex = bank.get(ex_id, {})
            ok = enough(ex, ss)                   # D64
            if ok and not g_ok:                   # a qualifying exercise wins the slot
                g_ok, best_n = True, len(ss)
                hit = {'exercise_id': ex_id, 'name': ex.get('name'), 'sets': len(ss), 'short': ex_id in short}
            elif not g_ok and (len(ss) > best_n or hit is None):
                best_n = max(best_n, len(ss))
                hit = {'exercise_id': ex_id, 'name': ex.get('name'), 'sets': len(ss), 'short': ex_id in short}
        goals[p] = {'group': g, 'ok': g_ok, 'via': None, 'what': hit, 'n': best_n,
                    'planned': (p2.get('goals') or {}).get(p), 'closed': p in closed}

    missing = [lab for lab, ok in (('T1 #1', slots[0]['done']), ('T1 #2', slots[1]['done']), ('T2', t2['done'])) if not ok]
    warm_n = sum(1 for t in tags if t == 'warm')
    any_t1 = bool(t1)
    stage = 'pre' if not any_t1 else ('post' if slots[0]['done'] and slots[1]['done'] else 'mid')
    # D61: the guided flow. Phase 2 (supporting T2 + standing goals) opens once
    # Finished has been tapped on both T1s.
    flow = {'closed': sorted(closed), 'short': sorted(short),
            'phase2': 't1a' in closed and 't1b' in closed, 'p2': p2}
    active = next((t for t in reversed(tags) if t), None)
    return {
        'key': KEY, 'label': LABEL, 'tags': tags, 'groups': groups,
        'plan': plan or None, 'has_plan': bool(plan.get('groups')),
        'warm': {'sets': warm_n, 'done': any_t1, 'provisional': not any_t1 and warm_n > 0},
        'fajin': fajin, 'slots': slots, 't2': t2, 'goals': goals,
        'gate': {'ready': not missing, 'missing': missing}, 'flow': flow,
        'kind': session_kind(sets, tags), 'stage': stage, 'active': active,
        'clock': {'hours': hours, 'threshold_h': CYCLE_HOURS, 'rank': rec['ranked'][:2], 'groups': list(CYCLE_GROUPS),
                  'strict_rank': rec['strict'][:2]},
        'recommend': {'groups': rec['groups'], 'lifts': rec['lifts'], 'rotation': rec['rotation'], 'fajin': rec['fajin'],
                      'ranked': rec['ranked'], 'strict': rec['strict'], 'score': rec['score'], 'overdue': rec['overdue']},
        'fatigue': fstate,
    }


# ── Home week board (logic/shared/ui-components.md § Week board) ────────────
def _mini_pair_svg(slots):
    """Two small rings in the T1 groups' colours, a third per qualifying set."""
    import math
    colors = {'chest': '#e07a7a', 'back': '#6b93c9', 'legs': '#7fb069', 'shoulders': '#d4a574'}

    def arcp(cx, r, a0, a1):
        p = lambda a: (cx + math.cos(math.radians(a)) * r, 11 + math.sin(math.radians(a)) * r)
        (x0, y0), (x1, y1) = p(a0), p(a1)
        return 'M%.2f %.2f A%d %d 0 0 1 %.2f %.2f' % (x0, y0, r, r, x1, y1)
    s = '<svg width="44" height="22" viewBox="0 0 44 22" aria-hidden="true">'
    for i in range(2):
        cx = 11 + i * 22
        s += '<circle cx="%d" cy="11" r="8" fill="none" stroke="#1f242b" stroke-width="3.5"/>' % cx
        sl = slots[i] if i < len(slots) else None
        if sl:
            n = 3 if sl['done'] else sl['q']
            for k in range(n):
                s += '<path d="%s" stroke="%s" stroke-width="3.5" fill="none"/>' % (
                    arcp(cx, 8, -90 + k * 120 + 6, -90 + (k + 1) * 120 - 6), colors.get(sl['group'], '#d4a574'))
    return s + '</svg>'


def week_summary(monday_iso, sunday_iso):
    """Per-day glyph data + CYCLE_HOURS coverage for the home week board."""
    from datetime import date as _d, datetime as _dt
    from . import get_plan, ensure_stamped
    ensure_stamped()                     # columns exist + past days carry their phases
    bank = _bank()
    conn = gb._gym_db()
    rows = conn.execute(
        "SELECT p.id, p.exercise_id, p.weight_kg, p.reps, p.duration_s, p.phase_override, p.recorded_at, {d} AS day "
        "FROM gym_progression p WHERE {d} BETWEEN ? AND ? ORDER BY p.recorded_at, p.id".format(
            d=gb._training_day('p.recorded_at')), (monday_iso, sunday_iso)).fetchall()
    t1 = conn.execute(
        "SELECT p.id, e.muscle_group AS g, (julianday(p.recorded_at) - julianday(?, 'utc')) * 24.0 AS h "
        "FROM gym_progression p JOIN gym_exercises e ON e.id = p.exercise_id "
        "WHERE e.tier = 1 AND (p.phase IS NULL OR p.phase != 'warm') "
        "AND julianday(p.recorded_at) < julianday(?, '+1 day', 'utc') "
        "ORDER BY p.recorded_at", (monday_iso + ' 00:00:00', sunday_iso + ' 00:00:00')).fetchall()
    now_h = conn.execute("SELECT (julianday('now') - julianday(?, 'utc')) * 24.0 AS h", (monday_iso + ' 00:00:00',)).fetchone()['h']
    conn.close()
    per_day = {}
    for r in rows:
        ex = bank.get(r['exercise_id'], {})
        per_day.setdefault(r['day'], []).append({
            'id': r['id'], 'exercise_id': r['exercise_id'], 'weight_kg': r['weight_kg'], 'reps': r['reps'],
            'duration_s': r['duration_s'], 'phase_override': r['phase_override'], 'tier': ex.get('tier'),
            'recorded_at': r['recorded_at'],
            'muscle_group': ex.get('muscle_group'), 'tracking_type': ex.get('tracking_type')})
    days, ramped = {}, set()
    for day, sets in per_day.items():
        plan = get_plan(day)
        ramp = ramps_for(sets, day)
        ramped |= ramp
        groups = slot_groups(sets, plan, None, ramp, at=sets[0]['recorded_at'])
        tags = classify(sets, groups, ramp, primers_for(plan))
        kind = session_kind(sets, tags)
        slots = []
        for i, key in enumerate(('t1a', 't1b')):
            ss = [s for s, t in zip(sets, tags) if t == key]
            if not ss:
                slots.append(None)
                continue
            b = acc.best_for_day(1, 'weight_reps', ss, acc.scheme_of(bank.get(ss[0].get('exercise_id'))))
            slots.append({'group': ss[0]['muscle_group'], 'q': min(b['q'], 3) if b else 0, 'done': bool(b and b['hi'] >= 0)})
        days[day] = {'kind': kind, 'slots': slots, 'svg': _mini_pair_svg(slots) if kind == 'training' else '',
                     'label': ' · '.join({'chest': 'CHEST', 'back': 'BACK', 'legs': 'LEGS', 'shoulders': 'SHLDR'}.get(s['group'], (s['group'] or '')[:5].upper()) for s in slots if s)}
    # Coverage: each T1 set covers [t, t + CYCLE_HOURS]; carry-in from before Monday counts.
    span = 168.0
    elapsed = max(0.0, min(span, now_h or 0))
    rows_out, covered = [], 0.0
    for g in CYCLE_GROUPS:
        times = [r['h'] for r in t1 if r['g'] == g and r['id'] not in ramped]
        ivs = []
        for t in times:
            a, b2 = max(0.0, t), min(span, t + CYCLE_HOURS)
            if b2 <= 0 or a >= span:
                continue
            if ivs and a <= ivs[-1][1]:
                ivs[-1][1] = max(ivs[-1][1], b2)
            else:
                ivs.append([a, b2])
        covered += sum(max(0.0, min(b2, elapsed) - a) for a, b2 in ivs if a < elapsed)
        rows_out.append({'group': g, 'label': g.upper(),
                         'bands': [{'left': round(a / span * 100, 2), 'width': round((b2 - a) / span * 100, 2)} for a, b2 in ivs],
                         'dots': [round(t / span * 100, 2) for t in times if 0 <= t < span]})
    pct = round(covered / (elapsed * len(CYCLE_GROUPS)) * 100) if elapsed > 0 else None
    return {'days': days, 'coverage': rows_out, 'pct': pct, 'now_pct': round(elapsed / span * 100, 2),
            'hours': CYCLE_HOURS,
            'sessions': sum(1 for v in days.values() if v['kind'] == 'training'),
            'recovery': sum(1 for v in days.values() if v['kind'] == 'recovery')}
