"""
migrate_cycle_48h.py — D55: the cycle is 48 h, and its key is `cycle`
=====================================================================
Two things changed in logic/ and the code; this brings the stored data with
them.

1. `CYCLE_HOURS` 40 -> 48. Nothing stored depends on it — the clock, the
   recommendation and the week board's coverage bands are all derived from raw
   sets at read time — so there is nothing to migrate for the threshold itself.
   It is named here only so the change has one obvious record.

2. The program key `cycle_40h` -> `cycle`. THIS is stored: every finished
   session carries it in `gym_sessions.program`, and `gym_day_plans.program`
   carries it per day. Re-stamp both.

`gymtracker/programs.LEGACY_KEYS` keeps `'cycle_40h'` resolving to the same
module regardless, so an un-migrated row, a cached page or a service-worker
copy never falls through to the default. This migration is therefore a tidy-up,
not a rescue: running it is safe, and not running it is survivable.

Idempotent — the UPDATEs are keyed on the old value, so a second run touches
nothing. Run with the app stopped:

    python3 migrations/migrate_cycle_48h.py
"""
import os
import shutil
import sqlite3
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tracker.db')
BACKUP_SUFFIX = f".bak-cycle48h-{datetime.now().strftime('%Y%m%d-%H%M%S')}"

OLD_KEY, NEW_KEY = 'cycle_40h', 'cycle'


def _tables(conn):
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _cols(conn, table):
    return {r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)}


def migrate():
    if not os.path.exists(DB_PATH):
        raise SystemExit(f"✗ Database not found at {DB_PATH}")

    backup = DB_PATH + BACKUP_SUFFIX
    shutil.copy2(DB_PATH, backup)
    print(f"✓ Backed up tracker.db → {os.path.basename(backup)}")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    tabs = _tables(conn)
    total = 0

    for table, col in (('gym_sessions', 'program'), ('gym_day_plans', 'program')):
        if table not in tabs or col not in _cols(conn, table):
            print(f"  · {table}.{col} absent — skipped")
            continue
        before = conn.execute(
            f"SELECT COUNT(*) AS n FROM {table} WHERE {col} = ?", (OLD_KEY,)).fetchone()['n']
        if not before:
            print(f"  · {table}.{col}: nothing on '{OLD_KEY}'")
            continue
        conn.execute(f"UPDATE {table} SET {col} = ? WHERE {col} = ?", (NEW_KEY, OLD_KEY))
        print(f"  → {table}.{col}: {before} row(s) '{OLD_KEY}' → '{NEW_KEY}'")
        total += before

    conn.commit()

    print(f"\nProgram values now stored:")
    for table in ('gym_sessions', 'gym_day_plans'):
        if table not in tabs or 'program' not in _cols(conn, table):
            continue
        for r in conn.execute(
                f"SELECT COALESCE(program,'(null)') AS p, COUNT(*) AS n FROM {table} GROUP BY p ORDER BY p"):
            print(f"  {table:<16} {r['p']:<12} {r['n']}")

    conn.close()
    print(f"\n✓ Migration complete ({total} row(s) re-stamped). "
          f"CYCLE_HOURS is now 48 in gymtracker/programs/cycle.py.")


if __name__ == '__main__':
    migrate()
