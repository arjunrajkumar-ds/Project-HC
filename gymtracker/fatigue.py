"""Fatigue: how much work each muscle group is still carrying (shared asset).

Spec: logic/shared/fatigue.md. Programs read it; it reads only gym_progression
(the legacy engine in database.get_fatigue_state reads tables that have been
empty since July and is left untouched).

    LOAD (0-100 per group)   every working set deposits into its group, scaled
                             by tier, by effort (how close to failure, from the
                             lift's recent e1RM) and spilled into helper groups;
                             it drains linearly over the group's recovery time.
    SYSTEMIC (0-100)         heavy compounds also tire the whole body; drains
                             over 48 h and trims every group's freshness a little.
    RECOVERY FACTOR          each group's drain time, learned: "feels sore/fresh"
                             check-ins (+/-15%) and performance at finish (+/-5%).
    ACUTE : CHRONIC          last 7 days of deposits against the 28-day weekly
                             average; a jump is flagged as a spike.

Pure SQL reads, no history() and no stamping, so it is safe to call while a
session is being stamped.
"""
import calendar
import json
from datetime import datetime, timedelta

from . import gym_bank as gb

GROUPS = ('chest', 'back', 'legs', 'shoulders', 'arms', 'core')
BASE = {1: 22.0, 2: 15.0, 3: 11.0, 4: 4.0}          # deposit per working set at effort 1.0
WARM = 0.4                                           # warm-ups deposit 40%
REC_H = {'legs': 72.0, 'back': 72.0, 'chest': 60.0, 'shoulders': 48.0, 'arms': 36.0, 'core': 36.0}
READY = 35.0                                         # load at or under this = ready
LOADED = 60.0
SPILL = {                                            # (group, function) -> {helper: share}
    ('chest', 'press'): {'arms': .5, 'shoulders': .4}, ('chest', 'fly'): {'arms': .5, 'shoulders': .3},
    ('back', 'upper'): {'arms': .4}, ('back', 'posterior'): {'legs': .5, 'core': .4},
    ('legs', 'compound'): {'core': .3}, ('legs', None): {'core': .3},
    ('legs', 'hamstring'): {'back': .3}, ('legs', 'glutes'): {'core': .3},
    ('shoulders', 'press'): {'arms': .5, 'core': .2},
}
# Effort: reps in reserve (RIR) from the lift's recent best e1RM (Epley).
EFFORT_MIN, EFFORT_MAX = 0.6, 1.2                    # far from failure .. at failure (1.0 at ~2 in reserve)
E1RM_DAYS, E1RM_MAX_REPS = 90, 12
# Systemic: T1 sets tax the whole body, squat/hinge/row patterns most.
SYS_T1, SYS_T2, SYS_HEAVY, SYS_REC_H, SYS_WEIGHT = 7.0, 2.5, 1.4, 48.0, 0.3
SYS_HEAVY_PATTERNS = {('back', 'posterior'), ('legs', 'compound'), ('legs', None), ('legs', 'hamstring')}
# Acute:chronic
SPIKE_RATIO, SPIKE_MIN_ACUTE, CHRONIC_MIN = 1.5, 60.0, 20.0
# Learning
CHECKIN = {'sore': 0.15, 'fresh': -0.15}
PERF_STEP, PERF_LOW, PERF_HIGH, PERF_SAME_LOAD = 0.05, 0.93, 0.98, 0.95
FACTOR_MIN, FACTOR_MAX = 0.5, 2.0
WINDOW_DAYS = 120


