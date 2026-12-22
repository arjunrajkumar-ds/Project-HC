"""
test_mt_regressions.py — Muay Thai combo practice (/train/muay-thai), server side
================================================================================
Bugs from the first live bag session (20 Dec 2026) and the review that
followed, each pinned as a test. Same rules as test_regressions_server.py:
the Flask test client against a throwaway database built from tests/fixtures
(tracker.db is never opened), so the profile gate and CSRF check both run.

  B86  the standalone Muay Thai pages sent no CSRF token, so every logged
       round would 403
  B95  /api/mt/rate re-applied a retried Seal; non-dict bodies and non-string
       combo fields were 500s; any exercise id was accepted
  B97  the combo-bank migration must be idempotent, never duplicate names, and
       backfill strikes for '1 2 3' / '1 2 rear roundhouse'
  plus the spaced-repetition maths (crisp / ok / sloppy, the new-combo floor,
  due dates from the training day) and log-set taking a bagwork round
  (duration_s) so halves can land at all.

Engine-side bugs (B84 B85 B87-B90 B93) live in tests/js/mt_engine.test.js
(run by tests/test_mt_engine.py).

Run:
    TZ=Australia/Melbourne python -m tests.test_mt_regressions
"""
import importlib.util
import json
import os
import re
import shutil
import sqlite3
import tempfile
from datetime import date, timedelta

from tests.browser.harness import build_db, check, db, done, REPO  # noqa: F401

from gymtracker.app import app
from gymtracker.gym_bank import training_today

CSRF = 'test-csrf-token'


def client(csrf=True):
    c = app.test_client()
    with c.session_transaction() as s:
        s['profile_id'] = 1
        if csrf:
            s['csrf_token'] = CSRF
    return c


def post(c, url, body, token=CSRF):
    h = {'X-CSRF-Token': token} if token else {}
    return c.post(url, json=body, headers=h)


def bag_id(name):
    c = db()
    r = c.execute("SELECT id FROM gym_exercises WHERE name = ? AND function = 'muay_thai_bag'", (name,)).fetchone()
    c.close()
    return r and r['id']


def srs(eid):
    c = db()
    r = c.execute("SELECT srs_level, srs_due, srs_interval_d FROM mt_combos WHERE exercise_id = ?", (eid,)).fetchone()
    c.close()
    return r and dict(r)


def day(n):
    return (date.fromisoformat(training_today()) + timedelta(days=n)).isoformat()


_KEY = [0]


def rate(c, ratings, key=None):
    _KEY[0] += 1
    return post(c, '/api/mt/rate', {'ratings': ratings, 'key': key or 'rk%08d' % _KEY[0]})


def new_combo(c, name, codes):
    r = post(c, '/api/mt/combo', {'name': name, 'codes': codes, 'source': 'Class'})
    j = r.get_json() or {}
    return r.status_code, j, j.get('id') or bag_id(name)


# ── B86 ─────────────────────────────────────────────────────────────────────
def b86_csrf_pages():
    print("\n[B86] the Muay Thai pages carry the CSRF token and send it")
    c = client()
    for path in ('/train/muay-thai', '/train/muay-thai/quick'):
        r = c.get(path)
        html = r.get_data(as_text=True)
        check("B86 %s renders" % path, r.status_code == 200, r.status_code)
        m = re.search(r'<meta name="csrf-token" content="([^"]*)"', html)
        check("B86 %s has the csrf-token meta with the session's token" % path, bool(m) and m.group(1) == CSRF, m and m.group(1))
        check("B86 %s's script sends X-CSRF-Token" % path, 'X-CSRF-Token' in html)
    r = post(c, '/api/mt/rate', {'ratings': {}}, token=None)
    check("B86 an /api/mt POST without the token is refused (403)", r.status_code == 403, r.status_code)
    r = post(c, '/api/mt/combo', {'name': 'No token combo', 'codes': ['1']}, token=None)
    check("B86 …combo add too", r.status_code == 403, r.status_code)
    r = post(c, '/api/mt/rate', {'ratings': {}})
    check("B86 …and the same call with the token goes through", r.status_code == 200, (r.status_code, r.get_data(as_text=True)[:120]))


