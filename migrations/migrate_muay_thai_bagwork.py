"""
migrate_muay_thai_bagwork.py — split Muay Thai into Conditioning + Bagwork
==========================================================================
Per docs/PLAN-muay-thai-logger.md. The Cardio button now opens a dedicated
Muay Thai screen with two areas, and the bank is two levels deep
(muscle -> function -> exercise), so the two areas are two cardio functions:

    cardio / muay_thai      'MT · Conditioning'  (existing key, drills unmoved)
    cardio / muay_thai_bag  'MT · Bagwork'       (new)

Bagwork holds Freeflow plus the combo list. Each combo is a plain timed
exercise (tracking_type 'time'), so a logged round is one gym_progression row
with duration_s — the same shape every timed set already uses. New combos are
added later from Manage databank, under Cardio -> MT · Bagwork, no code change.

Steps:
  1. Back up tracker.db (.bak-mtbagwork-<timestamp>).
  2. Relabel cardio/muay_thai -> 'MT · Conditioning'.
  3. INSERT OR IGNORE cardio/muay_thai_bag 'MT · Bagwork' (sort_order 2).
  4. Rename '3 Minute Bagwork' -> 'Freeflow' and move it to muay_thai_bag.
     Its logged sets are kept: a set points at the exercise id, and a set's
     group/function is derived from the exercise at read time.
  5. INSERT the starter combos ('1 2 3', '1 2 rear roundhouse') if missing.
  6. Print the cardio group, by function.

Idempotent — a second run changes nothing. Run with the Flask app stopped:
    python migrations/migrate_muay_thai_bagwork.py
"""
import os
import shutil
import sqlite3
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tracker.db')
BACKUP_SUFFIX = f".bak-mtbagwork-{datetime.now().strftime('%Y%m%d-%H%M%S')}"

COND_KEY, COND_LABEL = 'muay_thai', 'MT · Conditioning'
BAG_KEY, BAG_LABEL, BAG_SORT = 'muay_thai_bag', 'MT · Bagwork', 2

OLD_BAGWORK, FREEFLOW = '3 Minute Bagwork', 'Freeflow'
ROUND_ENGAGEMENT = '{"target_s": 300}'          # 5:00 rounds by default
COMBOS = [('1 2 3', 1), ('1 2 rear roundhouse', 2)]   # name, sort_order


def migrate():
    if not os.path.exists(DB_PATH):
        raise SystemExit(f"✗ Database not found at {DB_PATH}")
    backup_path = DB_PATH + BACKUP_SUFFIX
    n = 1
    while os.path.exists(backup_path):          # two runs in one second must not overwrite a backup
        backup_path = f"{DB_PATH}{BACKUP_SUFFIX}-{n}"; n += 1
    shutil.copy2(DB_PATH, backup_path)
    print(f"✓ Backed up tracker.db → {os.path.basename(backup_path)}")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    # 2. Relabel the conditioning function (key unchanged, so no drill moves).
    conn.execute("UPDATE gym_functions SET label = ?, sort_order = 1 "
                 "WHERE muscle_group = 'cardio' AND key = ?", (COND_LABEL, COND_KEY))
    print(f"✓ cardio / {COND_KEY} → '{COND_LABEL}'")

    # 3. The bagwork function.
    conn.execute("INSERT OR IGNORE INTO gym_functions (muscle_group, key, label, sort_order) "
                 "VALUES ('cardio', ?, ?, ?)", (BAG_KEY, BAG_LABEL, BAG_SORT))
    print(f"✓ cardio / {BAG_KEY} ('{BAG_LABEL}') ready")

    # 4. 3 Minute Bagwork -> Freeflow, keeping its history.
    old = conn.execute("SELECT id FROM gym_exercises WHERE name = ?", (OLD_BAGWORK,)).fetchone()
    ff = conn.execute("SELECT id FROM gym_exercises WHERE name = ?", (FREEFLOW,)).fetchone()
    if old and ff:
        print(f"  ! Both '{OLD_BAGWORK}' and '{FREEFLOW}' exist — leaving '{OLD_BAGWORK}' alone.")
    elif old:
        conn.execute("UPDATE gym_exercises SET name = ? WHERE id = ?", (FREEFLOW, old['id']))
        ff = old
        print(f"✓ Renamed '{OLD_BAGWORK}' → '{FREEFLOW}' (id {old['id']})")
    if ff:
        conn.execute(
            "UPDATE gym_exercises SET muscle_group = 'cardio', function = ?, tier = 3, "
            "tracking_type = 'time', is_weighted = 0, engagement = ?, sort_order = 0, "
            "is_enabled = 1 WHERE id = ?", (BAG_KEY, ROUND_ENGAGEMENT, ff['id']))
    else:
        conn.execute(
            "INSERT INTO gym_exercises (name, tier, muscle_group, function, tracking_type, "
            "is_weighted, engagement, sort_order) VALUES (?, 3, 'cardio', ?, 'time', 0, ?, 0)",
            (FREEFLOW, BAG_KEY, ROUND_ENGAGEMENT))
        print(f"✓ Created '{FREEFLOW}'")

    # 5. Starter combos.
    for name, sort_order in COMBOS:
        if conn.execute("SELECT 1 FROM gym_exercises WHERE name = ?", (name,)).fetchone():
            continue
        conn.execute(
            "INSERT INTO gym_exercises (name, tier, muscle_group, function, tracking_type, "
            "is_weighted, engagement, sort_order) VALUES (?, 3, 'cardio', ?, 'time', 0, ?, ?)",
            (name, BAG_KEY, ROUND_ENGAGEMENT, sort_order))
        print(f"✓ Added combo '{name}'")

    conn.commit()

    # 6. Verify.
    print("\nCardio group:")
    for f in conn.execute("SELECT key, label FROM gym_functions WHERE muscle_group = 'cardio' "
                          "ORDER BY sort_order"):
        print(f"  {f['label']}  ({f['key']})")
        for e in conn.execute(
                "SELECT e.id, e.name, e.tracking_type, "
                "(SELECT COUNT(*) FROM gym_progression p WHERE p.exercise_id = e.id) AS n "
                "FROM gym_exercises e WHERE e.muscle_group = 'cardio' AND e.function = ? "
                "AND e.archived_at IS NULL ORDER BY e.sort_order, e.name", (f['key'],)):
            print(f"     #{e['id']:<4} {e['name']:<32} {e['tracking_type']:<12} {e['n']} set(s)")
    conn.close()


if __name__ == '__main__':
    migrate()
