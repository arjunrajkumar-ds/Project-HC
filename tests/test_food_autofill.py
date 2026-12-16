"""
test_food_autofill.py — TODAY-page food autofill (static/js/food_match.js)
=========================================================================
Covers:
  * get_recent_foods() strips every quantity form seen in real logs
    ("1 Spoon", "1/2 Cup", "250 Gms", "2 Slices of", "1 Small", "3x", "140g").
  * get_food_suggestions() attributes usage to the library food by canonical key.
  * Plural-rule parity: the JS PLURAL_OVERRIDES / NO_SINGULAR tables match
    gymtracker/database.py exactly.
  * The JS matcher itself (prefix, word, strict typo, plurals, quantity
    handling) — run through `node` when it's installed, otherwise skipped.

Run:
    python -m tests.test_food_autofill
"""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

from gymtracker import database as db  # noqa: E402

JS_PATH = os.path.join(_REPO, 'static', 'js', 'food_match.js')

_FAILS = []


def check(cond, msg):
    print(('  ok   ' if cond else '  FAIL ') + msg)
    if not cond:
        _FAILS.append(msg)


def _temp_db():
    fd, path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    db.DB_PATH = path
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE food_items (id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE COLLATE NOCASE, name_key TEXT,
            calories REAL NOT NULL DEFAULT 0, protein_g REAL NOT NULL DEFAULT 0,
            carbs_g REAL NOT NULL DEFAULT 0, fat_g REAL NOT NULL DEFAULT 0,
            unit_type TEXT NOT NULL DEFAULT 'g');
        CREATE TABLE food_log (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL,
            name TEXT NOT NULL, calories REAL NOT NULL DEFAULT 0,
            protein_g REAL NOT NULL DEFAULT 0, carbs_g REAL NOT NULL DEFAULT 0,
            fat_g REAL NOT NULL DEFAULT 0, profile_id INTEGER NOT NULL DEFAULT 1,
            meal_type TEXT NOT NULL DEFAULT 'snack', logged_at TEXT);
    """)
    for name, kcal, unit in [('Chicken', 165, 'g'), ('Eggs', 70, 'unit'), ('Greek Yogurt', 133, 'g'),
                             ('Peanut Butter', 0, 'g'), ('Tofu', 76, 'g'), ('Skinny Latte', 71, 'unit')]:
        conn.execute('INSERT INTO food_items (name,name_key,calories,unit_type) VALUES (?,?,?,?)',
                     (name, db._food_key(name), kcal, unit))
    logs = ['140g Chicken', '3x Eggs', '1/2 Cup Greek Yogurt', '1 Spoon Peanut Butter',
            '250 Gms Tofu', '1 Small Skinny Latte', '2 Slices of Bread with Pesto',
            'Eggs x2', '80g Chicken']
    for i, n in enumerate(logs):
        conn.execute('INSERT INTO food_log (date,name,profile_id) VALUES (?,?,1)',
                     ('2026-10-%02d' % (i + 1), n))
    conn.commit()
    conn.close()
    return path


def test_recent_foods(path):
    print('get_recent_foods — quantities stripped')
    rec = db.get_recent_foods(1, limit=20)
    check(all(not re.match(r'^\d', r) for r in rec), 'no chip starts with a number: %r' % rec)
    for want in ['Chicken', 'Eggs', 'Greek Yogurt', 'Peanut Butter', 'Tofu', 'Skinny Latte',
                 'Bread with Pesto']:
        check(want in rec, 'chip present: %s' % want)
    check(rec.count('Chicken') == 1 and rec.count('Eggs') == 1, 'de-duplicated by key')
    check(rec[0] == 'Chicken', 'newest first (80g Chicken was last logged)')


def test_suggestions(path):
    print('get_food_suggestions — usage attribution')
    s = {x['name']: x for x in db.get_food_suggestions(1)}
    check(s['Chicken']['uses'] == 2, 'Chicken used twice (140g + 80g)')
    check(s['Eggs']['uses'] == 2, 'Eggs used twice (3x Eggs + Eggs x2)')
    check(s['Peanut Butter']['defined'] is False, 'Peanut Butter flagged undefined')
    check(s['Chicken']['last'] == '2026-10-09', 'Chicken last-used date')
    check(s['Eggs']['unit'] == 'unit', 'unit type passed through')


def _js_table(src, var):
    m = re.search(r'var %s = \{(.*?)\};' % var, src, re.S)
    return dict(re.findall(r"'([^']+)':\s*'?([^',\s]+)'?", m.group(1)))


def test_plural_parity():
    print('plural tables — JS matches database.py')
    src = open(JS_PATH, encoding='utf-8').read()
    js_over = _js_table(src, 'PLURAL_OVERRIDES')
    js_none = set(_js_table(src, 'NO_SINGULAR'))
    check(js_over == db._PLURAL_OVERRIDES, 'PLURAL_OVERRIDES identical')
    check(js_none == set(db._NO_SINGULAR), 'NO_SINGULAR identical')


_JS_CASES = r"""
const F = require(process.argv[2]);
const I = F.buildIndex([
  {name:'Chicken',kcal:165,uses:9},{name:'Chicken Breast',kcal:165,uses:3},
  {name:'Eggs',kcal:70},{name:'Greek Yogurt',kcal:133},{name:'Green Mung',kcal:69},
  {name:'Blueberry',kcal:57},{name:'Kichdi',kcal:0},{name:'Pork Dumpling',kcal:60},
  {name:'Tofu',kcal:76},{name:'Fried Tofu',kcal:127}]);
