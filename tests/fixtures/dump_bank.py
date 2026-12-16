"""Regenerate tests/fixtures/bank.json: the exercise catalogue the browser
tests seed (functions + enabled exercises; no notes, no logged history).

    python3 -m tests.fixtures.dump_bank [path/to/tracker.db]
"""
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
COLS = ('name, tier, muscle_group, function, is_enabled, engagement, reps_min, reps_max, sets, '
        'is_weighted, tracking_type, sort_order, exercise_class')


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', '..', 'tracker.db')
    c = sqlite3.connect('file:%s?mode=ro' % os.path.abspath(src), uri=True)
    c.row_factory = sqlite3.Row
    fns = [dict(r) for r in c.execute("SELECT muscle_group, key, label, sort_order FROM gym_functions ORDER BY id")]
    exs = [dict(r) for r in c.execute("SELECT %s FROM gym_exercises WHERE archived_at IS NULL ORDER BY id" % COLS)]
    c.close()
    with open(os.path.join(HERE, 'bank.json'), 'w') as f:
        json.dump({'_note': 'Exercise catalogue only (no notes, no history). Regenerate with tests/fixtures/dump_bank.py.',
                   'functions': fns, 'exercises': exs}, f, indent=1)
    print(len(fns), 'functions,', len(exs), 'exercises')


if __name__ == '__main__':
    main()
