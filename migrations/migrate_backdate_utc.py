"""
migrate_backdate_utc.py — D68: back-dated stamps become the UTC instant of 2 PM local
=====================================================================================
D56 stamped back-dated sessions and sets with the literal `<day> 14:00:00 + n s`.
Every reader takes stored stamps as UTC (the cycle clock, fatigue, receipt
times, _training_day()), so those rows read as 1 AM the next local day: ~11 h
more recent than intended (B79). D68 stores the UTC instant of 2 PM local
instead; this re-stamps the rows written before it.

Touched: sessions whose performed_at is exactly `<day> 14:00:00` (the D56
back-date marker), and within them only sets stamped `<day> 14:MM:SS`. Each is
read as local wall time and rewritten as UTC, so order and the training day
are unchanged. Live sets (real UTC clock times) are never touched.

Dry run by default (opens the DB read-only and lists what would change):

    TZ=Australia/Melbourne python3 migrations/migrate_backdate_utc.py
    TZ=Australia/Melbourne python3 migrations/migrate_backdate_utc.py --apply   # backs up first; app stopped

Idempotent: once re-stamped, a session no longer sits at 14:00:00.
"""
import argparse
import calendar
import os
import shutil
import sqlite3
import time
from datetime import datetime

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(REPO, 'tracker.db')
FMT = '%Y-%m-%d %H:%M:%S'


def to_utc(local_stamp):
    """'YYYY-MM-DD HH:MM:SS' local wall time -> the same instant in UTC."""
    t = time.mktime(datetime.strptime(local_stamp[:19], FMT).timetuple())
    return datetime.utcfromtimestamp(t).strftime(FMT)


def plan(conn):
    """[(session id, old performed_at, new, [(set id, old, new)])]."""
    out = []
    for s in conn.execute("SELECT id, performed_at FROM gym_sessions "
                          "WHERE performed_at LIKE '____-__-__ 14:00:00' ORDER BY id").fetchall():
        day = s[1][:10]
        sets = [(r[0], r[1], to_utc(r[1])) for r in conn.execute(
            "SELECT id, recorded_at FROM gym_progression WHERE session_id = ? AND recorded_at LIKE ? "
            "ORDER BY recorded_at, id", (s[0], day + ' 14:%')).fetchall()]
        out.append((s[0], s[1], to_utc(s[1]), sets))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default=DEFAULT_DB)
    ap.add_argument('--apply', action='store_true', help='write the changes (after a backup)')
    a = ap.parse_args()
    if not os.path.exists(a.db):
        raise SystemExit('✗ Database not found at %s' % a.db)
    if a.apply:
        bak = os.path.join(REPO, 'backups', os.path.basename(a.db) + '.bak-backdateutc-'
                           + datetime.now().strftime('%Y%m%d-%H%M%S'))
        os.makedirs(os.path.dirname(bak), exist_ok=True)
        shutil.copy2(a.db, bak)
        print('✓ Backup:', bak)
        conn = sqlite3.connect(a.db)
    else:
        conn = sqlite3.connect('file:%s?mode=ro' % a.db, uri=True)
    rows = plan(conn)
    n_sets = sum(len(r[3]) for r in rows)
    print('%s %d back-dated session(s), %d set(s)%s' % ('Re-stamping' if a.apply else 'Would re-stamp',
                                                        len(rows), n_sets, '' if a.apply else ' (dry run)'))
    for sid, old, new, sets in rows:
        print('  session %-4d %s -> %s  (%d set(s)%s)' % (sid, old, new, len(sets),
                                                         ', e.g. %s -> %s' % sets[0][1:] if sets else ''))
    if a.apply:
        for sid, old, new, sets in rows:
            conn.execute("UPDATE gym_sessions SET performed_at = ? WHERE id = ?", (new, sid))
            conn.executemany("UPDATE gym_progression SET recorded_at = ? WHERE id = ?", [(n, i) for i, _, n in sets])
        conn.commit()
        left = conn.execute("SELECT COUNT(*) FROM gym_sessions WHERE performed_at LIKE '____-__-__ 14:00:00'").fetchone()[0]
        print('✓ Done. Sessions still on 14:00:00: %d (expected 0)' % left)
    conn.close()


if __name__ == '__main__':
    main()
