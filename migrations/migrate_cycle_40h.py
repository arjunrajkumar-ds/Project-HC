#!/usr/bin/env python3
"""Migration: 40-hour-cycle program storage (logic/shared/session-model.md).

Adds, idempotently:
  gym_sessions.program, .kind, .plan_json      (stamped at finish)
  gym_progression.phase, .phase_override       (stamped phase; receipt override)
  gym_day_plans                                (start-screen plan per training day)
then stamps every past session with program / kind / per-set phase.

The app also does this lazily on first use (gymtracker.programs.ensure_schema /
ensure_stamped), so running this is optional. It exists for the explicit,
backed-up path the other migrations follow. Run with the app stopped:

    python3 migrations/migrate_cycle_40h.py
"""
import os
import shutil
import sys
from datetime import datetime

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from gymtracker import gym_bank, programs   # noqa: E402


def main():
    db = gym_bank.DB_PATH
    os.makedirs(os.path.join(REPO, 'backups'), exist_ok=True)
    bak = os.path.join(REPO, 'backups', 'tracker.db.bak-cycle40h-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
    shutil.copy2(db, bak)
    print('✓ Backup:', bak)
    programs.ensure_schema()
    print('✓ Columns + gym_day_plans present')
    programs.ensure_stamped()
    conn = gym_bank._gym_db()
    rows = conn.execute("SELECT kind, COUNT(*) n FROM gym_sessions GROUP BY kind").fetchall()
    conn.close()
    print('✓ Sessions stamped:', ', '.join('%s=%d' % (r['kind'], r['n']) for r in rows))
    print('\n✅ Migration complete!')


if __name__ == '__main__':
    main()
