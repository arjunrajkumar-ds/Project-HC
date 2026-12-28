"""
settings.py — app-wide settings registry (PLAN-stretch-module § 8).

One dict, SETTINGS, is the source of truth. Every key has a type, a default
(equal to the constant it replaces, so an empty app_settings table changes
nothing) and the scopes it may be set at. Values resolve:

    profile:<id>  →  global  →  registry default

Admin UI renders itself from SETTINGS. Unknown keys and out-of-range values
are rejected server-side.
"""
import json
from datetime import datetime

from . import database as _database

SETTINGS = {
    # ── stretch (§ 8.1) ─────────────────────────────────────────────────
    'stretch.hold_multiplier': dict(type='float', default=1.0, min=0.5, max=2.0, step=0.05, scopes=('global', 'profile'),
                                    group='Stretch', label='Hold length multiplier'),
    'stretch.prep_s':          dict(type='int', default=5, min=0, max=15, scopes=('global', 'profile'),
                                    group='Stretch', label='Get-into-position time (s)'),
    'stretch.side_swap_s':     dict(type='int', default=3, min=0, max=10, scopes=('global', 'profile'),
                                    group='Stretch', label='Side-swap time (s)'),
    'stretch.auto_advance':    dict(type='bool', default=True, scopes=('global', 'profile'),
                                    group='Stretch', label='Auto-advance between steps'),
    'stretch.scale_dynamic':   dict(type='bool', default=False, scopes=('global',),
                                    group='Stretch', label='Scale dynamic drills with the multiplier'),
    'stretch.sound':           dict(type='enum', default='chime', options=('off', 'tick', 'chime'), scopes=('global', 'profile'),
                                    group='Stretch', label='Sound'),
    'stretch.voice':           dict(type='bool', default=False, scopes=('profile',), group='Stretch', label='Voice cues'),
    'stretch.haptics':         dict(type='bool', default=True, scopes=('profile',), group='Stretch', label='Haptics'),
    'stretch.ask_tightness':   dict(type='bool', default=False, scopes=('profile',), group='Stretch',
                                    label='Ask tightness before starting'),

    # ── food (§ 8.3) — calorie/macro goals are proxy rows onto macro_goals ──
    'food.energy_unit':  dict(type='enum', default='kcal', options=('kcal', 'kj'), scopes=('profile',), group='Food', label='Energy unit'),

    # ── home scoring ────────────────────────────────────────────────────
    'home.cal_hit_band':     dict(type='float', default=0.10, min=0.02, max=0.30, step=0.01, scopes=('global',), group='Home', label='Calories: hit band (±)'),
    'home.cal_partial_band': dict(type='float', default=0.25, min=0.05, max=0.50, step=0.01, scopes=('global',), group='Home', label='Calories: partial band (±)'),
    'home.protein_partial':  dict(type='float', default=0.70, min=0.30, max=0.99, step=0.01, scopes=('global',), group='Home', label='Protein: partial threshold'),
    'home.streak_max_gap':   dict(type='int', default=3, min=1, max=7, scopes=('global',), group='Home', label='Streak: max gap (days)'),
    'home.pace_weeks':       dict(type='int', default=4, min=1, max=12, scopes=('global',), group='Home', label='Pace window (weeks)'),

    # ── day boundary ────────────────────────────────────────────────────
    'day.rollover_hour':  dict(type='int', default=4, min=0, max=6, scopes=('global',), group='Day', label='Day rollover hour', warn=True),
    'day.backdate_hour':  dict(type='int', default=14, min=0, max=23, scopes=('global',), group='Day', label='Backdate stamp hour'),

    # ── cycle program ───────────────────────────────────────────────────
    'cycle.hours':        dict(type='int', default=48, min=24, max=96, scopes=('global',), group='Cycle', label='Cycle length (h)', warn=True),
    'cycle.overdue_cap':  dict(type='float', default=3.0, min=1.0, max=6.0, step=0.5, scopes=('global',), group='Cycle', label='Overdue cap (cycles)', warn=True),
    'cycle.support_sets': dict(type='int', default=3, min=2, max=5, scopes=('global',), group='Cycle', label='Support sets', warn=True, client=True),
    'cycle.score_tie':    dict(type='float', default=0.15, min=0.0, max=0.5, step=0.01, scopes=('global',), group='Cycle', label='Score tie band'),

    # ── ladder / accumulation ───────────────────────────────────────────
    'ladder.mastery':      dict(type='int', default=5, min=3, max=8, scopes=('global',), group='Ladder', label='Passes to master', warn=True),
    'ladder.fajin_target': dict(type='int', default=2, min=1, max=4, scopes=('global',), group='Ladder', label='Fa Jin target', warn=True),
    'ladder.min_rungs':    dict(type='int', default=3, min=2, max=6, scopes=('global',), group='Ladder', label='Min rungs', warn=True, client=True),

    # ── fatigue ─────────────────────────────────────────────────────────
    'fatigue.warm_weight':         dict(type='float', default=0.4, min=0.0, max=1.0, step=0.05, scopes=('global',), group='Fatigue', label='Warm-up weight', warn=True),
    'fatigue.ready':               dict(type='float', default=35.0, min=0, max=100, step=1, scopes=('global',), group='Fatigue', label='Ready ≤', warn=True),
    'fatigue.loaded':              dict(type='float', default=60.0, min=0, max=100, step=1, scopes=('global',), group='Fatigue', label='Loaded ≥', warn=True),
    'fatigue.checkin_ttl_h':       dict(type='float', default=72.0, min=12, max=168, step=1, scopes=('global',), group='Fatigue', label='Check-in TTL (h)'),
    'fatigue.learn_rate':          dict(type='float', default=0.15, min=0.0, max=0.5, step=0.01, scopes=('global',), group='Fatigue', label='Learn rate', warn=True),
    'fatigue.recovery_min_factor': dict(type='float', default=0.5, min=0.1, max=1.0, step=0.05, scopes=('global',), group='Fatigue', label='Recovery min factor'),
    'fatigue.recovery_max_factor': dict(type='float', default=2.0, min=1.0, max=4.0, step=0.1, scopes=('global',), group='Fatigue', label='Recovery max factor'),

    # ── Muay Thai quick drill defaults (localStorage keeps last choice) ──
    'mt.quickdrill.minutes':  dict(type='int', default=20, min=5, max=90, scopes=('global', 'profile'), group='Muay Thai', label='Quick drill minutes', client=True),
    'mt.quickdrill.mode':     dict(type='enum', default='blocks', options=('blocks', 'focus', 'freeflow'), scopes=('global', 'profile'), group='Muay Thai', label='Quick drill mode', client=True),
    'mt.quickdrill.round_s':  dict(type='int', default=180, min=60, max=300, scopes=('global', 'profile'), group='Muay Thai', label='Round (s)', client=True),
    'mt.quickdrill.rest_s':   dict(type='int', default=90, min=0, max=180, scopes=('global', 'profile'), group='Muay Thai', label='Rest (s)', client=True),
}