def log_set_takes_a_half():
    print("\n[log-set] a 90 s bagwork half lands in today's session")
    c = client()
    eid = bag_id('1 2 3')
    r = post(c, '/api/gym/log-set', {'exercise_id': eid, 'duration_s': 90, 'setting': '90 s half', 'client_id': 'mtregress0001', 'client_ts': 0})
    check("log-set accepts a bag combo with duration_s", r.status_code == 200 and (r.get_json() or {}).get('ok'), (r.status_code, r.get_data(as_text=True)[:200]))
    cn = db()
    row = cn.execute("SELECT duration_s, setting FROM gym_progression WHERE exercise_id = ? ORDER BY id DESC LIMIT 1", (eid,)).fetchone()
    cn.close()
    check("…as one 90 s row", row is not None and row['duration_s'] == 90, row and dict(row))
    r = post(c, '/api/gym/log-set', {'exercise_id': eid, 'duration_s': 90, 'client_id': 'mtregress0001', 'client_ts': 0})
    check("…and a retried half (same client_id) is not logged twice", (r.get_json() or {}).get('duplicate') is True, r.get_json())


def combos_api():
    print("\n[api] /api/mt/combos lists the bag (Freeflow apart) and backfills strikes")
    c = client()
    r = c.get('/api/mt/combos')
    j = r.get_json() or {}
    names = [x['name'] for x in j.get('combos', [])]
    check("combos lists '1 2 3' and '1 2 rear roundhouse'", '1 2 3' in names and '1 2 rear roundhouse' in names, names)
    check("…keeps Freeflow out of the list, as freeflow_id", 'Freeflow' not in names and j.get('freeflow_id') == bag_id('Freeflow'), (names, j.get('freeflow_id')))
    check("…and reports the training day", j.get('today') == training_today(), j.get('today'))
    eid = bag_id('1 2 rear roundhouse')
    r = post(c, '/api/mt/combo/%d/strikes' % eid, {'codes': ['1', '2', 'RK']})
    check("strikes backfill works for a bag combo", r.status_code == 200, r.status_code)
    cx = db()
    lift = cx.execute("SELECT id FROM gym_exercises WHERE muscle_group != 'cardio' ORDER BY id LIMIT 1").fetchone()['id']
    cx.close()
    r = post(c, '/api/mt/combo/%d/strikes' % lift, {'codes': ['1']})
    check("strikes backfill 404s for an exercise outside the bag", r.status_code == 404, r.status_code)
    r = post(c, '/api/mt/combo/%d/strikes' % eid, {'codes': ['1', 'NOPE']})
    check("strikes backfill refuses codes outside the vocabulary", r.status_code == 400, r.status_code)


