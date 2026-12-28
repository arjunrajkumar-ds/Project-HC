"""
stretch_db.py — data layer for the stretch module (PLAN-stretch-module § 4, § 16).

Library (moves, routines) is shared; sessions, ratings and events are per profile.
Presets are seeded from gymtracker/seed/stretch_presets.json and upserted by slug,
so re-seeding refreshes preset text and never touches customs.
"""
import json
import os
import re
from datetime import datetime

from . import database as _database

SEED_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'seed', 'stretch_presets.json')

SCHEMA = """
CREATE TABLE IF NOT EXISTS stretch_areas (
    slug TEXT PRIMARY KEY, label TEXT NOT NULL, sort_order INTEGER NOT NULL DEFAULT 0, svg_mask TEXT
);
CREATE TABLE IF NOT EXISTS stretch_moves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    area_text TEXT,
    position TEXT NOT NULL CHECK(position IN ('standing','kneeling','seated','supine','prone','quadruped')),
    kind TEXT NOT NULL CHECK(kind IN ('dynamic','static')),
    sided INTEGER NOT NULL DEFAULT 0,
    default_s INTEGER NOT NULL,
    cue TEXT, mistakes TEXT, regression TEXT,
    is_preset INTEGER NOT NULL DEFAULT 0,
    owner_profile_id INTEGER,
    archived INTEGER NOT NULL DEFAULT 0,
    created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS stretch_move_areas (
    move_id INTEGER NOT NULL REFERENCES stretch_moves(id) ON DELETE CASCADE,
    area_slug TEXT NOT NULL REFERENCES stretch_areas(slug),
    weight REAL NOT NULL DEFAULT 1.0,
    PRIMARY KEY (move_id, area_slug)
);
CREATE TABLE IF NOT EXISTS stretch_routines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    type TEXT NOT NULL CHECK(type IN ('warmup','cooldown','recovery','custom')),
    description TEXT,
    is_preset INTEGER NOT NULL DEFAULT 0,
    owner_profile_id INTEGER,
    source_routine_id INTEGER,
    archived INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 100,
    created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS stretch_routine_steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    routine_id INTEGER NOT NULL REFERENCES stretch_routines(id) ON DELETE CASCADE,
    ord INTEGER NOT NULL,
    move_id INTEGER NOT NULL REFERENCES stretch_moves(id),
    side TEXT NOT NULL CHECK(side IN ('L','R','both')),
    duration_s INTEGER NOT NULL CHECK(duration_s BETWEEN 5 AND 300),
    rest_s INTEGER NOT NULL DEFAULT 0 CHECK(rest_s BETWEEN 0 AND 60),
    cue_override TEXT,
    UNIQUE (routine_id, ord)
);
CREATE TABLE IF NOT EXISTS stretch_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL,
    routine_id INTEGER NOT NULL REFERENCES stretch_routines(id),
    routine_snapshot_json TEXT NOT NULL,
    date TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','finished','abandoned')),
    planned_s INTEGER, actual_s INTEGER,
    hold_multiplier REAL NOT NULL DEFAULT 1.0,
    notes TEXT,
    client_id TEXT UNIQUE
);
CREATE INDEX IF NOT EXISTS ix_stretch_sessions_pd ON stretch_sessions(profile_id, date);
CREATE TABLE IF NOT EXISTS stretch_session_steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES stretch_sessions(id) ON DELETE CASCADE,
    ord INTEGER NOT NULL,
    move_id INTEGER NOT NULL,
    side TEXT NOT NULL,
    planned_s INTEGER NOT NULL,
    actual_s INTEGER NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('done','skipped','extended','partial')),
    flag TEXT CHECK(flag IN ('tight','pain') OR flag IS NULL),
    UNIQUE (session_id, ord)
);
CREATE TABLE IF NOT EXISTS stretch_area_ratings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES stretch_sessions(id) ON DELETE CASCADE,
    profile_id INTEGER NOT NULL,
    area_slug TEXT NOT NULL REFERENCES stretch_areas(slug),
    phase TEXT NOT NULL CHECK(phase IN ('pre','post')),
    score INTEGER NOT NULL CHECK(score BETWEEN 1 AND 5),
    recorded_at TEXT NOT NULL,
    UNIQUE (session_id, area_slug, phase)
);
CREATE TABLE IF NOT EXISTS stretch_step_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES stretch_sessions(id) ON DELETE CASCADE,
    ord INTEGER NOT NULL,
    ts_ms INTEGER NOT NULL,
    event TEXT NOT NULL CHECK(event IN ('start','pause','resume','skip','back','extend','flag_tight','flag_pain','end')),
    payload_json TEXT,
    client_id TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS stretch_session_context (
    session_id INTEGER PRIMARY KEY REFERENCES stretch_sessions(id) ON DELETE CASCADE,
    context TEXT, feel TEXT,
    hours_since_training REAL, last_training_kind TEXT,
    fatigue_snapshot_json TEXT, device TEXT, app_version TEXT
);
CREATE TABLE IF NOT EXISTS ml_feature_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL,
    entity TEXT NOT NULL, entity_id INTEGER NOT NULL,
    feature_set TEXT NOT NULL, feature_version INTEGER NOT NULL,
    features_json TEXT NOT NULL, created_at TEXT NOT NULL,
    UNIQUE (entity, entity_id, feature_set, feature_version)
);
CREATE TABLE IF NOT EXISTS ml_consent (
    profile_id INTEGER PRIMARY KEY,
    collect INTEGER NOT NULL DEFAULT 1,
    export INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT
);
"""

