"""
migrate_backdate_2pm.py — D56: back-dated sets move from noon to 2 PM + n s
============================================================================
Back-dated sessions and their sets were stamped `<day> 12:00:00`. D56 moves
them to `<day> 14:00:00 + n seconds`, n being the set's index within its
session, which:

  * keeps the property noon was chosen for — 14:00 - ROLLOVER_HOUR is still the
    same training day, so nothing can be misfiled;
  * reads from a plausible session time on the cycle clock;
  * makes chronological order hold by construction. D17 makes order part of the
    logic (classify() reads the ordered list); sharing one timestamp left it
    resting on the `id` tie-break. Closes open item O4 on D33.

ONLY rows stamped exactly `12:00:00` are touched, and only where the session
itself is back-dated. Live sets (real clock times) and legacy import_history
rows (bare `YYYY-MM-DD`, no time at all — those stay date-only on purpose) are
left alone.

Idempotent: a second run finds no `12:00:00` rows. Run with the app stopped:

    python3 migrations/migrate_backdate_2pm.py
"""
import os
import shutil
import sqlite3
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tracker.db')
BACKUP_SUFFIX = f".bak-backdate2pm-{datetime.now().strftime('%Y%m%d-%H%M%S')}"

OLD_TIME = '12:00:00'
NEW_HOUR = 14


def stamp(day, n):
    return '%s %02d:%02d:%02d' % (day, NEW_HOUR + n // 3600, (n // 60) % 60, n % 60)


def migrate():
    if not os.path.exists(DB_PATH):
        raise SystemExit(f"✗ Database not found at {DB_PATH}")

    backup = DB_PATH + BACKUP_SUFFIX
    shutil.copy2(DB_PATH, backup)
    print(f"✓ Backed up tracker.db → {os.path.basename(backup)}")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    sessions = conn.execute(
        "SELECT id, performed_at FROM gym_sessions WHERE performed_at LIKE ? ORDER BY id",
        ('% ' + OLD_TIME,)).fetchall()
    print(f"\nBack-dated sessions on {OLD_TIME}: {len(sessions)}")

    moved_sets = 0
    for srow in sessions:
        day = srow['performed_at'][:10]
        conn.execute("UPDATE gym_sessions SET performed_at = ? WHERE id = ?",
                     (stamp(day, 0), srow['id']))
        # Re-stamp this session's noon sets in their existing order, so the
        # chronology that previously rested on `id` becomes explicit.
        rows = conn.execute(
            "SELECT id FROM gym_progression WHERE session_id = ? AND recorded_at LIKE ? "
            "ORDER BY recorded_at, id", (srow['id'], '% ' + OLD_TIME)).fetchall()
        for n, r in enumerate(rows):
            conn.execute("UPDATE gym_progression SET recorded_at = ? WHERE id = ?",
                         (stamp(day, n), r['id']))
        moved_sets += len(rows)
        print(f"  → session {srow['id']} ({day}): {len(rows)} set(s)")

    # Any noon set whose session was NOT back-dated (or has none) — re-stamp on
    # its own training day so the invariant "no back-dated row sits at noon"
    # holds without having to reason about how it got there.
    orphans = conn.execute(
        "SELECT id, recorded_at FROM gym_progression WHERE recorded_at LIKE ? ORDER BY recorded_at, id",
        ('% ' + OLD_TIME,)).fetchall()
    if orphans:
        print(f"\nNoon sets outside a back-dated session: {len(orphans)}")
        by_day = {}
        for r in orphans:
            by_day.setdefault(r['recorded_at'][:10], []).append(r['id'])
        for day, idlist in sorted(by_day.items()):
            for n, sid in enumerate(idlist):
                conn.execute("UPDATE gym_progression SET recorded_at = ? WHERE id = ?",
                             (stamp(day, n), sid))
            print(f"  → {day}: {len(idlist)} set(s)")
            moved_sets += len(idlist)

    conn.commit()

    left_s = conn.execute("SELECT COUNT(*) AS n FROM gym_sessions WHERE performed_at LIKE ?",
                          ('% ' + OLD_TIME,)).fetchone()['n']
    left_p = conn.execute("SELECT COUNT(*) AS n FROM gym_progression WHERE recorded_at LIKE ?",
                          ('% ' + OLD_TIME,)).fetchone()['n']
    print(f"\nRemaining on {OLD_TIME}: {left_s} session(s), {left_p} set(s) (expected 0, 0)")
    print("Back-dated rows now:")
    for r in conn.execute("SELECT id, performed_at FROM gym_sessions "
                          "WHERE performed_at LIKE '% 14:%' ORDER BY id"):
        n = conn.execute("SELECT COUNT(*) AS n FROM gym_progression WHERE session_id = ?",
                         (r['id'],)).fetchone()['n']
        print(f"  session {r['id']:>3}  {r['performed_at']}  ({n} set(s))")

    conn.close()
    print(f"\n✓ Migration complete ({len(sessions)} session(s), {moved_sets} set(s)).")


if __name__ == '__main__':
    migrate()
