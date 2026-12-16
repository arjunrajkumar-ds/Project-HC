"""Training programs: how a scheme-engine session is run.

Spec: logic/programs/PROGRAM-INTERFACE.md. A program is a set of pure rules
over the day's ORDERED set list + the day plan + a history snapshot. This
package also owns the small amount of storage programs need:

  gym_sessions.program / kind / plan_json   stamped at finish
  gym_progression.phase / phase_override    phase stamped at finish; override set from the receipt
  gym_day_plans                             the plan picked on the start screen, per training day

Columns are added lazily and idempotently (ensure_schema) so the live DB, a
fresh DB and the test-suite's temp DBs all converge without a manual step.
migrations/migrate_cycle_40h.py does the same thing explicitly, with a backup.
"""
import json

from .. import gym_bank as gb
from . import cycle

# 'cycle_40h' is the key this program was stamped under before D55 renamed it.
# It stays registered as an alias so a gym_sessions row, a cached page or a
# service-worker copy written before the rename still resolves to the program
# it was trained under, instead of silently falling back to the default.
LEGACY_KEYS = {'cycle_40h': cycle}

PROGRAMS = dict(LEGACY_KEYS, **{cycle.KEY: cycle})
DEFAULT_PROGRAM = cycle.KEY



def get_program(key=None):
    return PROGRAMS.get(key or DEFAULT_PROGRAM, PROGRAMS[DEFAULT_PROGRAM])


def _cols(conn, table):
    return {r[1] for r in conn.execute("PRAGMA table_info(%s)" % table).fetchall()}