POSITIONS = ('standing', 'kneeling', 'seated', 'supine', 'prone', 'quadruped')
FLOOR = {'kneeling', 'seated', 'supine', 'prone', 'quadruped'}


def _now():
    return datetime.utcnow().isoformat() + 'Z'


def ensure_schema(conn):
    conn.executescript(SCHEMA)


def _conn():
    c = _database.get_db()
    ensure_schema(c)
    return c


def slugify(name):
    return re.sub(r'[^a-z0-9]+', '_', (name or '').lower()).strip('_')[:48] or 'move'


# ── seeding ─────────────────────────────────────────────────────────────
def seed_presets(conn, path=SEED_PATH):
    """Upsert areas, preset moves and preset routines by slug. Idempotent."""
    data = json.load(open(path, encoding='utf-8'))
    now = _now()
    for i, (slug, label) in enumerate(data['areas']):
        conn.execute("""INSERT INTO stretch_areas (slug, label, sort_order) VALUES (?,?,?)
                        ON CONFLICT(slug) DO UPDATE SET label=excluded.label, sort_order=excluded.sort_order""",
                     (slug, label, i))
    ids = {}
    for m in data['moves']:
        conn.execute("""INSERT INTO stretch_moves (slug, name, area_text, position, kind, sided, default_s, cue,
                                                   mistakes, regression, is_preset, created_at, updated_at)
                        VALUES (?,?,?,?,?,?,?,?,?,?,1,?,?)
                        ON CONFLICT(slug) DO UPDATE SET name=excluded.name, area_text=excluded.area_text,
                          position=excluded.position, kind=excluded.kind, sided=excluded.sided,
                          default_s=excluded.default_s, cue=excluded.cue, mistakes=excluded.mistakes,
                          regression=excluded.regression, updated_at=excluded.updated_at
                        WHERE stretch_moves.is_preset = 1""",
                     (m['slug'], m['name'], m.get('area_text'), m['position'], m['kind'], m['sided'], m['default_s'],
                      m.get('cue'), m.get('mistakes'), m.get('regression'), now, now))
        mid = conn.execute('SELECT id FROM stretch_moves WHERE slug=?', (m['slug'],)).fetchone()[0]
        ids[m['slug']] = mid
        conn.execute('DELETE FROM stretch_move_areas WHERE move_id=?', (mid,))
        for a, w in m['areas']:
            conn.execute('INSERT INTO stretch_move_areas (move_id, area_slug, weight) VALUES (?,?,?)', (mid, a, w))
    for i, r in enumerate(data['routines']):
        conn.execute("""INSERT INTO stretch_routines (slug, name, type, is_preset, sort_order, created_at, updated_at)
                        VALUES (?,?,?,1,?,?,?)
                        ON CONFLICT(slug) DO UPDATE SET name=excluded.name, type=excluded.type,
                          sort_order=excluded.sort_order, updated_at=excluded.updated_at
                        WHERE stretch_routines.is_preset = 1""",
                     (r['slug'], r['name'], r['type'], i, now, now))
        rid = conn.execute('SELECT id FROM stretch_routines WHERE slug=?', (r['slug'],)).fetchone()[0]
        conn.execute('DELETE FROM stretch_routine_steps WHERE routine_id=?', (rid,))
        for o, s in enumerate(r['steps']):
            conn.execute("""INSERT INTO stretch_routine_steps (routine_id, ord, move_id, side, duration_s, rest_s)
                            VALUES (?,?,?,?,?,?)""", (rid, o, ids[s['move']], s['side'], s['duration_s'], s['rest_s']))
    conn.commit()