# ── B95 ─────────────────────────────────────────────────────────────────────
def b95_validation():
    print("\n[B95] /api/mt validation: no 500s, idempotent seal, bag ids only")
    c = client()
    for label, body in (("a JSON list", ['x']), ("a string", 'oops'), ("ratings as a list", {'ratings': ['crisp']}),
                        ("ratings as a string", {'ratings': 'crisp'})):
        r = c.post('/api/mt/rate', data=json.dumps(body), content_type='application/json', headers={'X-CSRF-Token': CSRF})
        check("B95 rate with %s → 400, not 500" % label, r.status_code == 400, r.status_code)
    for label, body in (("a numeric name", {'name': 123, 'codes': ['1']}), ("a list source", {'name': 'B95 src', 'codes': ['1'], 'source': ['x']}),
                        ("a dict note", {'name': 'B95 note', 'codes': ['1'], 'note': {'a': 1}}), ("a numeric video", {'name': 'B95 vid', 'codes': ['1'], 'video': 7}),
                        ("a JSON list body", ['x'])):
        r = c.post('/api/mt/combo', data=json.dumps(body), content_type='application/json', headers={'X-CSRF-Token': CSRF})
        check("B95 combo add with %s → 400, not 500" % label, r.status_code == 400, r.status_code)
    st, j, _ = new_combo(c, 'B95 too long', ['1'] * 13)
    check("B95 combo add with 13 strikes → 400", st == 400, (st, j))
    st, j, _ = new_combo(c, 'B95 bad code', ['1', 'ZZ'])
    check("B95 combo add with an unknown strike → 400", st == 400, (st, j))
    st, j, _ = new_combo(c, 'B95 empty', [])
    check("B95 combo add with no strikes → 400", st == 400, (st, j))
    st, j, eid = new_combo(c, 'B95 combo', ['1', '2', 'RK'])
    check("combo add with 12-or-fewer known strikes → 200 with an id", st == 200 and eid, (st, j))
    check("…stored as a time-tracked cardio/muay_thai_bag exercise with its strikes",
          bag_id('B95 combo') == eid and srs(eid) is not None, srs(eid))
    st, j, _ = new_combo(c, 'B95 combo', ['1'])
    check("B95 a duplicate name → 400 with 'already exists'", st == 400 and 'already exists' in (j.get('error') or ''), (st, j))

    # idempotent seal
    r = rate(c, {str(eid): 'crisp'}, key='sealkey-b95-01')
    first = srs(eid)
    r2 = rate(c, {str(eid): 'crisp'}, key='sealkey-b95-01')
    j2 = r2.get_json() or {}
    check("B95 a retried Seal (same key) → ok, duplicate", r2.status_code == 200 and j2.get('duplicate') is True, j2)
    check("B95 …and the rating is not applied twice", srs(eid) == first, (first, srs(eid)))

    # bag ids only
    cx = db()
    lift = cx.execute("SELECT id FROM gym_exercises WHERE muscle_group != 'cardio' ORDER BY id LIMIT 1").fetchone()['id']
    cx.close()
    r = rate(c, {str(lift): 'crisp', 'abc': 'crisp', str(eid): 'bogus'})
    check("B95 rating a non-bag id / junk id / junk rating → 200", r.status_code == 200, r.status_code)
    check("B95 …and no mt_combos row is created for the non-bag exercise", srs(lift) is None, srs(lift))


# ── spaced repetition ───────────────────────────────────────────────────────
def srs_maths():
    print("\n[SRS] crisp / ok / sloppy, the new-combo floor, due dates from the training day")
    c = client()
    _, _, a = new_combo(c, 'SRS crisp path', ['1', '2'])
    check("a new combo starts at level 0, due today", srs(a) == {'srs_level': 0, 'srs_due': training_today(), 'srs_interval_d': 0}, srs(a))
    rate(c, {str(a): 'crisp'})
    check("crisp on a new combo → level 1, 3 days", srs(a) == {'srs_level': 1, 'srs_due': day(3), 'srs_interval_d': 3}, srs(a))
    rate(c, {str(a): 'crisp'})
    s = srs(a)
    check("crisp again → level 2, interval ×2.2 (6.6 d, due in 7)", s['srs_level'] == 2 and abs(s['srs_interval_d'] - 6.6) < 1e-6 and s['srs_due'] == day(7), s)
    rate(c, {str(a): 'ok'})
    s = srs(a)
    check("ok → level holds, interval ×1.3 (8.58 d, due in 9)", s['srs_level'] == 2 and abs(s['srs_interval_d'] - 8.58) < 1e-6 and s['srs_due'] == day(9), s)
    rate(c, {str(a): 'sloppy'})
    check("sloppy → level −1, back tomorrow", srs(a) == {'srs_level': 1, 'srs_due': day(1), 'srs_interval_d': 1}, srs(a))
    rate(c, {str(a): 'sloppy'})
    check("sloppy at level 1 → floor stays 1", srs(a)['srs_level'] == 1, srs(a))
    for _ in range(8):
        rate(c, {str(a): 'crisp'})
    check("crisp caps at level 5 (Owned)", srs(a)['srs_level'] == 5, srs(a))

    _, _, b = new_combo(c, 'SRS ok path', ['1', 'RK'])
    rate(c, {str(b): 'ok'})
    check("ok on a new combo → level 1 floor, 2-day minimum interval", srs(b) == {'srs_level': 1, 'srs_due': day(2), 'srs_interval_d': 2}, srs(b))
    _, _, d = new_combo(c, 'SRS sloppy path', ['2', '3'])
    rate(c, {str(d): 'sloppy'})
    check("sloppy on a new combo → level 1, tomorrow", srs(d) == {'srs_level': 1, 'srs_due': day(1), 'srs_interval_d': 1}, srs(d))
    j = (c.get('/api/mt/combos').get_json() or {})
    row = next((x for x in j.get('combos', []) if x['id'] == b), None)
    check("/api/mt/combos reports the new level and due date", row and row['level'] == 1 and row['due'] == day(2), row)