def ensure_schema():
    # Checked on every call (two PRAGMAs + one sqlite_master read, ~1 ms): a cache
    # would go stale if the DB file is restored from a backup while the app runs.
    conn = gb._gym_db()
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'gym_sessions' in tables:
            c = _cols(conn, 'gym_sessions')
            for col in ('program', 'kind', 'plan_json'):
                if col not in c:
                    conn.execute("ALTER TABLE gym_sessions ADD COLUMN %s TEXT" % col)
        if 'gym_progression' in tables:
            c = _cols(conn, 'gym_progression')
            for col in ('phase', 'phase_override', 'client_id'):
                if col not in c:
                    conn.execute("ALTER TABLE gym_progression ADD COLUMN %s TEXT" % col)
            # Idempotent logging: a set retried after a dropped response must not
            # be stored twice (static/js offline outbox sends the same client_id).
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_gym_prog_client "
                         "ON gym_progression(client_id) WHERE client_id IS NOT NULL")
        conn.execute("""CREATE TABLE IF NOT EXISTS gym_day_plans (
            day TEXT PRIMARY KEY, program TEXT NOT NULL, plan_json TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS gym_meta (
            key TEXT PRIMARY KEY, value TEXT, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        # D59, once: T1 ramp-up detection is retired. The T1 sets it had stamped
        # as warm-ups keep that as a manual override, so a later re-stamp (D58)
        # can't turn those days' warm-ups into T1 work.
        if 'gym_progression' in tables and not conn.execute(
                "SELECT 1 FROM gym_meta WHERE key = 'd59_t1_warm_frozen'").fetchone():
            conn.execute("""UPDATE gym_progression SET phase_override = 'warm'
                WHERE phase = 'warm' AND phase_override IS NULL
                  AND exercise_id IN (SELECT id FROM gym_exercises WHERE tier = 1)""")
            conn.execute("INSERT INTO gym_meta (key, value) VALUES ('d59_t1_warm_frozen', datetime('now'))")
        conn.commit()
    finally:
        conn.close()


# ── Day plans ────────────────────────────────────────────────────────────────
def get_plan(day=None):
    """The day's plan dict ({groups, lifts, skips}) or None."""
    ensure_schema()
    d = day or gb.training_today()
    conn = gb._gym_db()
    row = conn.execute("SELECT plan_json FROM gym_day_plans WHERE day = ?", (d,)).fetchone()
    conn.close()
    if not row:
        return None
    try:
        return json.loads(row['plan_json'])
    except (TypeError, ValueError):
        return None


def save_plan(plan, day=None, program=DEFAULT_PROGRAM):
    ensure_schema()
    d = day or gb.training_today()
    conn = gb._gym_db()
    conn.execute(
        "INSERT INTO gym_day_plans (day, program, plan_json, updated_at) VALUES (?, ?, ?, CURRENT_TIMESTAMP) "
        "ON CONFLICT(day) DO UPDATE SET program = excluded.program, plan_json = excluded.plan_json, "
        "updated_at = CURRENT_TIMESTAMP", (d, program, json.dumps(plan)))
    conn.commit()
    conn.close()
    return plan


# ── Live attach + stamping ───────────────────────────────────────────────────
def _session_day(conn, session_id):
    row = conn.execute("SELECT {d} AS d FROM gym_sessions WHERE id = ?".format(
        d=gb._training_day('performed_at')), (session_id,)).fetchone()
    return row['d'] if row else None


def attach(live, day=None):
    """Add program output to a get_live_session_state() payload, in place."""
    ensure_schema()
    prog = get_program()
    plan = get_plan(day)
    sets = live.get('sets') or []
    if sets:
        conn = gb._gym_db()
        ov = {r['id']: r['phase_override'] for r in conn.execute(
            "SELECT id, phase_override FROM gym_progression WHERE session_id = ?",
            (live['session_id'],)).fetchall()}
        conn.close()
        for s in sets:
            s['phase_override'] = ov.get(s['id'])
    live['program'] = prog.evaluate(sets, plan, day)
    for s, tag in zip(sets, live['program']['tags']):
        s['phase'] = tag
    return live


def stamp_session(session_id):
    """Write program/kind/plan and every set's phase onto a session (finish/rollover)."""
    ensure_schema()
    prog = get_program()
    conn = gb._gym_db()
    day = _session_day(conn, session_id)
    rows = conn.execute(
        "SELECT p.id, p.exercise_id, p.weight_kg, p.reps, p.duration_s, p.phase_override, p.recorded_at, "
        "       e.tier, e.muscle_group, e.tracking_type, e.name "
        "FROM gym_progression p JOIN gym_exercises e ON e.id = p.exercise_id "
        "WHERE p.session_id = ? ORDER BY p.recorded_at, p.id", (session_id,)).fetchall()
    conn.close()
    sets = [{'id': r['id'], 'exercise_id': r['exercise_id'], 'exercise_name': r['name'],
             'weight_kg': r['weight_kg'], 'reps': r['reps'], 'duration_s': r['duration_s'],
             'phase_override': r['phase_override'], 'tier': r['tier'], 'recorded_at': r['recorded_at'],
             'muscle_group': r['muscle_group'], 'tracking_type': r['tracking_type']} for r in rows]
    plan = get_plan(day) if day else None
    ramp = prog.ramps_for(sets, day)                 # D59: only hand-marked T1 warm-ups
    at = sets[0]['recorded_at'] if sets else None
    tags = prog.classify(sets, prog.slot_groups(sets, plan, None, ramp, at=at), ramp,
                         prog.primers_for(plan) if hasattr(prog, 'primers_for') else None)
    kind = prog.session_kind(sets, tags)
    tags = resolve_recovery(sets, tags, kind)
    conn = gb._gym_db()
    for s, t in zip(sets, tags):
        conn.execute("UPDATE gym_progression SET phase = ? WHERE id = ?", (t, s['id']))
    conn.execute("UPDATE gym_sessions SET program = ?, kind = ?, plan_json = ? WHERE id = ?",
                 (prog.KEY, kind, json.dumps(plan) if plan else None, session_id))
    conn.commit()
    conn.close()
    try:                                       # D47: recovery learns from how the T1s went
        from .. import fatigue
        fatigue.learn_from_session(session_id, sets, tags)
    except Exception:
        pass
    return kind


def resolve_recovery(sets, tags, kind):
    """D30: in an active-recovery session the PROVISIONAL warm-ups resolve to
    working ('rec'). A set marked warm by hand stays warm, and a T1 set is never
    resolved (a T1 ramp-up must not reset a clock or bank a pass)."""
    if kind != 'recovery':
        return list(tags)
    return ['rec' if t == 'warm' and s.get('phase_override') != 'warm' and s.get('tier') != 1 else t
            for s, t in zip(sets, tags)]


def restamp_if_stamped(session_id):
    """Re-stamp a session that already has a stamp, after its sets change (a set
    added to a reopened or back-dated day, a delete, an undo, a receipt flip).
    Unstamped sessions are left for finish / ensure_stamped. Never raises."""
    if not session_id:
        return
    try:
        ensure_schema()
        conn = gb._gym_db()
        row = conn.execute("SELECT program FROM gym_sessions WHERE id = ?", (session_id,)).fetchone()
        conn.close()
        if row and row['program']:
            stamp_session(session_id)
    except Exception:
        pass


def restamp_from(day):
    """D58: re-stamp every session on or after `day`, oldest first.

    `gym_recovery_events` is the one piece of PERSISTED derived state. D47
    compares a T1's e1RM against the fatigue model as it stood at that session,
    so inserting a session into the past leaves every later session's stored
    event computed from a model that did not know about it. Everything else —
    rung passes, the cycle clocks, load and freshness — is derived from raw
    sets at read time and needs nothing.

    learn_from_session() deletes and rewrites its own (session_id, group) row,
    so this replaces rather than stacks and is safe to run repeatedly. Oldest
    first matters: each session learns from the ones before it.

    Returns the session ids re-stamped.
    """
    ensure_schema()
    conn = gb._gym_db()
    ids = [r['id'] for r in conn.execute(
        "SELECT id FROM gym_sessions WHERE {d} >= ? ORDER BY performed_at, id".format(
            d=gb._training_day('performed_at')), (day,)).fetchall()]
    conn.close()
    for sid in ids:
        try:
            stamp_session(sid)
        except Exception:
            pass
    return ids


def ensure_stamped():
    """Backfill: stamp every session from a PAST training day that has none yet.
    One indexed SELECT when there is nothing to do, so it is safe on every read."""
    ensure_schema()
    conn = gb._gym_db()
    ids = [r['id'] for r in conn.execute(
        "SELECT id FROM gym_sessions WHERE program IS NULL AND {d} < {today}".format(
            d=gb._training_day('performed_at'), today=gb.TODAY_SQL)).fetchall()]
    conn.close()
    for sid in ids:
        stamp_session(sid)


def set_phase_override(set_id, value):
    """value: 'warm' | 'work' | None. Tiers 1-3 (a T1 marked warm by hand, D59)."""
    ensure_schema()
    if value not in ('warm', 'work', None):
        raise ValueError('override must be warm, work or null')
    conn = gb._gym_db()
    cur = conn.execute("UPDATE gym_progression SET phase_override = ? WHERE id = ?", (value, set_id))
    conn.commit()
    row = conn.execute("SELECT session_id FROM gym_progression WHERE id = ?", (set_id,)).fetchone()
    conn.close()
    if row:
        restamp_if_stamped(row['session_id'])
    return cur.rowcount > 0