def init_stretch(conn):
    """Called from database.init_db(): schema + preset seed + capability seeds."""
    ensure_schema(conn)
    if os.path.exists(SEED_PATH):
        seed_presets(conn)
    for cap in ('stretch', 'admin'):
        conn.execute("""INSERT INTO profile_capabilities (profile_id, capability_key, granted_at) VALUES (1, ?, ?)
                        ON CONFLICT(profile_id, capability_key) DO NOTHING""", (cap, _now()))
    conn.commit()


# ── reads ───────────────────────────────────────────────────────────────
def list_areas():
    c = _conn()
    try:
        return [dict(r) for r in c.execute('SELECT slug, label FROM stretch_areas ORDER BY sort_order')]
    finally:
        c.close()


def _move_areas(c, move_ids):
    out = {}
    if not move_ids:
        return out
    q = 'SELECT move_id, area_slug, weight FROM stretch_move_areas WHERE move_id IN (%s) ORDER BY weight DESC' % \
        ','.join('?' * len(move_ids))
    for r in c.execute(q, list(move_ids)):
        out.setdefault(r['move_id'], []).append({'area': r['area_slug'], 'weight': r['weight']})
    return out


def list_moves(profile_id):
    c = _conn()
    try:
        rows = [dict(r) for r in c.execute(
            """SELECT * FROM stretch_moves WHERE archived=0 AND (is_preset=1 OR owner_profile_id=?)
               ORDER BY is_preset DESC, name""", (profile_id,))]
        areas = _move_areas(c, [r['id'] for r in rows])
        for r in rows:
            r['areas'] = areas.get(r['id'], [])
        return rows
    finally:
        c.close()


def effective_hold(duration_s, kind, multiplier, scale_dynamic=False):
    if kind == 'dynamic' and not scale_dynamic:
        return int(duration_s)
    v = int(round(duration_s * float(multiplier) / 5.0) * 5)
    return max(10, min(300, v))


def get_routine(rid_or_slug, profile_id=None, multiplier=1.0, scale_dynamic=False):
    c = _conn()
    try:
        col = 'id' if isinstance(rid_or_slug, int) or str(rid_or_slug).isdigit() else 'slug'
        r = c.execute('SELECT * FROM stretch_routines WHERE %s=? AND archived=0' % col, (rid_or_slug,)).fetchone()
        if r is None:
            return None
        r = dict(r)
        if not r['is_preset'] and profile_id is not None and r['owner_profile_id'] != profile_id:
            return None
        steps = [dict(s) for s in c.execute(
            """SELECT s.ord, s.side, s.duration_s, s.rest_s, s.cue_override, m.id AS move_id, m.slug, m.name,
                      m.position, m.kind, m.sided, m.cue, m.regression, m.area_text
               FROM stretch_routine_steps s JOIN stretch_moves m ON m.id = s.move_id
               WHERE s.routine_id=? ORDER BY s.ord""", (r['id'],))]
        areas = _move_areas(c, {s['move_id'] for s in steps})
        total = 0
        prev_pos = None
        for s in steps:
            s['areas'] = areas.get(s['move_id'], [])
            s['cue'] = s['cue_override'] or s['cue']
            s['hold_s'] = effective_hold(s['duration_s'], s['kind'], multiplier, scale_dynamic)
            s['position_change'] = prev_pos is not None and s['position'] != prev_pos
            s['to_floor'] = s['position_change'] and s['position'] in FLOOR and prev_pos not in FLOOR
            prev_pos = s['position']
            total += s['hold_s'] + s['rest_s']
        r['steps'] = steps
        r['total_s'] = total
        r['n_moves'] = len({s['move_id'] for s in steps})
        r['target_areas'] = sorted({a['area'] for s in steps for a in s['areas'] if a['weight'] >= 1})
        r['position_changes'] = sum(1 for s in steps if s['position_change'])
        return r
    finally:
        c.close()


