"""
features.py — pure, deterministic feature builders (§ 16.3).

stretch_session_v1: one row per finished stretch session. Same DB state → same JSON
(keys sorted, floats rounded), so snapshots are diff-able and backfill is idempotent.

    python -m gymtracker.ml.features --backfill            # recompute all
    python -m gymtracker.ml.features --export csv          # write exports/stretch_session_v1.csv
"""
import csv
import json
import os
import sys
from datetime import date as _date, datetime

from .. import database as _database
from .. import stretch_db as _sdb

FEATURE_SET = 'stretch_session_v1'
FEATURE_VERSION = 1


def _r(x, n=3):
    return None if x is None else round(float(x), n)


def build_session_features(conn, session_id):
    s = _sdb.get_session(session_id)
    if s is None or s['status'] != 'finished':
        return None
    snap = s['snapshot']
    areas = [r[0] for r in conn.execute('SELECT slug FROM stretch_areas ORDER BY sort_order')]
    by_ord = {x['ord']: x for x in s['steps']}
    hold = {a: 0.0 for a in areas}
    pain = {a: 0 for a in areas}
    skips = extends = 0
    for st in snap['steps']:
        got = by_ord.get(st['ord'])
        actual = got['actual_s'] if got else 0
        if got and got['outcome'] == 'skipped':
            skips += 1
        if got and got['outcome'] == 'extended':
            extends += 1
        for a in st['areas']:
            if a['area'] in hold:
                hold[a['area']] += actual * a['weight']
                if got and got['flag'] == 'pain':
                    pain[a['area']] += 1
    pre = {r['area_slug']: r['score'] for r in s['ratings'] if r['phase'] == 'pre'}
    post = {r['area_slug']: r['score'] for r in s['ratings'] if r['phase'] == 'post'}
    d = _date.fromisoformat(s['date'])

    def rolling(days):
        lo = _date.fromordinal(d.toordinal() - days + 1).isoformat()
        rows = conn.execute("""SELECT COALESCE(SUM(actual_s),0) FROM stretch_sessions
                               WHERE profile_id=? AND status='finished' AND date BETWEEN ? AND ?""",
                            (s['profile_id'], lo, s['date'])).fetchone()
        return _r(rows[0] / 60.0, 1)

    n = len(snap['steps']) or 1
    ctx = s['context'] or {}
    f = {
        'profile_id': s['profile_id'],
        'session_id': s['id'],
        'date': s['date'],
        'dow': d.weekday(),
        'routine_id': snap['id'],
        'routine_type': snap['type'],
        'hold_multiplier': _r(s['hold_multiplier']),
        'planned_s': s['planned_s'],
        'actual_s': s['actual_s'],
        'completion': _r((s['actual_s'] or 0) / float(s['planned_s'] or 1)),
        'skip_rate': _r(skips / float(n)),
        'extend_rate': _r(extends / float(n)),
        'context': ctx.get('context'),
        'feel': ctx.get('feel'),
        'hours_since_training': _r(ctx.get('hours_since_training'), 1),
        'last_training_kind': ctx.get('last_training_kind'),
        'stretch_min_7d': rolling(7),
        'stretch_min_28d': rolling(28),
    }
    for a in areas:
        f['hold_s__' + a] = _r(hold[a], 1)
        f['pain__' + a] = pain[a]
        f['pre__' + a] = pre.get(a)
        f['post__' + a] = post.get(a)
        f['delta__' + a] = (post[a] - pre[a]) if a in pre and a in post else None
    try:
        fat = json.loads(ctx['fatigue_snapshot_json']) if ctx.get('fatigue_snapshot_json') else {}
        for g, v in sorted((fat or {}).items()):
            f['fatigue__' + str(g)] = _r(v, 2)
    except (ValueError, TypeError, AttributeError):
        pass
    return f


