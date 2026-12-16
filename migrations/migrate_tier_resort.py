#!/usr/bin/env python3
"""Migration: T1 = compound or primary lift, barbell or dumbbell (D43).

  T2 -> T1   DB Bench Press, DB Incline Bench, DB Shoulder Press, DB Row
  T1 -> T2   DB Lateral Raise (heavy)                (isolation)
  -> arms    Cable Bicep Curl (biceps), Cable Tricep Pushdown (triceps), T2

Then re-stamps every past session, because phases, kinds and the 40-hour clock
all depend on tier. Idempotent: rows already at their target are left alone.
Backs up tracker.db to backups/ first. Run with:

    python3 migrations/migrate_tier_resort.py
"""
import os
import shutil
import sys
from datetime import datetime

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from gymtracker import gym_bank, programs   # noqa: E402

# name -> (tier, muscle_group or None to keep, function or None to keep)
CHANGES = {
    'DB Bench Press':           (1, None, None),
    'DB Incline Bench':         (1, None, None),
    'DB Shoulder Press':        (1, None, None),
    'DB Row':                   (1, None, None),
    'DB Lateral Raise (heavy)': (2, None, None),
    'Cable Bicep Curl':         (2, 'arms', 'biceps'),
    'Cable Tricep Pushdown':    (2, 'arms', 'triceps'),
}


def main():
    db = gym_bank.DB_PATH
    os.makedirs(os.path.join(REPO, 'backups'), exist_ok=True)
    bak = os.path.join(REPO, 'backups', 'tracker.db.bak-tier-resort-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
    shutil.copy2(db, bak)
    print('✓ Backup:', bak)
    programs.ensure_schema()

    conn = gym_bank._gym_db()
    changed = 0
    for name, (tier, mg, fn) in CHANGES.items():
        row = conn.execute("SELECT id, tier, muscle_group, function FROM gym_exercises WHERE name = ?", (name,)).fetchone()
        if not row:
            print('  · not in bank, skipped:', name)
            continue
        new = (tier, mg or row['muscle_group'], fn or row['function'])
        if (row['tier'], row['muscle_group'], row['function']) == new:
            print('  · already done:', name)
            continue
        conn.execute("UPDATE gym_exercises SET tier = ?, muscle_group = ?, function = ? WHERE id = ?", new + (row['id'],))
        print('  ✓ %s: T%s %s → T%s %s' % (name, row['tier'], row['muscle_group'], new[0], new[1]))
        changed += 1
    conn.commit()
    sids = [r['id'] for r in conn.execute(
        "SELECT id FROM gym_sessions WHERE {d} < {t} ORDER BY id".format(
            d=gym_bank._training_day('performed_at'), t=gym_bank.TODAY_SQL)).fetchall()]
    conn.close()
    for sid in sids:
        programs.stamp_session(sid)
    conn = gym_bank._gym_db()
    kinds = conn.execute("SELECT kind, COUNT(*) n FROM gym_sessions GROUP BY kind").fetchall()
    conn.close()
    print('✓ %d exercise(s) changed; %d past session(s) re-stamped: %s'
          % (changed, len(sids), ', '.join('%s=%d' % (r['kind'], r['n']) for r in kinds)))
    print('\n✅ Migration complete!')


if __name__ == '__main__':
    main()