def list_routines(profile_id, multiplier=1.0, scale_dynamic=False):
    c = _conn()
    try:
        ids = [r[0] for r in c.execute(
            """SELECT id FROM stretch_routines WHERE archived=0 AND (is_preset=1 OR owner_profile_id=?)
               ORDER BY is_preset DESC, sort_order, name""", (profile_id,))]
        last = {r['routine_id']: r['d'] for r in c.execute(
            """SELECT routine_id, MAX(date) AS d FROM stretch_sessions WHERE profile_id=? AND status='finished'
               GROUP BY routine_id""", (profile_id,))}
    finally:
        c.close()
    out = []
    for i in ids:
        r = get_routine(i, profile_id, multiplier, scale_dynamic)
        r['last_date'] = last.get(i)
        out.append(r)
    return out


# ── custom routine CRUD ────────────────────────────────────────────────
class StretchError(ValueError):
    pass


def _validate_steps(steps):
    if not steps:
        raise StretchError('A routine needs at least one step')
    for s in steps:
        if not (5 <= int(s['duration_s']) <= 300):
            raise StretchError('Holds must be 5–300 s')
        if not (0 <= int(s.get('rest_s', 0)) <= 60):
            raise StretchError('Rest must be 0–60 s')
        if s.get('side', 'both') not in ('L', 'R', 'both'):
            raise StretchError('Bad side')


def save_routine(profile_id, name, rtype, steps, routine_id=None):
    """Create or replace a custom routine. steps: [{move_id, side, duration_s, rest_s, cue_override?}]"""
    name = (name or '').strip()
    if not name:
        raise StretchError('Name is required')
    if rtype not in ('warmup', 'cooldown', 'recovery', 'custom'):
        rtype = 'custom'
    _validate_steps(steps)
    c = _conn()
    try:
        now = _now()
        if routine_id:
            r = c.execute('SELECT is_preset, owner_profile_id FROM stretch_routines WHERE id=?', (routine_id,)).fetchone()
            if r is None or r['is_preset']:
                raise StretchError('Presets are read-only')
            if r['owner_profile_id'] != profile_id:
                raise StretchError('Not yours')
            c.execute('UPDATE stretch_routines SET name=?, type=?, updated_at=? WHERE id=?', (name, rtype, now, routine_id))
            c.execute('DELETE FROM stretch_routine_steps WHERE routine_id=?', (routine_id,))
        else:
            base = 'p%d_%s' % (profile_id, slugify(name))
            slug, n = base, 2
            while c.execute('SELECT 1 FROM stretch_routines WHERE slug=?', (slug,)).fetchone():
                slug, n = '%s_%d' % (base, n), n + 1
            cur = c.execute("""INSERT INTO stretch_routines (slug, name, type, is_preset, owner_profile_id, created_at, updated_at)
                               VALUES (?,?,?,0,?,?,?)""", (slug, name, rtype, profile_id, now, now))
            routine_id = cur.lastrowid
        for o, s in enumerate(steps):
            c.execute("""INSERT INTO stretch_routine_steps (routine_id, ord, move_id, side, duration_s, rest_s, cue_override)
                         VALUES (?,?,?,?,?,?,?)""",
                      (routine_id, o, int(s['move_id']), s.get('side', 'both'), int(s['duration_s']),
                       int(s.get('rest_s', 0)), s.get('cue_override')))
        c.commit()
        return routine_id
    finally:
        c.close()


