"""
import_history.py — Reusable exercise history importer
======================================================
Parses a multi-day text format and inserts into gym_progression (lifts)
or session_cardio (cardio entries).

Format:
    DD/M/YY
    Exercise Name - SetsxReps [@ Weight]
    Cardio Name - DURmin @ Speed
    
    DD/M/YY
    ...

Examples:
    14/7/26
    DB Skullcrusher - 3x9 @ 30
    DB Curl - 4x6 @ 15
    Stairmaster - 10min @ 7
    
    16/7/26
    BB Squat - 4x5 @ 100
    Running - 25min

Rules:
- Dates are DD/M/YY (2-digit year assumed 2000s)
- Gym lifts: SetsxReps @ WeightKg → matched to gym_exercises by name.
  `3x5`, `3 x 5` and `3×5` are all accepted, `@ weight` is optional (no weight
  = bodyweight), and a trailing `kg` is ignored. Timed work (`3x45s`) is NOT
  handled here — use the composer at /train/past, which writes one row per set
- Cardio: NUMmin @ Speed (or NUMmin alone) → matched to exercises table (tier 4)
- Blank lines separate days
- Exercise names are matched case-insensitively

Usage:
    python import_history.py < history.txt
    python import_history.py history.txt
    
Or call parse_history(text) / import_history(text) from code.

NOTE ON ROW SHAPE: this importer writes the LEGACY shape — session_id NULL, a
bare 'YYYY-MM-DD' recorded_at with no time, and `sets = 3` collapsed into ONE
row. gym_bank carries permanent special cases for it (COALESCE(sets, 1) in the
accumulation query, the length(recorded_at) <= 10 arm in _training_day(), the
session_id IS NULL arm in recency). The past-session composer (/train/past,
D57) writes the modern shape instead: one row per set, in a real session, with
a full timestamp. Prefer the composer; this stays for bulk backfill from a
notebook.
"""
import sqlite3
import re
import sys
import os
from datetime import date

# tracker.db lives at the repo root (one level above this package). Resolve
# relative to the package dir so it works regardless of the launch CWD.
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tracker.db')

# Patterns
DATE_RE = re.compile(r'^(\d{1,2})/(\d{1,2})/(\d{2})$')
# Widened to match the composer's grammar (static/js/train_past.js). The old
# pattern demanded `3x5` with no spaces and a mandatory `@ weight`, so both
# `3 x 5` — the way it is written down — and a bodyweight line like
# `Pull Up - 3x8` failed SILENTLY, landing in the unparseable bucket. An en
# dash is accepted because phone keyboards produce one, and a `kg` suffix
# because people write it.
LIFT_RE = re.compile(
    r'^(.+?)\s*[-\u2013\u2014]\s*(\d+)\s*[x\u00d7]\s*(\d+)'
    r'(?:\s*@\s*([\d.]+)\s*(?:kg)?)?$', re.IGNORECASE)
CARDIO_RE = re.compile(
    r'^(.+?)\s*[-\u2013\u2014]\s*(\d+)\s*min(?:\s*@\s*([\d.]+))?$', re.IGNORECASE)


def parse_date(s):
    """Parse DD/M/YY → date object."""
    m = DATE_RE.match(s.strip())
    if not m:
        return None
    day, month, year = int(m.group(1)), int(m.group(2)), 2000 + int(m.group(3))
    return date(year, month, day)


def parse_history(text):
    """Parse the text format into structured entries.
    
    Returns list of {'date': date, 'entries': [{'type': 'lift'|'cardio', ...}]}
    """
    days = []
    current_date = None
    current_entries = []

    for raw_line in text.split('\n'):
        line = raw_line.strip()
        if not line:
            continue

        # Try date
        d = parse_date(line)
        if d:
            if current_date and current_entries:
                days.append({'date': current_date, 'entries': current_entries})
            current_date = d
            current_entries = []
            continue

        if not current_date:
            continue  # skip lines before first date

        # Try lift: "Exercise - 3x9 @ 30"
        m = LIFT_RE.match(line)
        if m:
            current_entries.append({
                'type': 'lift',
                'name': m.group(1).strip(),
                'sets': int(m.group(2)),
                'reps': int(m.group(3)),
                # No `@ weight` means bodyweight, not a parse failure.
                'weight_kg': float(m.group(4)) if m.group(4) else 0.0,
            })
            continue

        # Try cardio: "Stairmaster - 10min @ 7"
        m = CARDIO_RE.match(line)
        if m:
            current_entries.append({
                'type': 'cardio',
                'name': m.group(1).strip(),
                'duration_min': int(m.group(2)),
                'speed': float(m.group(3)) if m.group(3) else None,
            })
            continue

        print(f"  ⚠ Unparseable line on {current_date}: '{line}'")

    # Final day
    if current_date and current_entries:
        days.append({'date': current_date, 'entries': current_entries})

    return days


