"""
migrate_mt_combos.py — combo bank for the Quick Dial bag workout
================================================================
Per docs/PLAN-muay-thai-combos.md (concept 05 "Quick Dial", served at /train/muay-thai).

  1. Back up tracker.db (.bak-mtcombos-<timestamp>).
  2. CREATE TABLE IF NOT EXISTS mt_combos (strikes, where learned, tags, timing, spaced repetition),
     a side table keyed by gym_exercises.id. Combos stay plain timed exercises in cardio/muay_thai_bag,
     so rounds keep logging through /api/gym/log-set unchanged.
  3. Give the existing combos their strikes ('1 2 3', '1 2 rear roundhouse').
  4. Top the bank up to 15 combos with standard beginner fundamentals (jab–rear kick,
     1-2-3-low kick, teep–1-2, check–kick …). Existing names are never touched or duplicated.

Idempotent: a second run changes nothing. Safe while the app is running (SQLite handles it),
but it's tidier with the app stopped:
    python3 migrations/migrate_mt_combos.py
"""
import json
import os
import shutil
import sqlite3
from datetime import datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tracker.db')
BACKUP_SUFFIX = f".bak-mtcombos-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
TARGET = 15

SCHEMA = """
CREATE TABLE IF NOT EXISTS mt_combos (
    exercise_id     INTEGER PRIMARY KEY REFERENCES gym_exercises(id) ON DELETE CASCADE,
    strikes         TEXT NOT NULL DEFAULT '[]',
    stance          TEXT NOT NULL DEFAULT 'orthodox',
    learned_at      TEXT,
    source          TEXT,
    note            TEXT,
    video_url       TEXT,
    tags            TEXT NOT NULL DEFAULT '[]',
    timing_ms       TEXT,
    timing_source   TEXT NOT NULL DEFAULT 'default',
    srs_level       INTEGER NOT NULL DEFAULT 0,
    srs_due         TEXT,
    srs_interval_d  REAL NOT NULL DEFAULT 0
)"""

EXISTING = {'1 2 3': ['1', '2', '3'], '1 2 rear roundhouse': ['1', '2', 'RK']}

# Standard beginner/fundamental Muay Thai combinations (orthodox; lead = left).
SEEDS = [
    ('Jab · rear kick',             ['1', 'RK'],              ['kicks'],             'The classic: jab to blind them, rear kick off the rotation.'),
    ('Jab · cross',                 ['1', '2'],               ['boxing'],            'The 1-2. Snap back to guard every time.'),
    ('Jab · cross · hook · low kick', ['1', '2', '3', 'RLK'], ['boxing', 'kicks'],   'The hook loads the rear hip for the low kick.'),
    ('Jab · cross · switch kick',   ['1', '2', 'LK'],         ['kicks'],             'Cross brings the rear foot through; switch and kick with the lead.'),
    ('Teep · jab · cross',          ['LT', '1', '2'],         ['kicks', 'boxing'],   'Teep to make space, follow them back in with the 1-2.'),
    ('Jab · cross · rear knee',     ['1', '2', 'RKN'],        ['knees', 'clinch'],   'Grab after the cross and pull down into the knee.'),
    ('Cross · hook · rear kick',    ['2', '3', 'RK'],         ['kicks'],             'Hook turns you over: kick straight off it.'),
    ('Jab · rear teep',             ['1', 'RT'],              ['kicks'],             'Jab, then push them off with the rear teep.'),
    ('Low kick · cross',            ['RLK', '2'],             ['kicks', 'boxing'],   'Land the low kick, step back down and fire the cross.'),
    ('Jab · cross · lead elbow',    ['1', '2', 'LE'],         ['elbows'],            'Close the distance with the 1-2, finish with the lead elbow.'),
    ('Check · rear kick',           ['CHK', 'RK'],            ['counter', 'kicks'],  'Check, land heavy, kick straight off the landing.'),
    ('Slip · cross · hook',         ['SLP', '2', '3'],        ['counter', 'boxing'], 'Slip outside the jab, come back with cross-hook.'),
    ('Jab · hook · cross',          ['1', '3', '2'],          ['boxing'],            'Change the rhythm: the hook comes before the cross.'),
    ('Double jab · cross · rear kick', ['1', '1', '2', 'RK'], ['kicks', 'boxing'],   'Two jabs to walk them back, then 2 and the kick.'),
    ('Lead hook · rear elbow',      ['3', 'RE'],              ['elbows', 'clinch'],  'Close range: the hook turns the head into the elbow.'),
]


def main():
    if not os.path.exists(DB_PATH):
        raise SystemExit(f'tracker.db not found at {DB_PATH}')
    shutil.copy2(DB_PATH, DB_PATH + BACKUP_SUFFIX)
    print('backup:', os.path.basename(DB_PATH + BACKUP_SUFFIX))
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(SCHEMA)
    today = datetime.now()
    if today.hour < 4:
        today -= timedelta(days=1)
    today = today.date().isoformat()

    bag = conn.execute("SELECT id, name FROM gym_exercises WHERE muscle_group = 'cardio' AND function = 'muay_thai_bag' "
                       "AND archived_at IS NULL").fetchall()
    combos = [r for r in bag if r['name'].strip().lower().replace(' ', '') != 'freeflow']
    for r in combos:
        if r['name'] in EXISTING:
            conn.execute("INSERT INTO mt_combos (exercise_id, strikes, source, srs_due) VALUES (?,?,?,?) "
                         "ON CONFLICT(exercise_id) DO UPDATE SET strikes = excluded.strikes",
                         (r['id'], json.dumps(EXISTING[r['name']]), 'Class', today))
            print('strikes  ', r['name'])

    have = len(combos)
    names = {r['name'].lower() for r in conn.execute("SELECT name FROM gym_exercises")}
    sort = 10
    for name, codes, tags, note in SEEDS:
        if have >= TARGET:
            break
        sort += 1
        if name.lower() in names:
            continue
        cur = conn.execute(
            "INSERT INTO gym_exercises (name, tier, muscle_group, function, is_enabled, engagement, tracking_type, "
            "sort_order, is_weighted, exercise_class) VALUES (?,3,'cardio','muay_thai_bag',1,?, 'time', ?, 0, 'strength')",
            (name, json.dumps({'target_s': 180}), sort))
        conn.execute("INSERT OR REPLACE INTO mt_combos (exercise_id, strikes, learned_at, source, note, tags, srs_level, srs_due, srs_interval_d) "
                     "VALUES (?,?,?,?,?,?,0,?,0)",
                     (cur.lastrowid, json.dumps(codes), today, 'Starter bank', note, json.dumps(tags), today))
        have += 1
        print('added    ', name)
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM gym_exercises WHERE function = 'muay_thai_bag' AND archived_at IS NULL "
                     "AND lower(replace(name,' ','')) != 'freeflow'").fetchone()[0]
    print(f'bank: {n} combos (+ Freeflow)')
    conn.close()


if __name__ == '__main__':
    main()