def duplicate_routine(profile_id, routine_id):
    r = get_routine(int(routine_id), profile_id)
    if r is None:
        raise StretchError('Not found')
    steps = [dict(move_id=s['move_id'], side=s['side'], duration_s=s['duration_s'], rest_s=s['rest_s'],
                  cue_override=s['cue_override']) for s in r['steps']]
    nid = save_routine(profile_id, r['name'] + ' (mine)', r['type'], steps)
    c = _conn()
    try:
        c.execute('UPDATE stretch_routines SET source_routine_id=? WHERE id=?', (r['id'], nid))
        c.commit()
    finally:
        c.close()
    return nid


def archive_routine(profile_id, routine_id):
    c = _conn()
    try:
        r = c.execute('SELECT is_preset, owner_profile_id FROM stretch_routines WHERE id=?', (routine_id,)).fetchone()
        if r is None or r['is_preset'] or r['owner_profile_id'] != profile_id:
            raise StretchError('Presets are read-only')
        c.execute('UPDATE stretch_routines SET archived=1, updated_at=? WHERE id=?', (_now(), routine_id))
        c.commit()
    finally:
        c.close()


def save_move(profile_id, data, move_id=None):
    name = (data.get('name') or '').strip()
    if not name:
        raise StretchError('Name is required')
    pos = data.get('position', 'standing')
    kind = data.get('kind', 'static')
    if pos not in POSITIONS or kind not in ('static', 'dynamic'):
        raise StretchError('Bad position/kind')
    dflt = int(data.get('default_s', 30))
    if not 5 <= dflt <= 300:
        raise StretchError('Hold must be 5–300 s')
    areas = [a for a in data.get('areas', []) if a]
    c = _conn()
    try:
        valid = {r[0] for r in c.execute('SELECT slug FROM stretch_areas')}
        areas = [a for a in areas if a in valid]
        now = _now()
        if move_id:
            r = c.execute('SELECT is_preset, owner_profile_id FROM stretch_moves WHERE id=?', (move_id,)).fetchone()
            if r is None or r['is_preset'] or r['owner_profile_id'] != profile_id:
                raise StretchError('Presets are read-only')
            c.execute("""UPDATE stretch_moves SET name=?, position=?, kind=?, sided=?, default_s=?, cue=?, regression=?,
                         updated_at=? WHERE id=?""",
                      (name, pos, kind, int(bool(data.get('sided'))), dflt, data.get('cue'), data.get('regression'), now, move_id))
        else:
            base = 'p%d_%s' % (profile_id, slugify(name))
            slug, n = base, 2
            while c.execute('SELECT 1 FROM stretch_moves WHERE slug=?', (slug,)).fetchone():
                slug, n = '%s_%d' % (base, n), n + 1
            move_id = c.execute("""INSERT INTO stretch_moves (slug, name, position, kind, sided, default_s, cue, regression,
                                   is_preset, owner_profile_id, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,0,?,?,?)""",
                                (slug, name, pos, kind, int(bool(data.get('sided'))), dflt, data.get('cue'),
                                 data.get('regression'), profile_id, now, now)).lastrowid
        c.execute('DELETE FROM stretch_move_areas WHERE move_id=?', (move_id,))
        for i, a in enumerate(areas):
            c.execute('INSERT INTO stretch_move_areas VALUES (?,?,?)', (move_id, a, 1.0 if i == 0 else 0.5))
        c.commit()
        return move_id
    finally:
        c.close()