# ── B97 ─────────────────────────────────────────────────────────────────────
def _load_migration(path):
    spec = importlib.util.spec_from_file_location('migrate_mt_combos_under_test', os.path.join(REPO, 'migrations', 'migrate_mt_combos.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.DB_PATH = path
    return mod


def b97_migration():
    print("\n[B97] the combo-bank migration is idempotent and backfills strikes")
    tmp = tempfile.mkdtemp(prefix='gt-mtmig-')
    path = os.path.join(tmp, 'tracker.db')
    try:
        build_db(path)
        cn = sqlite3.connect(path)
        cn.row_factory = sqlite3.Row
        cn.execute("INSERT OR IGNORE INTO gym_functions (muscle_group, key, label, sort_order) VALUES ('cardio','muay_thai_bag','MT · Bagwork',2)")
        for nm in ('Freeflow', '1 2 3', '1 2 rear roundhouse'):
            if not cn.execute("SELECT 1 FROM gym_exercises WHERE name = ?", (nm,)).fetchone():
                cn.execute("INSERT INTO gym_exercises (name, tier, muscle_group, function, is_enabled, tracking_type) VALUES (?,3,'cardio','muay_thai_bag',1,'time')", (nm,))
        cn.commit()
        cn.close()
        mig = _load_migration(path)
        for run in (1, 2):
            mig.main()
            cn = sqlite3.connect(path)
            cn.row_factory = sqlite3.Row
            rows = cn.execute("SELECT e.name, m.strikes FROM gym_exercises e LEFT JOIN mt_combos m ON m.exercise_id = e.id "
                              "WHERE e.function = 'muay_thai_bag' AND e.archived_at IS NULL").fetchall()
            cn.close()
            names = [r['name'] for r in rows if r['name'].strip().lower().replace(' ', '') != 'freeflow']
            check("B97 run %d: exactly 15 bag combos (+ Freeflow)" % run, len(names) == 15 and len(rows) == 16, (len(names), len(rows)))
            check("B97 run %d: no duplicate names" % run, len({n.lower() for n in names}) == len(names), names)
            st = {r['name']: r['strikes'] and json.loads(r['strikes']) for r in rows}
            check("B97 run %d: '1 2 3' has strikes [1,2,3]" % run, st.get('1 2 3') == ['1', '2', '3'], st.get('1 2 3'))
            check("B97 run %d: '1 2 rear roundhouse' has strikes [1,2,RK]" % run, st.get('1 2 rear roundhouse') == ['1', '2', 'RK'], st.get('1 2 rear roundhouse'))
            check("B97 run %d: every combo has strikes" % run, all(st.get(n) for n in names), [n for n in names if not st.get(n)])
        check("B97 the migration backs up the database first", any(f.startswith('tracker.db.bak-mtcombos-') for f in os.listdir(tmp)), os.listdir(tmp))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    build_db()
    b86_csrf_pages()
    log_set_takes_a_half()
    combos_api()
    b95_validation()
    srs_maths()
    b97_migration()
    done()


if __name__ == '__main__':
    main()