def run_import(text, profile_id=1, dry_run=False):
    """Parse and import history into the database.
    
    Returns a summary dict with counts.
    """
    days = parse_history(text)
    if not days:
        print("No data parsed.")
        return {'days': 0, 'lifts': 0, 'cardio': 0, 'errors': []}

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    # Cache exercise lookups
    gym_ex_cache = {}  # name_lower → id
    for r in conn.execute("SELECT id, name FROM gym_exercises"):
        gym_ex_cache[r['name'].lower()] = r['id']

    cardio_ex_cache = {}  # name_lower → id
    for r in conn.execute("SELECT id, name FROM exercises WHERE tier = 4 AND muscle_group = 'Cardio'"):
        cardio_ex_cache[r['name'].lower()] = r['id']

    lifts_imported = 0
    cardio_imported = 0
    errors = []
    duplicates = 0

    for day in days:
        date_iso = day['date'].isoformat()
        print(f"\n📅 {date_iso} ({len(day['entries'])} entries)")

        for entry in day['entries']:
            if entry['type'] == 'lift':
                name_lower = entry['name'].lower()
                ex_id = gym_ex_cache.get(name_lower)
                if not ex_id:
                    # Auto-create as uncategorised so it appears on the TRAIN page for editing
                    if not dry_run:
                        ex_id = conn.execute(
                            "INSERT INTO gym_exercises (name, tier, muscle_group, function, is_enabled) "
                            "VALUES (?, 2, 'uncategorised', NULL, 1)",
                            (entry['name'],)
                        ).lastrowid
                        gym_ex_cache[name_lower] = ex_id
                    else:
                        errors.append(f"  ⚠ Will create: '{entry['name']}' (uncategorised)")
                        print(errors[-1])
                        continue
                    print(f"  + Created gym_exercise: '{entry['name']}' (uncategorised)")

                # Deduplication: check if this exact entry already exists
                existing = conn.execute(
                    "SELECT id FROM gym_progression WHERE exercise_id=? AND weight_kg=? AND sets=? AND reps=? AND DATE(recorded_at)=?",
                    (ex_id, entry['weight_kg'], entry['sets'], entry['reps'], date_iso)
                ).fetchone()
                if existing:
                    duplicates += 1
                    print(f"  ⊘ Duplicate skipped: {entry['name']} {entry['sets']}×{entry['reps']} @ {entry['weight_kg']}kg on {date_iso}")
                    continue

                if not dry_run:
                    conn.execute(
                        "INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, successful, recorded_at) "
                        "VALUES (?, ?, ?, ?, 1, ?)",
                        (ex_id, entry['weight_kg'], entry['sets'], entry['reps'], date_iso)
                    )
                print(f"  ✓ {entry['name']}: {entry['sets']}×{entry['reps']} @ {entry['weight_kg']}kg")
                lifts_imported += 1

            elif entry['type'] == 'cardio':
                name_lower = entry['name'].lower()
                ex_id = cardio_ex_cache.get(name_lower)

                # Deduplication: check if cardio with same exercise + date + duration exists
                if ex_id:
                    dup_cardio = conn.execute(
                        "SELECT sc.id FROM session_cardio sc JOIN sessions s ON s.id=sc.session_id WHERE sc.exercise_id=? AND s.date=? AND sc.duration_s=?",
                        (ex_id, date_iso, entry['duration_min'] * 60)
                    ).fetchone()
                    if dup_cardio:
                        duplicates += 1
                        print(f"  ⊘ Duplicate skipped: {entry['name']} {entry['duration_min']}min on {date_iso}")
                        continue

                if not ex_id:
                    # Auto-create the exercise
                    if not dry_run:
                        ex_id = conn.execute(
                            "INSERT INTO exercises (name, tier, muscle_group, day_type, cardio_metrics) "
                            "VALUES (?, 4, 'Cardio', 'any', ?)",
                            (entry['name'], '{"time":true}')
                        ).lastrowid
                        cardio_ex_cache[name_lower] = ex_id
                    print(f"  + Created cardio exercise: '{entry['name']}'")

                if not dry_run and ex_id:
                    # Create a cardio session
                    sess_id = conn.execute(
                        "INSERT INTO sessions (date, type, profile_id, started_at) "
                        "VALUES (?, 'cardio', ?, ?)",
                        (date_iso, profile_id, date_iso + 'T00:00:00Z')
                    ).lastrowid
                    conn.execute(
                        "INSERT INTO session_cardio (session_id, exercise_id, duration_s, speed, done, created_at) "
                        "VALUES (?, ?, ?, ?, 1, ?)",
                        (sess_id, ex_id, entry['duration_min'] * 60, entry['speed'], date_iso)
                    )
                print(f"  ✓ {entry['name']}: {entry['duration_min']}min"
                      + (f" @ speed {entry['speed']}" if entry['speed'] else ""))
                cardio_imported += 1

    if not dry_run:
        conn.commit()
    conn.close()

    summary = {'days': len(days), 'lifts': lifts_imported, 'cardio': cardio_imported, 'duplicates': duplicates, 'errors': errors}
    print(f"\n{'🧪 DRY RUN' if dry_run else '✅'} Done: {summary['days']} days, "
          f"{summary['lifts']} lifts, {summary['cardio']} cardio, "
          f"{duplicates} duplicates skipped, {len(errors)} errors")
    return summary


# ── CLI entry point ──────────────────────────────────────────────────────────

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--dry-run':
        dry = True
        src = sys.argv[2] if len(sys.argv) > 2 else None
    elif len(sys.argv) > 1 and sys.argv[1] != '-':
        dry = False
        src = sys.argv[1]
    else:
        dry = False
        src = None

    if src:
        with open(src) as f:
            text = f.read()
    else:
        text = sys.stdin.read()

    run_import(text, dry_run=dry)


# Alias for backward compat
import_history = run_import