# Cross-field rules: (key_a, op, key_b) evaluated on effective values.
CROSS_RULES = [
    ('home.cal_hit_band', '<', 'home.cal_partial_band'),
    ('fatigue.ready', '<', 'fatigue.loaded'),
    ('fatigue.recovery_min_factor', '<', 'fatigue.recovery_max_factor'),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS app_settings (
    key        TEXT NOT NULL,
    scope      TEXT NOT NULL,
    value_json TEXT NOT NULL,
    updated_at TEXT,
    PRIMARY KEY (key, scope)
);
CREATE TABLE IF NOT EXISTS app_settings_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    key        TEXT NOT NULL,
    scope      TEXT NOT NULL,
    old_json   TEXT,
    new_json   TEXT,
    profile_id INTEGER,
    at         TEXT NOT NULL
);
"""


class SettingError(ValueError):
    pass


def ensure_schema(conn):
    conn.executescript(SCHEMA)


def _conn():
    c = _database.get_db()
    ensure_schema(c)
    return c


def _scope(profile_id):
    return 'profile:%d' % int(profile_id)


def coerce(key, value):
    """Validate + coerce a raw value for key. Raises SettingError."""
    spec = SETTINGS.get(key)
    if spec is None:
        raise SettingError('unknown setting %r' % key)
    t = spec['type']
    try:
        if t == 'bool':
            if isinstance(value, str):
                value = value.strip().lower() in ('1', 'true', 'on', 'yes')
            return bool(value)
        if t == 'enum':
            if value not in spec['options']:
                raise SettingError('%s must be one of %s' % (key, ', '.join(spec['options'])))
            return value
        v = int(value) if t == 'int' else float(value)
        if isinstance(value, float) and t == 'int' and value != int(value):
            raise SettingError('%s must be a whole number' % key)
    except (TypeError, ValueError) as e:
        if isinstance(e, SettingError):
            raise
        raise SettingError('%s: bad value %r' % (key, value))
    if 'min' in spec and v < spec['min'] or 'max' in spec and v > spec['max']:
        raise SettingError('%s must be between %s and %s' % (key, spec.get('min'), spec.get('max')))
    return v


def _raw(conn, key, scope):
    r = conn.execute('SELECT value_json FROM app_settings WHERE key=? AND scope=?', (key, scope)).fetchone()
    return None if r is None else json.loads(r[0])


def resolve(key, profile_id=None, conn=None):
    """(value, source) where source ∈ {'profile','global','default'}."""
    spec = SETTINGS.get(key)
    if spec is None:
        raise SettingError('unknown setting %r' % key)
    own = conn is None
    conn = conn or _conn()
    try:
        if profile_id is not None and 'profile' in spec['scopes']:
            v = _raw(conn, key, _scope(profile_id))
            if v is not None:
                return v, 'profile'
        if 'global' in spec['scopes']:
            v = _raw(conn, key, 'global')
            if v is not None:
                return v, 'global'
        return spec['default'], 'default'
    finally:
        if own:
            conn.close()


def get_setting(key, profile_id=None):
    """Effective value. Cached per Flask request when available."""
    try:
        from flask import g, has_request_context
        if has_request_context():
            cache = g.setdefault('_settings_cache', {})
            ck = (key, profile_id)
            if ck not in cache:
                cache[ck] = resolve(key, profile_id)[0]
            return cache[ck]
    except ImportError:
        pass
    return resolve(key, profile_id)[0]


def _invalidate():
    try:
        from flask import g, has_request_context
        if has_request_context():
            g.pop('_settings_cache', None)
    except ImportError:
        pass


def _check_cross(conn, key, scope, value, profile_id):
    for a, op, b in CROSS_RULES:
        if key not in (a, b):
            continue
        pid = None if scope == 'global' else profile_id
        va = value if key == a else resolve(a, pid, conn)[0]
        vb = value if key == b else resolve(b, pid, conn)[0]
        if op == '<' and not va < vb:
            raise SettingError('%s must be less than %s' % (SETTINGS[a]['label'], SETTINGS[b]['label']))


def set_setting(key, scope, value, actor_profile_id=None):
    """scope: 'global' or a profile id (int) / 'profile:<id>'. Returns the coerced value."""
    spec = SETTINGS.get(key)
    if spec is None:
        raise SettingError('unknown setting %r' % key)
    pid = None
    if scope != 'global':
        pid = int(str(scope).split(':')[-1])
        scope = _scope(pid)
        if 'profile' not in spec['scopes']:
            raise SettingError('%s is global-only' % key)
    elif 'global' not in spec['scopes']:
        raise SettingError('%s is profile-only' % key)
    v = coerce(key, value)
    conn = _conn()
    try:
        _check_cross(conn, key, scope, v, pid)
        old = _raw(conn, key, scope)
        now = datetime.utcnow().isoformat() + 'Z'
        conn.execute("""INSERT INTO app_settings (key, scope, value_json, updated_at) VALUES (?,?,?,?)
                        ON CONFLICT(key, scope) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at""",
                     (key, scope, json.dumps(v), now))
        conn.execute('INSERT INTO app_settings_log (key, scope, old_json, new_json, profile_id, at) VALUES (?,?,?,?,?,?)',
                     (key, scope, None if old is None else json.dumps(old), json.dumps(v), actor_profile_id, now))
        conn.commit()
    finally:
        conn.close()
    _invalidate()
    return v


def reset_setting(key, scope, actor_profile_id=None):
    if key not in SETTINGS:
        raise SettingError('unknown setting %r' % key)
    if scope != 'global':
        scope = _scope(int(str(scope).split(':')[-1]))
    conn = _conn()
    try:
        old = _raw(conn, key, scope)
        if old is not None:
            conn.execute('DELETE FROM app_settings WHERE key=? AND scope=?', (key, scope))
            conn.execute('INSERT INTO app_settings_log (key, scope, old_json, new_json, profile_id, at) VALUES (?,?,?,?,?,?)',
                         (key, scope, json.dumps(old), None, actor_profile_id, datetime.utcnow().isoformat() + 'Z'))
            conn.commit()
    finally:
        conn.close()
    _invalidate()


def snapshot(profile_id):
    """Every setting with its effective value + source, grouped for the Admin UI."""
    conn = _conn()
    try:
        out = []
        for k, spec in SETTINGS.items():
            v, src = resolve(k, profile_id, conn)
            gv, gsrc = resolve(k, None, conn) if 'global' in spec['scopes'] else (None, None)
            out.append(dict(key=k, value=v, source=src, global_value=gv, global_source=gsrc,
                            profile_ok='profile' in spec['scopes'], global_ok='global' in spec['scopes'],
                            **{x: spec[x] for x in spec}))
        return out
    finally:
        conn.close()


def client_settings(profile_id):
    """Whitelisted keys exposed to JS as window.CFG."""
    return {k: get_setting(k, profile_id) for k, s in SETTINGS.items()
            if s.get('client') or k.startswith('stretch.')}


def recent_log(limit=20):
    conn = _conn()
    try:
        return [dict(r) for r in conn.execute(
            'SELECT key, scope, old_json, new_json, profile_id, at FROM app_settings_log ORDER BY id DESC LIMIT ?', (limit,))]
    finally:
        conn.close()


# ── STRETCH-B2: live application of moved settings (§ 8.3) ────────────────
LIVE_MAP = {
    'day.rollover_hour':           ('gymtracker.gym_bank', 'ROLLOVER_HOUR'),
    'day.backdate_hour':           ('gymtracker.gym_bank', 'BACKDATE_HOUR'),
    'cycle.hours':                 ('gymtracker.programs.cycle', 'CYCLE_HOURS'),
    'cycle.overdue_cap':           ('gymtracker.programs.cycle', 'OVERDUE_CAP'),
    'cycle.support_sets':          ('gymtracker.programs.cycle', 'SUPPORT_SETS'),
    'cycle.score_tie':             ('gymtracker.programs.cycle', 'SCORE_TIE'),
    'ladder.mastery':              ('gymtracker.accumulation', 'MASTERY'),
    'ladder.fajin_target':         ('gymtracker.accumulation', 'FAJIN_TARGET'),
    'ladder.min_rungs':            ('gymtracker.accumulation', 'MIN_RUNGS'),
    'fatigue.warm_weight':         ('gymtracker.fatigue', 'WARM'),
    'fatigue.ready':               ('gymtracker.fatigue', 'READY'),
    'fatigue.loaded':              ('gymtracker.fatigue', 'LOADED'),
    'fatigue.checkin_ttl_h':       ('gymtracker.fatigue', 'CHECKIN_TTL_H'),
    'fatigue.learn_rate':          ('gymtracker.database', 'FATIGUE_LEARN_RATE'),
    'fatigue.recovery_min_factor': ('gymtracker.database', 'FATIGUE_RECOVERY_MIN_FACTOR'),
    'fatigue.recovery_max_factor': ('gymtracker.database', 'FATIGUE_RECOVERY_MAX_FACTOR'),
    'home.cal_hit_band':           ('gymtracker.app', 'HOME_CAL_HIT_BAND'),
    'home.cal_partial_band':       ('gymtracker.app', 'HOME_CAL_PARTIAL_BAND'),
    'home.protein_partial':        ('gymtracker.app', 'HOME_PROT_PARTIAL'),
    'home.streak_max_gap':         ('gymtracker.app', 'STREAK_MAX_GAP'),
    'home.pace_weeks':             ('gymtracker.app', 'PACE_WEEKS'),
}


def apply_live():
    """Push effective global values onto module globals; recompute derived values."""
    import sys
    conn = _conn()
    try:
        rows = {r[0]: json.loads(r[1]) for r in conn.execute(
            "SELECT key, value_json FROM app_settings WHERE scope='global'")}
    finally:
        conn.close()
    for key, (mp, attr) in LIVE_MAP.items():
        m = sys.modules.get(mp)
        if m is None:
            continue
        v = rows.get(key, SETTINGS[key]['default'])
        if getattr(m, attr, None) != v:
            setattr(m, attr, v)
    gb = sys.modules.get('gymtracker.gym_bank')
    if gb is not None:
        gb.TODAY_SQL = "DATE('now', 'localtime', '-{h} hours')".format(h=gb.ROLLOVER_HOUR)
    cy = sys.modules.get('gymtracker.programs.cycle')
    if cy is not None:
        cy.LABEL = '%d-hour cycle' % cy.CYCLE_HOURS
    return rows