# ── sessions ────────────────────────────────────────────────────────────
def start_session(profile_id, routine_id, date, multiplier=1.0, scale_dynamic=False, client_id=None, context=None):
    c = _conn()
    try:
        if client_id:
            r = c.execute('SELECT id FROM stretch_sessions WHERE client_id=?', (client_id,)).fetchone()
            if r:
                return r[0]
    finally:
        c.close()
    r = get_routine(int(routine_id), profile_id, multiplier, scale_dynamic)
    if r is None:
        raise StretchError('Routine not found')
    snap = dict(id=r['id'], name=r['name'], type=r['type'], total_s=r['total_s'], target_areas=r['target_areas'],
                steps=[{k: s[k] for k in ('ord', 'move_id', 'slug', 'name', 'side', 'hold_s', 'rest_s', 'cue', 'position',
                                          'kind', 'areas', 'position_change', 'to_floor', 'regression')} for s in r['steps']])
    c = _conn()
    try:
        sid = c.execute("""INSERT INTO stretch_sessions (profile_id, routine_id, routine_snapshot_json, date, started_at,
                           status, planned_s, hold_multiplier, client_id) VALUES (?,?,?,?,?,'open',?,?,?)""",
                        (profile_id, r['id'], json.dumps(snap), date, _now(), r['total_s'], multiplier, client_id)).lastrowid
        ctx = context or {}
        c.execute("""INSERT INTO stretch_session_context (session_id, context, hours_since_training, last_training_kind,
                     fatigue_snapshot_json, device, app_version) VALUES (?,?,?,?,?,?,?)""",
                  (sid, ctx.get('context'), ctx.get('hours_since_training'), ctx.get('last_training_kind'),
                   json.dumps(ctx.get('fatigue')) if ctx.get('fatigue') is not None else None,
                   ctx.get('device'), ctx.get('app_version')))
        c.commit()
        return sid
    finally:
        c.close()


def get_session(session_id, profile_id=None):
    c = _conn()
    try:
        s = c.execute('SELECT * FROM stretch_sessions WHERE id=?', (session_id,)).fetchone()
        if s is None or (profile_id is not None and s['profile_id'] != profile_id):
            return None
        s = dict(s)
        s['snapshot'] = json.loads(s.pop('routine_snapshot_json'))
        s['steps'] = [dict(r) for r in c.execute(
            'SELECT * FROM stretch_session_steps WHERE session_id=? ORDER BY ord', (session_id,))]
        s['ratings'] = [dict(r) for r in c.execute(
            'SELECT area_slug, phase, score FROM stretch_area_ratings WHERE session_id=?', (session_id,))]
        ctx = c.execute('SELECT * FROM stretch_session_context WHERE session_id=?', (session_id,)).fetchone()
        s['context'] = dict(ctx) if ctx else {}
        return s
    finally:
        c.close()


def open_session_for(profile_id, date):
    c = _conn()
    try:
        r = c.execute("""SELECT id FROM stretch_sessions WHERE profile_id=? AND date=? AND status='open'
                         ORDER BY id DESC LIMIT 1""", (profile_id, date)).fetchone()
        return r[0] if r else None
    finally:
        c.close()


def log_step(session_id, profile_id, ord_, planned_s, actual_s, outcome, flag=None):
    if outcome not in ('done', 'skipped', 'extended', 'partial'):
        raise StretchError('Bad outcome')
    if flag not in (None, 'tight', 'pain'):
        raise StretchError('Bad flag')
    s = get_session(session_id, profile_id)
    if s is None:
        raise StretchError('Session not found')
    if s['status'] != 'open':
        raise StretchError('Session closed')
    snap = {x['ord']: x for x in s['snapshot']['steps']}
    if int(ord_) not in snap:
        raise StretchError('Bad step')
    st = snap[int(ord_)]
    c = _conn()
    try:
        c.execute("""INSERT INTO stretch_session_steps (session_id, ord, move_id, side, planned_s, actual_s, outcome, flag)
                     VALUES (?,?,?,?,?,?,?,?)
                     ON CONFLICT(session_id, ord) DO UPDATE SET actual_s=excluded.actual_s, outcome=excluded.outcome,
                       flag=excluded.flag""",
                  (session_id, int(ord_), st['move_id'], st['side'], int(planned_s), max(0, int(actual_s)), outcome, flag))
        c.commit()
    finally:
        c.close()


def log_events(session_id, profile_id, events):
    """Append raw player events (ML ground truth). Dedupes on client_id."""
    s = get_session(session_id, profile_id)
    if s is None:
        raise StretchError('Session not found')
    c = _conn()
    n = 0
    try:
        for e in events or []:
            if e.get('event') not in ('start', 'pause', 'resume', 'skip', 'back', 'extend', 'flag_tight', 'flag_pain', 'end'):
                continue
            cur = c.execute("""INSERT OR IGNORE INTO stretch_step_events (session_id, ord, ts_ms, event, payload_json, client_id)
                               VALUES (?,?,?,?,?,?)""",
                            (session_id, int(e.get('ord', 0)), int(e.get('ts_ms', 0)), e['event'],
                             json.dumps(e.get('payload')) if e.get('payload') is not None else None, e.get('client_id')))
            n += cur.rowcount
        c.commit()
        return n
    finally:
        c.close()