# ── storage ──────────────────────────────────────────────────────────────────
def ensure_schema():
    conn = gb._gym_db()
    fresh = not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='gym_recovery_events'").fetchone()
    conn.execute("""CREATE TABLE IF NOT EXISTS gym_recovery_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, muscle_group TEXT NOT NULL, day TEXT NOT NULL,
        session_id INTEGER, kind TEXT NOT NULL, delta REAL NOT NULL, note TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_gym_rec_perf ON gym_recovery_events(session_id, muscle_group) "
                 "WHERE kind = 'perf'")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_gym_rec_checkin ON gym_recovery_events(day, muscle_group) "
                 "WHERE kind = 'checkin'")
    conn.commit()
    conn.close()
    if fresh:
        _backfill_learning()


def _backfill_learning():
    """Once, when the events table is first created: learn from every stamped
    past training session, oldest first, using the phases already stamped."""
    conn = gb._gym_db()
    cols = {r[1] for r in conn.execute("PRAGMA table_info(gym_progression)")}
    scols = {r[1] for r in conn.execute("PRAGMA table_info(gym_sessions)")}
    if 'phase' not in cols or 'kind' not in scols:
        conn.close()
        return
    sids = [r[0] for r in conn.execute("SELECT id FROM gym_sessions WHERE kind = 'training' ORDER BY performed_at, id")]
    conn.close()
    for sid in sids:
        conn = gb._gym_db()
        rows = [dict(r) for r in conn.execute(
            "SELECT p.id, p.exercise_id, p.weight_kg, p.reps, p.recorded_at, p.phase, e.muscle_group, e.tracking_type "
            "FROM gym_progression p JOIN gym_exercises e ON e.id = p.exercise_id WHERE p.session_id = ? "
            "ORDER BY p.recorded_at, p.id", (sid,))]
        conn.close()
        try:
            learn_from_session(sid, rows, [r['phase'] for r in rows])
        except Exception:
            pass


def factors(exclude_session=None, known_at=None):
    """{group: drain-time multiplier}, the clamped product of every learned nudge.

    known_at = (utc datetime, training day): only what was known at that moment,
    so learning about a past session never reads lessons from after it —
    check-ins made before the moment, performance lessons from earlier training
    days. None = everything (now)."""
    ensure_schema()
    conn = gb._gym_db()
    rows = conn.execute("SELECT muscle_group, delta, session_id, kind, day, created_at "
                        "FROM gym_recovery_events").fetchall()
    conn.close()
    cut = known_at and (known_at[0].strftime('%Y-%m-%d %H:%M:%S'), known_at[1])
    f = {g: 1.0 for g in GROUPS}
    for r in rows:
        if exclude_session is not None and r['session_id'] == exclude_session:
            continue
        if cut and (str(r['created_at']) > cut[0] if r['kind'] == 'checkin' else str(r['day']) >= cut[1]):
            continue
        if r['muscle_group'] in f:
            f[r['muscle_group']] *= 1.0 + float(r['delta'])
    return {g: min(FACTOR_MAX, max(FACTOR_MIN, v)) for g, v in f.items()}


def due_series(start_h=-96, end_h=48, step_h=2, now=None, exclude_ids=()):
    """Per clock group, whether it was / will be past CYCLE_HOURS at each sample (no new T1s ahead).
    exclude_ids: today's T1 warm-ups, which are not stamped 'warm' yet (as clock_hours)."""
    from .programs.cycle import CYCLE_GROUPS, CYCLE_HOURS
    now = now or datetime.utcnow()
    nh = _hours(now)
    rows = _rows(now - timedelta(days=WINDOW_DAYS))
    skip = set(exclude_ids or ())
    t1 = {g: sorted(_hours(_ts(r['recorded_at'])) for r in rows if r['tier'] == 1 and r['muscle_group'] == g
                    and r['phase'] != 'warm' and r['id'] not in skip) for g in CYCLE_GROUPS}
    out = {}
    for g in CYCLE_GROUPS:
        marks, flags = t1[g], []
        for h in range(start_h, end_h + 1, step_h):
            t = nh + h
            last = max((x for x in marks if x <= t), default=None)
            flags.append(last is None or (t - last) >= CYCLE_HOURS)
        out[g] = {'due': flags, 't1': [round(x - nh, 2) for x in marks if nh + start_h <= x <= nh]}
    return out


def checkins(day=None):
    ensure_schema()
    d = day or gb.training_today()
    conn = gb._gym_db()
    rows = conn.execute("SELECT muscle_group, delta FROM gym_recovery_events WHERE kind = 'checkin' AND day = ?",
                        (d,)).fetchall()
    conn.close()
    return {r['muscle_group']: ('sore' if r['delta'] > 0 else 'fresh') for r in rows}


def set_checkin(group, feel, day=None):
    """feel: 'sore' | 'fresh' | None (clear). One check-in per group per training day."""
    if group not in GROUPS or feel not in (None, 'sore', 'fresh'):
        raise ValueError('bad check-in')
    ensure_schema()
    d = day or gb.training_today()
    conn = gb._gym_db()
    conn.execute("DELETE FROM gym_recovery_events WHERE kind = 'checkin' AND day = ? AND muscle_group = ?", (d, group))
    if feel:
        conn.execute("INSERT INTO gym_recovery_events (muscle_group, day, kind, delta, note) VALUES (?, ?, 'checkin', ?, ?)",
                     (group, d, CHECKIN[feel], feel))
    conn.commit()
    conn.close()


# ── reading sets ─────────────────────────────────────────────────────────────
def _ts(s):
    """'YYYY-MM-DD HH:MM:SS' (UTC). A legacy date-only row (import_history)
    has no time at all, so it counts as noon — the least-biased point in a
    training day. Back-dated sets carry a real 2 PM stamp (D56) and never take
    this branch. A 'T' separator is accepted."""
    v = str(s).replace('T', ' ')
    if len(v) <= 10:
        v = v[:10] + ' 12:00:00'
    return datetime.strptime(v[:19], '%Y-%m-%d %H:%M:%S')


def _hours(dt_utc):
    """Epoch hours for a naive UTC datetime (never via local time: DST-safe)."""
    return calendar.timegm(dt_utc.timetuple()) / 3600.0


def _rows(since):
    conn = gb._gym_db()
    cols = {r[1] for r in conn.execute("PRAGMA table_info(gym_progression)")}
    ph = 'p.phase' if 'phase' in cols else 'NULL'
    rows = conn.execute(
        "SELECT p.id, p.session_id, p.recorded_at, p.weight_kg, p.reps, p.duration_s, COALESCE(p.sets, 1) AS n, "
        "       " + ph + " AS phase, {d} AS day, e.id AS exercise_id, e.tier, e.muscle_group, e.function, e.tracking_type "
        "FROM gym_progression p JOIN gym_exercises e ON e.id = p.exercise_id "
        "WHERE p.recorded_at >= ? ORDER BY p.recorded_at, p.id".format(d=gb._training_day('p.recorded_at')),
        (since.strftime('%Y-%m-%d %H:%M:%S'),)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def epley(w, r):
    return float(w) * (1 + float(r) / 30.0)


def _e1rm_prior(rows):
    """{set id: the lift's best e1RM over the E1RM_DAYS before that set's day}."""
    by_ex = {}
    for r in rows:
        if (r['tracking_type'] or 'weight_reps') == 'weight_reps' and (r['weight_kg'] or 0) > 0 \
                and 0 < (r['reps'] or 0) <= E1RM_MAX_REPS:
            b = by_ex.setdefault(r['exercise_id'], {})
            b[r['day']] = max(b.get(r['day'], 0.0), epley(r['weight_kg'], r['reps']))
    out = {}
    for r in rows:
        days = by_ex.get(r['exercise_id'])
        if not days:
            continue
        lo = (datetime.strptime(r['day'], '%Y-%m-%d') - timedelta(days=E1RM_DAYS)).strftime('%Y-%m-%d')
        best = max((v for d, v in days.items() if lo <= d < r['day']), default=None)
        if best:
            out[r['id']] = best
    return out


def effort(set_row, prior_e1rm):
    """0.6-1.3: how close to failure the set was (1.0 at ~2 reps in reserve)."""
    w, r = set_row.get('weight_kg') or 0, set_row.get('reps') or 0
    if not prior_e1rm or w <= 0 or r <= 0 or (set_row.get('tracking_type') or 'weight_reps') != 'weight_reps':
        return 1.0
    max_reps = max(0.0, 30.0 * (prior_e1rm / float(w) - 1.0))
    rir = max(0.0, max_reps - r)
    return min(EFFORT_MAX, max(EFFORT_MIN, 1.2 - 0.1 * rir))


def deposits(rows, phases=None, exclude_ids=()):
    """[(epoch_h, {group: amount}, systemic, set_id, primary group)] for working + warm-up sets."""
    phases = phases or {}
    prior = _e1rm_prior(rows)
    out = []
    for r in rows:
        g, tier = r['muscle_group'], r['tier']
        if r['id'] in exclude_ids or g not in GROUPS or tier not in BASE or r['tracking_type'] == 'cardio':
            continue
        ph = phases.get(r['id'], r['phase'])
        if ph is None and r['phase'] is None and r['id'] in phases:
            continue                                      # live tag None = no phase (cardio etc.)
        warm = ph == 'warm'
        f = 1.0 if tier == 4 else effort(r, prior.get(r['id']))
        amt = BASE[tier] * (1 if tier == 4 else int(r['n'] or 1)) * f * (WARM if warm else 1.0)
        d = {g: amt}
        for h, k in SPILL.get((g, r['function']), {}).items():
            d[h] = d.get(h, 0.0) + amt * k
        sysv = 0.0
        if tier == 1:
            sysv = SYS_T1 * f * (SYS_HEAVY if (g, r['function']) in SYS_HEAVY_PATTERNS else 1.0)
        elif tier == 2:
            sysv = SYS_T2 * f
        sysv *= (WARM if warm else 1.0) * int(r['n'] or 1)
        out.append((_hours(_ts(r['recorded_at'])), d, sysv, r['id'], g))
    return out


def _level(events, rec_h, t):
    """Linear-drain load at epoch hour t from [(h, amount)] sorted by h."""
    L, last = 0.0, None
    for h, a in events:
        if h > t:
            break
        if last is not None:
            L = max(0.0, L - (h - last) / rec_h * 100.0)
        L = min(100.0, L + a)
        last = h
    if last is None:
        return 0.0
    return max(0.0, L - (t - last) / rec_h * 100.0)


class Model:
    """Deposits + learned drain times, evaluated at any moment."""

    def __init__(self, phases=None, exclude_ids=(), now=None, exclude_session_factor=None, known_at=None):
        ensure_schema()
        self.now = now or datetime.utcnow()
        self.rows = _rows(self.now - timedelta(days=WINDOW_DAYS))
        self.deps = deposits(self.rows, phases, exclude_ids)
        self.factor = factors(exclude_session_factor, known_at)
        self.rec = {g: REC_H[g] * self.factor[g] for g in GROUPS}
        self.by_g = {g: [(h, d[g]) for h, d, _, _, _ in self.deps if g in d] for g in GROUPS}
        self.own = {g: [(h, d[g]) for h, d, _, _, p in self.deps if p == g] for g in GROUPS}   # direct work only
        self.sys = [(h, s) for h, _, s, _, _ in self.deps if s > 0]
        self.now_h = _hours(self.now)

    def load(self, g, t=None):
        return _level(self.by_g[g], self.rec[g], self.now_h if t is None else t)

    def systemic(self, t=None):
        return _level(self.sys, SYS_REC_H, self.now_h if t is None else t)

    def fresh(self, g, t=None):
        return (1 - self.load(g, t) / 100.0) * (1 - SYS_WEIGHT * self.systemic(t) / 100.0)

    def ready_in_h(self, g):
        L = self.load(g)
        return 0.0 if L <= READY else (L - READY) / 100.0 * self.rec[g]

    def acwr(self, g):
        """Direct work only (helper spill would flag arms/core on every heavy week)."""
        a = sum(x for h, x in self.own[g] if self.now_h - 7 * 24 <= h <= self.now_h)
        c = sum(x for h, x in self.own[g] if self.now_h - 28 * 24 <= h <= self.now_h) / 4.0
        ratio = round(a / c, 2) if c >= CHRONIC_MIN else None
        spike = a >= SPIKE_MIN_ACUTE and (ratio is None or ratio >= SPIKE_RATIO)
        return round(a, 1), round(c, 1), ratio, spike

    def series(self, start_h=-96, end_h=48, step_h=2):
        """Load per group from now+start_h to now+end_h. Past = what happened;
        future = the drain if you rest (no new deposits)."""
        pts = [self.now_h + h for h in range(start_h, end_h + 1, step_h)]
        out = {}
        for g in GROUPS:
            past = [x for x in self.by_g[g] if x[0] <= self.now_h]
            out[g] = [round(_level(self.by_g[g] if t <= self.now_h else past, self.rec[g], t), 1) for t in pts]
        sys_past = [x for x in self.sys if x[0] <= self.now_h]
        out['systemic'] = [round(_level(self.sys if t <= self.now_h else sys_past, SYS_REC_H, t), 1) for t in pts]
        return {'start_h': start_h, 'end_h': end_h, 'step_h': step_h, 'groups': out}


def _local(dt_utc):
    """UTC naive -> local wall time string (process TZ = Melbourne)."""
    from datetime import timezone
    return dt_utc.replace(tzinfo=timezone.utc).astimezone().strftime('%Y-%m-%d %H:%M')


def state(phases=None, session_ids=()):
    """Now. phases: {set_id: live tag} for today's unstamped sets.
    session_ids: ids of the live session's sets (for 'this session' deltas)."""
    m = Model(phases)
    base = Model(phases, exclude_ids=set(session_ids)) if session_ids else None
    ci = checkins()
    groups = {}
    for g in GROUPS:
        a, c, ratio, spike = m.acwr(g)
        rin = m.ready_in_h(g)
        groups[g] = {
            'load': round(m.load(g), 1), 'fresh': round(m.fresh(g), 3),
            'ready': m.load(g) <= READY, 'ready_in_h': round(rin, 1),
            'ready_at': _local(m.now + timedelta(hours=rin)) if rin > 0 else None,
            'recovery_h': round(m.rec[g], 1), 'factor': round(m.factor[g], 3),
            'acute': a, 'chronic': c, 'ratio': ratio, 'spike': spike,
            'session': round(m.load(g) - base.load(g), 1) if base else 0.0,
            'checkin': ci.get(g),
        }
    return {'groups': groups, 'systemic': round(m.systemic(), 1),
            'systemic_session': round(m.systemic() - base.systemic(), 1) if base else 0.0,
            'ready_line': READY, 'loaded_line': LOADED, 'systemic_weight': SYS_WEIGHT}


# ── learning from performance (stamped at finish) ────────────────────────────
def learn_from_session(session_id, sets, tags):
    """D47: compare each T1 lift's best e1RM today with its recent level, at a
    comparable weight, against how loaded its group was when the session began.
    Under-performing while 'ready' stretches the group's drain 5%; performing
    well while 'loaded' shortens it 5%. One event per (session, group), so
    re-stamping replaces rather than stacks. Returns {group: delta}."""
    ensure_schema()
    work = [(s, t) for s, t in zip(sets, tags) if t in ('t1a', 't1b')
            and (s.get('tracking_type') or 'weight_reps') == 'weight_reps'
            and (s.get('weight_kg') or 0) > 0 and 0 < (s.get('reps') or 0) <= E1RM_MAX_REPS]
    conn = gb._gym_db()
    conn.execute("DELETE FROM gym_recovery_events WHERE kind = 'perf' AND session_id = ?", (session_id,))
    conn.commit()
    conn.close()
    if not work:
        return {}
    t0 = min(_ts(s['recorded_at']) for s, _ in work if s.get('recorded_at'))
    conn = gb._gym_db()
    row = conn.execute("SELECT {d} AS d FROM gym_sessions WHERE id = ?".format(
        d=gb._training_day('performed_at')), (session_id,)).fetchone()
    conn.close()
    if not row:
        return {}
    day = row['d']
    # The load the group carried as the session began, with drain times as they
    # were known then (never lessons from later sessions or later check-ins).
    m = Model(now=t0 - timedelta(seconds=1), exclude_session_factor=session_id,
              known_at=(t0 - timedelta(seconds=1), day))
    per_g = {}
    for s, _ in work:
        per_g.setdefault(s['muscle_group'], {}).setdefault(s['exercise_id'], []).append(s)
    out = {}
    for g, lifts in per_g.items():
        if g not in GROUPS:
            continue
        verdicts = []
        for ex_id, ss in lifts.items():
            prior = _recent_level(ex_id, day)
            if not prior:
                continue
            top_w = max(float(s['weight_kg']) for s in ss)
            if top_w < PERF_SAME_LOAD * prior['top_w']:
                continue                                   # a deliberately lighter day says nothing
            verdicts.append(max(epley(s['weight_kg'], s['reps']) for s in ss) / prior['e1rm'])
        if not verdicts:
            continue
        perf, L0 = max(verdicts), m.load(g)
        delta = PERF_STEP if (L0 <= READY and perf < PERF_LOW) else (-PERF_STEP if (L0 > READY and perf >= PERF_HIGH) else 0.0)
        if delta:
            conn = gb._gym_db()
            conn.execute("INSERT INTO gym_recovery_events (muscle_group, day, session_id, kind, delta, note) "
                         "VALUES (?, ?, ?, 'perf', ?, ?)",
                         (g, day, session_id, delta, json.dumps({'perf': round(perf, 3), 'load_at_start': round(L0, 1)})))
            conn.commit()
            conn.close()
            out[g] = delta
    return out


def _recent_level(exercise_id, day, sessions=3):
    """Best e1RM and top weight across the lift's last `sessions` training days before `day`."""
    conn = gb._gym_db()
    rows = conn.execute(
        "SELECT {d} AS d, MAX(weight_kg * (1 + reps / 30.0)) AS e, MAX(weight_kg) AS w FROM gym_progression "
        "WHERE exercise_id = ? AND weight_kg > 0 AND reps BETWEEN 1 AND ? AND {d} < ? "
        "AND (phase IS NULL OR phase != 'warm') "
        "GROUP BY {d} ORDER BY d DESC LIMIT ?".format(d=gb._training_day('recorded_at')),
        (exercise_id, E1RM_MAX_REPS, day, sessions)).fetchall()
    conn.close()
    if not rows:
        return None
    return {'e1rm': max(r['e'] for r in rows), 'top_w': max(r['w'] for r in rows)}