const top = q => (F.search(I,q)[0]||{item:{}}).item.name || null;
const names = q => F.search(I,q).map(r=>r.item.name);
const out = {
  under3: names('ch').length === 0,
  qtyIgnored: names('78g ch').length === 0,
  prefix: top('chi') === 'Chicken',
  qtyPrefix: top('78g chick') === 'Chicken',
  wordPrefix: names('bre').includes('Chicken Breast'),
  typo1: top('chiken') === 'Chicken',
  typoTwoWords: top('chicken brest') === 'Chicken Breast',
  strictShort: names('tfu').length === 0,          // 3-letter words never typo-match
  strictFirstLetter: names('xhicken').length === 0,   // 1 edit, but wrong first letter
  greekNotGreen: top('grek') === 'Greek Yogurt',
  pluralQ: top('eggs') === 'Eggs',
  singularQ: top('egg') === 'Eggs',
  pluralIes: top('blueberries') === 'Blueberry',
  undefinedShown: F.search(I,'kichdi')[0] && F.search(I,'kichdi')[0].defined === false,
  exact: !!F.findExact(I,'2x egg'),
  closest: (F.closest(I,'dumplng')||{}).name === 'Pork Dumpling',
  noClosestOnExact: F.closest(I,'tofu') === null,
  withName: F.withName('78g chiken','Chicken') === '78g Chicken' && F.withName('eggs x2','Eggs') === 'Eggs x2',
  split: F.splitQty('1/2 Cup Greek Yogurt').base === 'Greek Yogurt' && F.splitQty('1 Small Skinny Latte').base === 'Skinny Latte',
};
console.log(JSON.stringify(out));
"""


def test_js_matcher():
    print('food_match.js — matcher behaviour')
    node = shutil.which('node')
    if not node:
        print('  skip node not installed')
        return
    fd, tmp = tempfile.mkstemp(suffix='.js')
    with os.fdopen(fd, 'w') as fh:
        fh.write(_JS_CASES)
    try:
        res = subprocess.run([node, tmp, JS_PATH], capture_output=True, text=True, timeout=30)
        if res.returncode != 0:
            check(False, 'node run failed: ' + res.stderr[-400:])
            return
        out = json.loads(res.stdout.strip().splitlines()[-1])
        for k, v in out.items():
            check(v is True, k)
        # adjacent swap counts as one edit
        res2 = subprocess.run([node, '-e',
                               "const F=require(process.argv[1]);console.log(F.osa('cikcen','chicken')>1 && F.osa('chikcen','chicken')===1)",
                               JS_PATH], capture_output=True, text=True, timeout=30)
        check(res2.stdout.strip() == 'true', 'adjacent transposition = 1 edit')
    finally:
        os.remove(tmp)


def main():
    path = _temp_db()
    try:
        test_recent_foods(path)
        test_suggestions(path)
    finally:
        os.remove(path)
    test_plural_parity()
    test_js_matcher()
    print()
    if _FAILS:
        print('%d FAILED' % len(_FAILS))
        sys.exit(1)
    print('all passed')


if __name__ == '__main__':
    main()