def save_ratings(session_id, profile_id, phase, ratings):
    """ratings: {area_slug: 1..5}"""
    if phase not in ('pre', 'post'):
        raise StretchError('Bad phase')
    c = _conn()
    try:
        valid = {r[0] for r in c.execute('SELECT slug FROM stretch_areas')}
        now = _now()
        for a, v in (ratings or {}).items():
            if a not in valid or v in (None, ''):
                continue
            v = int(v)
            if not 1 <= v <= 5:
                raise StretchError('Scores are 1–5')
            c.execute("""INSERT INTO stretch_area_ratings (session_id, profile_id, area_slug, phase, score, recorded_at)
                         VALUES (?,?,?,?,?,?) ON CONFLICT(session_id, area_slug, phase)
                         DO UPDATE SET score=excluded.score, recorded_at=excluded.recorded_at""",
                      (session_id, profile_id, a, phase, v, now))
        c.commit()
    finally:
        c.close()


def finish_session(session_id, profile_id, notes=None, ratings=None, feel=None, context=None):
    s = get_session(session_id, profile_id)
    if s is None:
        raise StretchError('Session not found')
    if ratings:
        save_ratings(session_id, profile_id, 'post', ratings)
    c = _conn()
    try:
        actual = c.execute('SELECT COALESCE(SUM(actual_s),0) FROM stretch_session_steps WHERE session_id=?',
                           (session_id,)).fetchone()[0]
        c.execute("""UPDATE stretch_sessions SET status='finished', finished_at=?, actual_s=?, notes=? WHERE id=?""",
                  (_now(), actual, notes, session_id))
        if feel or context:
            c.execute('UPDATE stretch_session_context SET feel=COALESCE(?, feel), context=COALESCE(?, context) WHERE session_id=?',
                      (feel, context, session_id))
        c.commit()
    finally:
        c.close()
    try:
        from .ml import features as _f
        _f.snapshot_session(session_id)
    except Exception:
        pass
    return get_session(session_id, profile_id)


def abandon_session(session_id, profile_id):
    c = _conn()
    try:
        c.execute("UPDATE stretch_sessions SET status='abandoned', finished_at=? WHERE id=? AND profile_id=?",
                  (_now(), session_id, profile_id))
        c.commit()
    finally:
        c.close()


def counts_for_streak(session):
    """S19: finished and ≥ 50% of planned steps done/extended/partial."""
    if session['status'] != 'finished':
        return False
    n = len(session['snapshot']['steps']) or 1
    done = sum(1 for x in session['steps'] if x['outcome'] != 'skipped')
    return done * 2 >= n


def stretch_days(profile_id, start, end, streak_only=False):
    """{date: [{session_id, type, name, minutes}]} for finished sessions in [start, end]."""
    c = _conn()
    try:
        ids = [r[0] for r in c.execute(
            """SELECT id FROM stretch_sessions WHERE profile_id=? AND status='finished' AND date BETWEEN ? AND ?
               ORDER BY date, id""", (profile_id, start, end))]
    finally:
        c.close()
    out = {}
    for i in ids:
        s = get_session(i)
        if streak_only and not counts_for_streak(s):
            continue
        out.setdefault(s['date'], []).append(dict(session_id=i, type=s['snapshot']['type'], name=s['snapshot']['name'],
                                                  minutes=round((s['actual_s'] or 0) / 60)))
    return out


def recent_sessions(profile_id, limit=10):
    c = _conn()
    try:
        return [dict(r) for r in c.execute(
            """SELECT s.id, s.date, s.status, s.actual_s, s.planned_s, r.name, r.type FROM stretch_sessions s
               JOIN stretch_routines r ON r.id = s.routine_id WHERE s.profile_id=? AND s.status='finished'
               ORDER BY s.date DESC, s.id DESC LIMIT ?""", (profile_id, limit))]
    finally:
        c.close()