def snapshot_session(session_id):
    conn = _database.get_db()
    try:
        _sdb.ensure_schema(conn)
        consent = conn.execute("""SELECT collect FROM ml_consent WHERE profile_id =
                                  (SELECT profile_id FROM stretch_sessions WHERE id=?)""", (session_id,)).fetchone()
        if consent is not None and not consent[0]:
            return None
        f = build_session_features(conn, session_id)
        if f is None:
            return None
        conn.execute("""INSERT INTO ml_feature_snapshots (profile_id, entity, entity_id, feature_set, feature_version,
                        features_json, created_at) VALUES (?,?,?,?,?,?,?)
                        ON CONFLICT(entity, entity_id, feature_set, feature_version)
                        DO UPDATE SET features_json=excluded.features_json, created_at=excluded.created_at""",
                     (f['profile_id'], 'stretch_session', session_id, FEATURE_SET, FEATURE_VERSION,
                      json.dumps(f, sort_keys=True), datetime.utcnow().isoformat() + 'Z'))
        conn.commit()
        return f
    finally:
        conn.close()


def backfill():
    conn = _database.get_db()
    try:
        _sdb.ensure_schema(conn)
        ids = [r[0] for r in conn.execute("SELECT id FROM stretch_sessions WHERE status='finished' ORDER BY id")]
    finally:
        conn.close()
    return sum(1 for i in ids if snapshot_session(i) is not None)


def export_rows(profile_ids=None):
    conn = _database.get_db()
    try:
        _sdb.ensure_schema(conn)
        allowed = {r[0] for r in conn.execute('SELECT profile_id FROM ml_consent WHERE export=1')}
        if profile_ids is not None:
            allowed &= set(profile_ids)
        rows = [json.loads(r[0]) for r in conn.execute(
            """SELECT features_json FROM ml_feature_snapshots WHERE feature_set=? AND feature_version=?
               ORDER BY entity_id""", (FEATURE_SET, FEATURE_VERSION)) ]
        return [r for r in rows if r['profile_id'] in allowed]
    finally:
        conn.close()


def export_csv(path):
    rows = export_rows()
    cols = sorted({k for r in rows for k in r})
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    with open(path + '.schema.json', 'w', encoding='utf-8') as fh:
        json.dump({'feature_set': FEATURE_SET, 'feature_version': FEATURE_VERSION, 'columns': cols,
                   'rows': len(rows), 'exported_at': datetime.utcnow().isoformat() + 'Z'}, fh, indent=1)
    return len(rows)


def data_stats():
    conn = _database.get_db()
    try:
        _sdb.ensure_schema(conn)
        out = {}
        for t in ('stretch_sessions', 'stretch_session_steps', 'stretch_step_events', 'stretch_area_ratings',
                  'ml_feature_snapshots'):
            out[t] = conn.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0]
        r = conn.execute('SELECT MAX(created_at) FROM ml_feature_snapshots').fetchone()
        out['last_snapshot'] = r[0]
        out['consent'] = {row[0]: dict(collect=row[1], export=row[2]) for row in
                          conn.execute('SELECT profile_id, collect, export FROM ml_consent')}
        return out
    finally:
        conn.close()


def set_consent(profile_id, collect=None, export=None):
    conn = _database.get_db()
    try:
        _sdb.ensure_schema(conn)
        conn.execute('INSERT OR IGNORE INTO ml_consent (profile_id) VALUES (?)', (profile_id,))
        if collect is not None:
            conn.execute('UPDATE ml_consent SET collect=?, updated_at=? WHERE profile_id=?',
                         (int(bool(collect)), datetime.utcnow().isoformat() + 'Z', profile_id))
        if export is not None:
            conn.execute('UPDATE ml_consent SET export=?, updated_at=? WHERE profile_id=?',
                         (int(bool(export)), datetime.utcnow().isoformat() + 'Z', profile_id))
        conn.commit()
    finally:
        conn.close()


if __name__ == '__main__':
    if '--backfill' in sys.argv:
        print('snapshots:', backfill())
    if '--export' in sys.argv:
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        print('rows:', export_csv(os.path.join(root, 'exports', FEATURE_SET + '.csv')))
