"""
migrate_stretch_module.py — stretch module + settings registry (docs/PLAN-stretch-module.md, Stage A)
=====================================================================================================
  1. Back up tracker.db (.bak-stretch-<timestamp>).
  2. Create the stretch_*, app_settings*, ml_* tables (IF NOT EXISTS).
  3. Upsert the 3 Muay Thai presets (35 moves, 12 areas) from gymtracker/seed/stretch_presets.json.
  4. Grant 'stretch' and 'admin' to profile 1.

Idempotent. Run with the app stopped:
    python3 migrations/migrate_stretch_module.py
"""
import os
import shutil
import sqlite3
import sys
from datetime import datetime

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
DB_PATH = os.environ.get('GYMTRACKER_DB') or os.path.join(REPO, 'tracker.db')


def main():
    if os.path.exists(DB_PATH):
        bak = DB_PATH + '.bak-stretch-' + datetime.now().strftime('%Y%m%d-%H%M%S')
        shutil.copy2(DB_PATH, bak)
        print('backup →', bak)
    from gymtracker import stretch_db, settings
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    conn.execute("""CREATE TABLE IF NOT EXISTS profile_capabilities (
        profile_id INTEGER NOT NULL, capability_key TEXT NOT NULL, granted_at TEXT,
        PRIMARY KEY (profile_id, capability_key))""")
    settings.ensure_schema(conn)
    stretch_db.init_stretch(conn)
    for t in ('stretch_moves', 'stretch_routines', 'stretch_routine_steps', 'stretch_areas'):
        print('%-24s %d' % (t, conn.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0]))
    conn.close()
    print('done')


if __name__ == '__main__':
    main()
