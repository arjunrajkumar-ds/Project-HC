
import json as _json
import os as _os
import re as _re
import secrets as _secrets
from urllib.parse import quote as _urlquote
from datetime import date as date_type, timedelta
from flask import Flask, render_template, request, redirect, url_for, session, abort, make_response
from datetime import datetime as _datetime
from .database import init_db, get_db, get_session_cardio, get_cardio_choices, log_cardio_session, get_muscle_group_activity, bank_scope_for_profile, get_fatigue_state, get_sessions_with_headlines, get_session_detail_with_progression, get_macro_goals, set_macro_goals, sync_food_log_from_library, get_food_log, add_food_entry, log_food_entry, delete_food_entry, get_pending_foods, define_food_item, delete_food_item, get_food_history, get_recent_foods, get_food_suggestions, get_food_library, get_food_components, get_food_component_mode, save_food_components, save_food_components_pct, get_profiles, _parse_qty_name, _parse_gram_prefix, _food_key, log_food_reconciliation, get_food_reconciliations, log_body_weight, get_body_weight, get_body_weight_history, get_pilates_session, get_mission_progress, clear_mission_stage, get_exercise_tallies, bump_exercise_tally, ack_exercise_tally, get_crew_status, get_food_types, create_food_type, update_food_type, delete_food_type, count_foods_with_type, get_distinct_source_names, enrich_log_entries, get_goal_foods, add_food_goal, update_food_goal, delete_food_goal, get_weekly_goal_progress, get_workout_engine, set_workout_engine, get_profile_capabilities, has_capability, grant_capability, revoke_capability, nicotine_bump, nicotine_undo, get_nicotine_today, get_nicotine_week
from .swim_routes import bp as swim_bp
from .pilates_routes import bp as pilates_bp
from .mt_routes import bp as mt_bp
from .database import TIER_BOUNDS
from .energy import KJ_PER_KCAL
from .gym_bank import get_last_gym_session, get_last_session_multisource, get_week_activity_days, get_gym_training_days, get_gym_exercise_groups, get_weight_rep_day_groups, get_gym_bank, get_gym_bank_grouped, get_gym_exercise, gym_add_exercise, gym_update_exercise, gym_set_enabled, gym_archive_exercise, gym_unarchive_exercise, gym_delete_exercise, gym_reorder_function, get_gym_functions, gym_add_function, log_gym_set, get_today_tally, undo_last_today, get_or_create_today_gym_session, get_exercise_prefill, get_live_session_state, get_recent_sessions, training_today, is_today_session_finished, apply_session_rollover, get_exercise_recency, get_e1rm_bests, get_previous_session_sets, delete_gym_set, end_gym_session, _valid_training_day, TRACKING_TYPES, TRACKING_FIELDS, PROGRESSION_FIELD_LABELS, TIER_LABELS
app = Flask(__name__,
            template_folder=_os.path.join(_os.path.dirname(_os.path.dirname(__file__)), 'templates'),
            static_folder=_os.path.join(_os.path.dirname(_os.path.dirname(__file__)), 'static'))
app.secret_key = _os.environ.get('SECRET_KEY', 'gymtracker-local-secret-key')
app.jinja_env.filters['enumerate'] = enumerate
app.jinja_env.filters['fromjson'] = _json.loads

app.jinja_env.filters['urlencode'] = lambda s: _urlquote(str(s), safe='')

app.jinja_env.filters['strip_food_prefix'] = lambda s: _re.sub('^\\d+(?:\\.\\d+)?\\s*(?:g|ml|kg|l|oz|x)\\s+', '', s, flags=_re.IGNORECASE).strip()
app.jinja_env.filters['food_key'] = _food_key
_MONTHS = [
    'Jan',
    'Feb',
    'Mar',
    'Apr',
    'May',
    'Jun',
    'Jul',
    'Aug',
    'Sep',
    'Oct',
    'Nov',
    'Dec']
_FUZZY_QTY_RE = _re.compile('^(\\d+(?:\\.\\d+)?)\\s+(g|ml|kg|l|oz|lb)\\b', _re.IGNORECASE)

def _normalize_food_name(name):
    """Collapse '<number> <unit>' → '<number><unit>'. Returns (normalized, changed)."""
    normalized = _FUZZY_QTY_RE.sub('\\1\\2', name.strip(), count=1)
    return (normalized, normalized != name.strip())

_DAYS = [
    'Mon',
    'Tue',
    'Wed',
    'Thu',
    'Fri',
    'Sat',
    'Sun']

def _fmt_date(iso_str):
    """'2026-05-22' -> 'Fri 22 May'"""
    try:
        from datetime import date as _d
        d = _d.fromisoformat(iso_str)
        return f"{_DAYS[d.weekday()]} {d.day} {_MONTHS[d.month-1]}"
    except Exception:
        return iso_str

app.jinja_env.filters['fmt_date'] = _fmt_date
app.register_blueprint(swim_bp)
app.register_blueprint(pilates_bp)
app.register_blueprint(mt_bp)
# STRETCH-MODULE: stretch + admin blueprints (docs/PLAN-stretch-module.md)
@app.before_request
def _apply_live_settings():
    # STRETCH-B2: Admin global settings → module globals (one query)
    try:
        from . import settings as _st_live
        _st_live.apply_live()
    except Exception as _e:
        app.logger.warning('apply_live failed: %s', _e)
from .stretch_routes import bp as stretch_bp
from .admin_routes import bp as admin_bp
app.register_blueprint(stretch_bp)
app.register_blueprint(admin_bp)


def _stretch_door_meta():
    # STRETCH-MODULE: label for the Cardio → Stretch door
    try:
        from . import stretch_db as _sdb
        from .gym_bank import training_today as _tt
        _pid_ = session.get('profile_id', 1)
        if get_workout_engine(_pid_) != 'scheme':
            return ''
        _d = _tt()
        _x = _sdb.stretch_days(_pid_, _d, _d).get(_d)
        return ('%s done · %d min' % (_x[-1]['name'].split(' ')[-1], _x[-1]['minutes'])) if _x else ''
    except Exception:
        return ''


@app.context_processor
def _inject_stretch_admin():
    # STRETCH-MODULE: capability flags + window.CFG for every template
    try:
        from . import settings as _st
        _pid_ = session.get('profile_id')
        if not _pid_:
            return {'has_stretch': False, 'has_admin': False, 'client_settings': {}}
        _caps = get_profile_capabilities(_pid_)
        _scheme = get_workout_engine(_pid_) == 'scheme'
        return {'has_stretch': 'stretch' in _caps and _scheme,  # S11: Train door only for scheme
                'has_stretch_any': 'stretch' in _caps, 'has_admin': 'admin' in _caps,
                'stretch_door_meta': _stretch_door_meta() if ('stretch' in _caps and _scheme
                                                              and request.path.startswith('/train')) else '',
                'client_settings': _st.client_settings(_pid_)}
    except Exception:
        return {'has_stretch': False, 'has_admin': False, 'client_settings': {}}

def _csrf_token():
    if 'csrf_token' not in session:
        session['csrf_token'] = _secrets.token_hex(32)
    return session['csrf_token']

app.jinja_env.globals['csrf_token'] = _csrf_token

def _validate_date(date_str, fallback=None):
    try:
        date_type.fromisoformat(str(date_str))
        return str(date_str)
    except (ValueError, TypeError):
        return fallback if fallback is not None else date_type.today().isoformat()


def _safe_float(value, default=0.0):
    try:
        if value is None or value == '':
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _safe_int(value, default=0):
    try:
        if value is None or value == '':
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _profile_id():
    return session.get('profile_id', 1)


@app.context_processor
def inject_profile():
    pid = session.get('profile_id')
    if pid:
        db = get_db()
        profile = db.execute('SELECT * FROM profiles WHERE id=?', (pid,)).fetchone()
        db.close()
        return {'current_profile': dict(profile) if profile else None}
    return {'current_profile': None}


# ═══════════════════════════════════════════════════════════════════════════
# WORKOUT-ENGINE REGISTRY  (Profile Convergence — Stage A)
# ───────────────────────────────────────────────────────────────────────────
# Each profile maps to exactly one workout engine via profiles.workout_engine
# (read with get_workout_engine()); engine identity NEVER comes from a profile-id
# literal. Each engine declares a capability descriptor: the home-slot partial it
# contributes, its bottom-nav tab-set, and the allow-list of workout/engine route
# endpoint names it exposes. Shared endpoints (food, weight, goals, home,
# profiles, info) are allowed for every engine and are listed in SHARED_ENDPOINTS.
#
# Stage A introduces the registry and routes *reads* (nav + guard) through it in
# later stages; the home-slot partials are wired when the unified shell lands
# (Stage B) and the nav/guard switch to the registry in Stage C.
# ═══════════════════════════════════════════════════════════════════════════

# Endpoints every profile may reach regardless of engine (shared shell + food +
# weight + goals + profile switching + static/info). Never gated by engine.
SHARED_ENDPOINTS = {
    # Home shell + profile switching + static/info
    'dashboard', 'profiles', 'profiles_select', 'info', 'static',
    # Food (all shared)
    'food', 'food_shared', 'food_log_add', 'food_log_delete', 'food_api_entry',
    'food_api_entry_meal', 'food_api_entry_update', 'food_api_define',
    'food_goals_set', 'food_meal_log', 'food_components_save', 'food_database',
    'food_edit', 'food_edit_new', 'food_define_redirect', 'food_delete',
    'food_types', 'food_types_create', 'food_types_edit', 'food_types_delete',
    # Weekly goals
    'goals_add', 'goals_update', 'goals_delete',
    # Nicotine counter (capability-gated inside each route)
    'nicotine_bump_route', 'nicotine_undo_route', 'nicotine_week',
    # Body weight + shared history/session views + weight API
    'body_weight_log', 'api_weight_history',
    'sessions', 'session_detail', 'session_log', 'session_finish',
    'session_delete', 'add_set', 'lift_edit',
}

# Routes CURRENTLY blocked for the ladder engine (profiles 2/3) today — via inline
# (2,3)/!=1 guards or the legacy _GAYATHRI_BLOCKED deny-list. These become the
# scheme engine's exclusive routes. (Only names that are real endpoints are kept;
# the legacy deny-list also contained stale names — progression*/exercise_delete —
# that are no longer routes, so they are intentionally dropped.)
_SCHEME_ROUTES = {
    'train', 'train_past', 'analytics', 'exercises', 'session_new',
    'exercise_db', 'command_centre',
}

# Routes CURRENTLY exclusive to the ladder engine (inline `not in (2,3)` guard).
_LADDER_ROUTES = {
    'missions', 'missions_clear',
    'workout_quick_set', 'workout_quick_set_delete', 'workout_log_new',
    'workout_ladder_advance', 'workout_tally_ack', 'workout_log',
    'workout_custom_log', 'workout_session_start', 'workout_session',
}

# Bottom-nav tab-sets — encoded verbatim from the pre-convergence base.html so the
# rendered nav is byte-for-byte identical. `active` is a Jinja expression string
# evaluated in base.html against `request`.
_SCHEME_NAV = [
    {'href': '/',          'icon': '⌂', 'label': 'Today',
     'active': "request.path == '/'"},
    {'href': '/train',     'icon': '◉', 'label': 'Train',
     'active': "request.path.startswith('/train') or request.path == '/exercise-db' or request.path.startswith('/sessions') or request.path.startswith('/swim') or request.path.startswith('/pilates')"},
    {'href': '/food',      'icon': '◈', 'label': 'Food',
     'active': "request.path.startswith('/food')"},
    {'href': '/analytics', 'icon': '▲', 'label': 'Stats',
     'active': "request.path.startswith('/analytics') or request.path.startswith('/progression')"},
]
_LADDER_NAV = [
    {'href': '/',                'icon': '⌂', 'label': 'Today',
     'active': "request.path == '/'"},
    {'href': '/workout/log/new', 'icon': '◉', 'label': 'Train',
     'active': "request.path.startswith('/workout/log')"},
    {'href': '/food',            'icon': '◈', 'label': 'Food',
     'active': "request.path.startswith('/food')"},
    {'href': '/sessions',        'icon': '▤', 'label': 'History',
     'active': "request.path.startswith('/sessions') or (request.path.startswith('/session/') and not request.path.startswith('/session/new'))"},
]

ENGINES = {
    'scheme': {
        'key': 'scheme',
        'label': 'Scheme / progression',
        'home_partial': 'engines/_scheme_home.html',  # wired in Stage B
        'nav_items': _SCHEME_NAV,
        'routes': _SCHEME_ROUTES,
        # scheme also owns the swim/pilates blueprints
        'blueprint_prefixes': ('swim.', 'pilates.'),
    },
    'ladder': {
        'key': 'ladder',
        'label': 'Bodyweight ladder',
        'home_partial': 'engines/_ladder_home.html',  # wired in Stage B
        'nav_items': _LADDER_NAV,
        'routes': _LADDER_ROUTES,
        'blueprint_prefixes': (),
    },
}


def get_engine_descriptor(engine_key):
    """Return the capability descriptor for an engine key, falling back to scheme."""
    return ENGINES.get(engine_key, ENGINES['scheme'])


def _active_engine_key():
    """Engine key for the active profile (session), via the DB column — no id literal."""
    return get_workout_engine(_profile_id())


def endpoint_allowed_for_engine(endpoint, engine_key):
    """Stage C guard helper. True iff `endpoint` is reachable for `engine_key`.

    Shared endpoints are always allowed. An engine's own routes are allowed. A
    route that belongs to a DIFFERENT engine (or a blueprint owned by another
    engine) is denied. Endpoints unknown to every engine's route-set are treated
    as shared/non-workout and allowed (they carry their own guards if needed).
    """
    if not endpoint:
        return True
    if endpoint in SHARED_ENDPOINTS:
        return True
    desc = get_engine_descriptor(engine_key)
    # Blueprint endpoints (e.g. 'swim.index') — allow only if this engine owns the prefix.
    for other_key, other in ENGINES.items():
        for pfx in other.get('blueprint_prefixes', ()):
            if endpoint.startswith(pfx):
                return pfx in desc.get('blueprint_prefixes', ())
    if endpoint in desc['routes']:
        return True
    # If some OTHER engine claims this endpoint, deny; otherwise it's not an
    # engine-specific route at all → allow (shared/global).
    for other_key, other in ENGINES.items():
        if other_key != engine_key and endpoint in other['routes']:
            return False
    return True


def _nav_items_with_active(descriptor):
    """Return the engine's nav_items with a server-computed boolean `active`,
    evaluated from each item's `active` expression against the current request.path.
    Evaluating here (not in-template) keeps base.html a simple loop and avoids
    executing expression strings in Jinja."""
    try:
        path = request.path
    except Exception:
        path = '/'
    items = []
    for it in descriptor['nav_items']:
        expr = it.get('active', 'False')
        try:
            is_active = bool(eval(expr, {'__builtins__': {}}, {'request': request}))
        except Exception:
            is_active = False
        items.append({'href': it['href'], 'icon': it['icon'],
                      'label': it['label'], 'active': is_active})
    return items


@app.context_processor
def inject_engine():
    """Expose the active engine descriptor (+ nav with computed active state) and the
    profile capability set to every template. Drives the capability-based bottom-nav
    and per-profile panels. Safe no-op when no profile is selected."""
    pid = session.get('profile_id')
    if not pid:
        return {'current_engine': None, 'current_nav': [], 'profile_caps': set()}
    desc = get_engine_descriptor(get_workout_engine(pid))
    return {
        'current_engine': desc,
        'current_nav': _nav_items_with_active(desc),
        'profile_caps': get_profile_capabilities(pid),
    }
# Gayathri trains at home with no equipment. Every exercise is bodyweight and
# chosen for a 60-year-old building foundational strength. Routines are retired
# in favour of the all-day tap-to-log flow, so _GAYATHRI_ROUTINES is empty (kept
# for the legacy routine routes, which now simply no-op).
_GAYATHRI_ROUTINES = {}

_GAYATHRI_CARDIO = []  # legacy static list — cardio is now a proper group panel

# Human-baseline + benchmark-ladder model. Each ladder has a baseline movement
# (something any regular adult should manage) gated behind one or more easier
# "benchmark" regressions that must be cleared in order (easiest first) before
# the baseline unlocks for logging. Standalone exercises have no ladder — always
# loggable, never locked.
_GAYATHRI_LADDERS = [
    {'key': 'push_pushups', 'category': 'Push',
     'baseline': {'name': 'Pushups', 'timed': False},
     'benchmarks': [
         {'name': 'Wall Pushups',   'timed': False},
         {'name': 'Drawer Pushups', 'timed': False},
         {'name': 'Chair Dips',     'timed': False},
         {'name': 'Knee Pushups',   'timed': False},
     ],
     'initial_cleared': 1},
    {'key': 'pull_deadhang', 'category': 'Pull',
     'baseline': {'name': 'Dead Hang', 'timed': True},
     'benchmarks': [
         {'name': 'Scapula Presses', 'timed': False},
         {'name': 'Supermans',       'timed': False},
     ],
     'initial_cleared': 0},
    {'key': 'legs_squat', 'category': 'Legs',
     'baseline': {'name': 'Squat', 'timed': False},
     'benchmarks': [
         {'name': 'Sit-and-Stands', 'timed': False},
         {'name': 'Box Squats',     'timed': False},
     ],
     'initial_cleared': 0},
    {'key': 'legs_jump', 'category': 'Legs',
     'baseline': {'name': 'Jump', 'timed': False},
     'benchmarks': [
         {'name': 'Calf Raises',           'timed': False},
         {'name': '30s Calf Stretch',      'timed': True},
         {'name': 'Elevated Calf Raises',  'timed': False},
     ],
     'initial_cleared': 0},
    {'key': 'stability_situp', 'category': 'Stability',
     'baseline': {'name': 'Sit-Up', 'timed': False},
     'benchmarks': [
         {'name': 'Deadbugs', 'timed': False},
     ],
     'initial_cleared': 0},
]

# name, category, timed(bool). No ladder — always loggable.
_GAYATHRI_STANDALONE = [
    {'category': 'Stability', 'name': '10x Stepdown', 'timed': False, 'step': 10,
     'desc': 'Variations: front, side, backwards'},
    {'category': 'Mobility', 'name': '1min Squat Hold',          'timed': True,  'step': 60},
    {'category': 'Mobility', 'name': '30s Stand on One Foot',    'timed': True,  'step': 30},
    {'category': 'Mobility', 'name': '10x Beanbag Throws',       'timed': False, 'step': 10},
    {'category': 'Mobility', 'name': '10x Floor Angels',         'timed': False, 'step': 10},
    {'category': 'Mobility', 'name': '10x Neck Rolls',           'timed': False, 'step': 10},
    {'category': 'Mobility', 'name': '30s Hip Flexor Stretch',   'timed': True,  'step': 30},
    {'category': 'Cardio', 'name': '1KM Walk', 'timed': False, 'step': 1,
     'desc': '1 lap around the neighbourhood. 10 minutes'},
    {'category': 'Cardio', 'name': 'YouTube Routine #1', 'timed': False, 'step': 1,
     'desc': 'Follow-along cardio video'},
]

# Missions: milestone movements Gayathri works up to, one stage at a time.
_GAYATHRI_MISSIONS = [
    {'key': 'first_pushup', 'title': 'First Push-up', 'icon': '💪',
     'blurb': 'Build up to a single full push-up.',
     'stages': [{'label': 'Wall Push-up', 'target': '5 reps'},
                {'label': 'Incline Push-up', 'target': '5 reps'},
                {'label': 'Knee Push-up', 'target': '3 reps'},
                {'label': 'Full Push-up', 'target': '1 rep', 'goal': True}]},
    {'key': 'first_squat', 'title': 'First Squat', 'icon': '🦵',
     'blurb': 'Work toward a full bodyweight squat.',
     'stages': [{'label': 'Sit-to-Stand', 'target': '5 reps'},
                {'label': 'Chair Squat', 'target': '5 reps'},
                {'label': 'Half Squat', 'target': '5 reps'},
                {'label': 'Bodyweight Squat', 'target': '1 rep', 'goal': True}]},
    {'key': 'first_starjump', 'title': 'First Star Jump', 'icon': '⭐',
     'blurb': 'Build the power and balance for a star jump.',
     'stages': [{'label': 'Step-Touch', 'target': '10 reps'},
                {'label': 'Heel Raises', 'target': '10 reps'},
                {'label': 'Half Jump', 'target': '3 reps'},
                {'label': 'Star Jump', 'target': '1 rep', 'goal': True}]},
]

def _gayathri_missions_map():
    return {m['key']: m for m in _GAYATHRI_MISSIONS}


def _gayathri_missions_with_progress(profile_id):
    """Return the mission list annotated with cleared-stage count + done flag."""
    prog = get_mission_progress(profile_id)
    out = []
    for m in _GAYATHRI_MISSIONS:
        cleared = prog.get(m['key'], 0)
        total = len(m['stages'])
        out.append({**m, 'cleared': cleared, 'total': total, 'done': cleared >= total})
    return out


@app.route('/missions')
def missions():
    return render_template('missions.html',
                           missions=_gayathri_missions_with_progress(_profile_id()))


@app.route('/missions/clear', methods=['POST'])
def missions_clear():
    data = request.get_json(silent=True) or {}
    key = str(data.get('key', '')).strip()
    stage = _safe_int(data.get('stage'), -1)
    mission = _gayathri_missions_map().get(key)
    if not mission or stage < 0 or stage >= len(mission['stages']):
        return {'error': 'bad_request'}, 400
    cleared = clear_mission_stage(_profile_id(), key, stage)
    total = len(mission['stages'])
    return {'key': key, 'cleared': cleared, 'total': total, 'done': cleared >= total}
_CSRF_EXEMPT = {
    None,
    'static',
    'service_worker',
    'profiles',
    'profiles_select'}

def require_profile():
    if request.endpoint in _CSRF_EXEMPT:
        return None
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        token = session.get('csrf_token')
        if token:
            submitted = request.headers.get('X-CSRF-Token') or request.form.get('_csrf')
            if not submitted or not _secrets.compare_digest(token, submitted):
                abort(403)
    if 'profile_id' not in session:
        return redirect(url_for('profiles'))
    # Capability-driven access: consult the active engine's route allow-list instead
    # of a hardcoded profile-id deny-list. Engine identity comes from the DB column.
    ep = request.endpoint or ''
    engine_key = get_workout_engine(session['profile_id'])
    if not endpoint_allowed_for_engine(ep, engine_key):
        # API/mutating routes expect a JSON 403; page GETs get a friendly redirect.
        if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            return ({'error': 'not_allowed'}, 403)
        return redirect(url_for('food'))
    return None

app.before_request(require_profile)


@app.after_request
def _mark_ours(resp):
    # The service worker keeps only responses carrying this, so a tunnel's
    # interstitial (ngrok's browser warning) or a proxy error is never kept.
    resp.headers['X-Gymtracker'] = '1'
    return resp


@app.route('/sw.js')
def service_worker():
    """Served from the root so it may control /train (scope '/'). D54."""
    from flask import send_from_directory
    resp = send_from_directory(_os.path.join(app.static_folder, 'js'), 'sw.js', mimetype='application/javascript')
    resp.headers['Service-Worker-Allowed'] = '/'
    resp.headers['Cache-Control'] = 'no-cache'
    return resp

def get_activity_calendar():
    '''Return {date_iso: [type, ...]} for the past ~54 weeks.'''
    db = get_db()
    rows = db.execute("SELECT date, type FROM sessions WHERE date >= date('now','-371 days') AND profile_id = ? ORDER BY date", (_profile_id(),)).fetchall()
    db.close()
    cal = { }
    for r in rows:
        d = r['date']
        if d not in cal:
            cal[d] = []
        if r['type'] not in cal[d]:
            cal[d].append(r['type'])
    return cal


@app.route('/profiles')
def profiles():
    return render_template('profiles.html', profiles=get_profiles(), crew=get_crew_status())


@app.route('/profiles/select', methods=[ 'POST'])
def profiles_select():
    pid_str = request.form.get('profile_id', '').strip()
    if not pid_str.isdigit():
        return redirect(url_for('profiles'))
    pid = int(pid_str)
    db = get_db()
    row = db.execute('SELECT id FROM profiles WHERE id=?', (pid,)).fetchone()
    db.close()
    if not row:
        return redirect(url_for('profiles'))
    session['profile_id'] = pid
    return redirect(url_for('dashboard'))


# ── Home redesign: weekly rings / board metrics ──────────────────────────────
# Adherence "on-target" bands (tunable): a day counts toward calorie adherence
# when logged calories are 80–110% of goal; toward protein adherence when
# logged protein is ≥ 80% of goal. Streak = consecutive days (back from today)
# with a gym session.
_ADH_CAL_LO, _ADH_CAL_HI = 0.80, 1.10
_ADH_PROT_LO = 0.80


# D72: the gym streak counts SESSIONS, not calendar days. A 48 h cycle never
# asks for back-to-back days, so "consecutive days" read 0 for a lifter who
# never missed a cycle. A run survives up to STREAK_MAX_GAP days between
# training days (two rest days: a group trained on day 0 is due on day 2 and
# picked up on day 3 at the latest).
STREAK_MAX_GAP = 3
PACE_WEEKS = 4


def cycle_streak(days_desc, today, max_gap=None):  # STRETCH-B2
    """{sessions, alive, last, keep_by} from training days (ISO, newest first).

    sessions: training days in the current run (each within max_gap days of the
    next). alive: the run can still continue (today is within max_gap of the
    last session). keep_by: the last day a session keeps it alive."""
    max_gap = STREAK_MAX_GAP if max_gap is None else max_gap
    ds = sorted({date_type.fromisoformat(d) for d in days_desc if d and date_type.fromisoformat(d) <= today},
                reverse=True)
    if not ds or (today - ds[0]).days > max_gap:
        return {'sessions': 0, 'alive': False, 'last': ds[0].isoformat() if ds else None, 'keep_by': None}
    n = 1
    for a, b in zip(ds, ds[1:]):
        if (a - b).days > max_gap:
            break
        n += 1
    return {'sessions': n, 'alive': True, 'last': ds[0].isoformat(),
            'keep_by': (ds[0] + timedelta(days=max_gap)).isoformat()}


def gym_pace(days_desc, monday, weeks=None):  # STRETCH-B2
    """Average training days per week over the `weeks` full weeks before
    `monday`, or None when none of them has a session (no history to go on)."""
    weeks = PACE_WEEKS if weeks is None else weeks
    start = monday - timedelta(days=7 * weeks)
    n = sum(1 for d in set(days_desc) if d and start <= date_type.fromisoformat(d) < monday)
    return round(n / weeks, 2) if n else None


def gym_target(days_desc, monday, goals=None):
    """D72: the Weekly summary's gym target. The 48 h cycle has no fixed weekly
    count, and workout_target was never set by any screen (it is the column
    default), so the target is your own recent pace: the 4-week average rounded,
    2..7. No history -> workout_target."""
    pace = gym_pace(days_desc, monday)
    if pace is None:
        return int((goals or {}).get('workout_target') or 5), None
    return max(2, min(7, int(round(pace + 1e-9)))), pace


def rel_day(iso, today):
    """'Today' / 'Yesterday' / weekday (within the week) / 'Mon 14 Dec'."""
    try:
        d = date_type.fromisoformat(str(iso)[:10])
    except ValueError:
        return str(iso)
    k = (today - d).days
    if k == 0:
        return 'Today'
    if k == 1:
        return 'Yesterday'
    if 1 < k < 7:
        return d.strftime('%A')
    return '%s %d %s' % (d.strftime('%a'), d.day, d.strftime('%b'))


def weight_trend(history, today):
    """D72: the header weight's context: the latest weight on or before `today`,
    its change against the latest weight at least 7 days older (span_d says how
    far back that really was; None once either end is stale), and up to 14
    days of points for a sparkline."""
    pts = []
    for r in history or []:
        try:
            d, w = date_type.fromisoformat(str(r['date'])[:10]), float(r['weight_kg'])
        except (KeyError, TypeError, ValueError):
            continue
        if d <= today and w > 0:
            pts.append((d, w))
    if not pts:
        return None
    pts.sort()
    last_d, last_w = pts[-1]
    older = [p for p in pts if p[0] <= last_d - timedelta(days=7)]
    ref = older[-1] if older else None
    recent = [p for p in pts if p[0] > last_d - timedelta(days=14)]
    spark = None
    if len(recent) >= 3:
        W, H = 34.0, 14.0
        t0, t1 = recent[0][0], recent[-1][0]
        lo, hi = min(w for _, w in recent), max(w for _, w in recent)
        rng, days = (hi - lo) or 1.0, ((t1 - t0).days or 1)
        spark = ' '.join('%.1f,%.1f' % ((d - t0).days / days * W, 1 + (hi - w) / rng * (H - 2)) for d, w in recent)
    # A change is only worth showing while it is current: the last weigh-in in
    # the past 14 days, compared with one no more than 31 days before it.
    fresh = (today - last_d).days <= 14 and ref is not None and (last_d - ref[0]).days <= 31
    return {'last': round(last_w, 1), 'last_date': last_d.isoformat(), 'when': rel_day(last_d.isoformat(), today),
            'delta': round(last_w - ref[1], 1) if fresh else None,
            'span_d': (last_d - ref[0]).days if ref else None, 'spark': spark}


def _home_week_metrics(profile_id, today, monday, goals, week_days, gym_days=None):
    """Compute {workouts, adherence, streak} for the home hero rings + board.

    Opens its own short-lived DB connection (callers may have already closed
    theirs). `week_days` is the already-built 7-day list; workouts_done is
    counted from its `active` flags so gym-day logic stays in one place.
    gym_days: training days from the modern gym tables (scheme engine); the
    streak then counts sessions (D72) instead of legacy consecutive days.
    """
    workouts_done = sum(1 for d in week_days if d.get('active'))
    target = int((goals or {}).get('workout_target') or 5)
    workouts = {'done': workouts_done, 'target': target}

    cal_goal = (goals or {}).get('calories') or 0
    prot_goal = (goals or {}).get('protein_g') or 0

    db = get_db()
    # Per-day calorie/protein totals for the current week (Mon → today).
    rows = db.execute(
        'SELECT date, COALESCE(SUM(calories),0) AS cal, COALESCE(SUM(protein_g),0) AS prot '
        'FROM food_log WHERE date BETWEEN ? AND ? AND profile_id=? GROUP BY date',
        (monday.isoformat(), today.isoformat(), profile_id)).fetchall()
    by_day = {r['date']: r for r in rows}

    days_elapsed = (today - monday).days + 1  # 1..7
    cal_hits = prot_hits = 0
    for i in range(days_elapsed):
        d = (monday + timedelta(days=i)).isoformat()
        r = by_day.get(d)
        day_cal = (r['cal'] if r else 0) or 0
        day_prot = (r['prot'] if r else 0) or 0
        if cal_goal > 0 and _ADH_CAL_LO * cal_goal <= day_cal <= _ADH_CAL_HI * cal_goal:
            cal_hits += 1
        if prot_goal > 0 and day_prot >= _ADH_PROT_LO * prot_goal:
            prot_hits += 1

    cal_pct = round(cal_hits / days_elapsed * 100) if (days_elapsed and cal_goal > 0) else None
    prot_pct = round(prot_hits / days_elapsed * 100) if (days_elapsed and prot_goal > 0) else None
    adherence = {'cal_pct': cal_pct, 'prot_pct': prot_pct,
                 'cal_days': cal_hits, 'prot_days': prot_hits, 'days_elapsed': days_elapsed}

    if gym_days is not None:
        # STRETCH-MODULE (S19): a qualifying stretch day keeps the gym streak alive.
        _sdays = []
        try:
            from . import stretch_db as _sdb
            if has_capability(profile_id, 'stretch'):
                _sdays = list(_sdb.stretch_days(profile_id, (today - timedelta(days=400)).isoformat(),
                                                today.isoformat(), streak_only=True).keys())
        except Exception:
            _sdays = []
        _all_days = list(gym_days) + _sdays
        streak = cycle_streak(_all_days, today)
        streak['days'] = streak['sessions']
        streak['today'] = today.isoformat() in set(_all_days)
    else:
        # Legacy (ladder) profiles: consecutive days with a gym session, back from today.
        gym_rows = db.execute(
            "SELECT DISTINCT date FROM sessions WHERE profile_id=? AND type='gym' ORDER BY date DESC LIMIT 400",
            (profile_id,)).fetchall()
        gym_dates = {r['date'] for r in gym_rows}
        try:  # STRETCH-MODULE (S19, ladder)
            from . import stretch_db as _sdb
            if has_capability(profile_id, 'stretch'):
                gym_dates |= set(_sdb.stretch_days(profile_id, (today - timedelta(days=400)).isoformat(),
                                                   today.isoformat(), streak_only=True).keys())
        except Exception:
            pass
        streak_days = 0
        cur = today
        while cur.isoformat() in gym_dates:
            streak_days += 1
            cur = cur - timedelta(days=1)
        streak = {'days': streak_days}
    db.close()

    return workouts, adherence, streak


# ── Scheme accumulation visualisation ────────────────────────────────────
# Read-only panel on the home screen: how many times each (scheme rung, weight)
# pair has been PASSED for an exercise, in three client-side views sharing one
# server-seeded blob (templates/_scheme_accumulation.html).
#
# REWIRED to the GYM schema. It used to read exercise_attempts / exercises /
# schemes / progression — the legacy tables — whose newest row is 2026-07-12,
# and nothing has written to them since the Train rewrite. Every set logged on
# /train goes to gym_progression, so the panel was showing a frozen snapshot of
# pre-July training.
#
# The gym schema has no `result` column and no scheme ladder, so both are
# derived:
#   * A PASS is the full prescription on one training day: at least S sets of
#     at least R reps at weight W is one pass of rung SxR at W. A day of
#     5, 5, 4 does NOT pass 3x5 — that distinction is the whole point of a
#     double-progression ladder.
#   * The ladder is database.TIER_BOUNDS, sets as the outer loop and reps as
#     the inner, matching _generate_schemes()'s enumeration so a rung means the
#     same thing as in the legacy ladder. Only tiers 1-3 qualify: tier 4 is Fa
#     Jin (explosive, not laddered) and tier 5 is cardio (no weight axis).
#
# By default the current training day is excluded (get_weight_rep_day_groups'
# before_today), so the panel never shifts under you mid-session. Feature 02b
# (HANDOFF §5.2) flips that once today's session is FINISHED:
# build_scheme_home_context passes include_today=is_today_session_finished(), so a
# finished today counts on the home panel — _build_scheme_viz still only ever
# counts days that are done.
SCHEME_VIZ_THRESHOLD = 5   # legacy default; per-tier mastery now comes from accumulation.mastery_for (D40)


def _gym_tier_ladder(tier, scheme=None):
    """The ordered rungs of a gym tier as (sets, reps), in VOLUME order (D19):
    total reps ascending, ties to fewer sets. Single source: accumulation.rungs
    (scheme = an exercise's own override, D70)."""
    from .accumulation import rungs
    return rungs(tier, 'weight_reps', scheme)


def _scheme_pass_counts(rows):
    """Aggregate weight-rep day groups into per-exercise pass counts.

    Returns {exid: {'name','tier','days','last_day','pass_counts'}} where
    pass_counts maps (col_index, weight) -> how many days passed that rung at that
    weight, and 'days' maps (day, weight) -> {reps: n_sets} so callers can derive
    the "you are here" position. Extracted from _build_scheme_viz (HANDOFF §5.2)
    so the finish-recap delta can run two row-sets through identical pass logic.
    A PASS is the full prescription on one training day: >=S sets of >=R reps at
    weight W (see the module header + PLAN-scheme-accumulation-gym).
    """
    from .accumulation import day_passes, scheme_of
    per_ex = {}
    for r in rows:
        ex = per_ex.setdefault(r['exercise_id'], {
            'name': r['name'], 'tier': r['tier'], 'days': {}, 'last_day': None,
            'scheme': scheme_of({'tier': r['tier'], 'tracking_type': 'weight_reps',
                                 'engagement': r.get('engagement')})})
        bucket = ex['days'].setdefault((r['day'], r['weight_kg']), {})
        bucket[r['reps']] = bucket.get(r['reps'], 0) + int(r['n_sets'] or 0)
        if ex['last_day'] is None or r['day'] > ex['last_day']:
            ex['last_day'] = r['day']

    # The same day_passes the Train card and history() use, so the home grid
    # gets the D64 two-set credit and an exercise's own ladder (D70) too.
    for exid, ex in per_ex.items():
        ex['ladder'] = _gym_tier_ladder(ex['tier'], ex['scheme'])
        pass_counts = {}          # (col_index, weight) -> passes
        for (day, weight), rep_counts in ex['days'].items():
            values = [reps_ for reps_, n in rep_counts.items() for _ in range(n)]
            for ci, ok in enumerate(day_passes(ex['tier'], 'weight_reps', values, ex['scheme'])):
                if ok:
                    key = (ci, weight)
                    pass_counts[key] = pass_counts.get(key, 0) + 1
        ex['pass_counts'] = pass_counts
    return per_ex


def _build_scheme_viz(threshold=None, include_today=False):
    """Build the accumulation seed from gym_progression.

    Returns {'exercises': [id-as-str...], 'data': {id: {...}}} in the shape
    templates/_scheme_accumulation.html expects, ordered by total passes desc.
    An exercise with no passes is omitted so the panel stays quiet rather than
    rendering a wall of empty grids.

    include_today (HANDOFF §5.2) is forwarded to get_weight_rep_day_groups as
    before_today=not include_today: the home panel counts today only once its
    session is finished (Feature 02b). The pass logic is unchanged — it is shared
    with the finish recap through _scheme_pass_counts.
    """
    from .accumulation import mastery_for
    _T = (lambda tier: max(1, int(threshold))) if threshold is not None else mastery_for
    rows = get_weight_rep_day_groups(max_tier=3, before_today=not include_today)
    per_ex = _scheme_pass_counts(rows)

    data, totals = {}, {}
    for exid, ex in per_ex.items():
        ladder = ex['ladder']
        if not ladder:
            continue
        T = _T(ex['tier'])

        pass_counts = ex['pass_counts']   # (col_index, weight) -> passes
        if not pass_counts:
            continue

        # "You are here": the heaviest weight of the most recent finished day,
        # and the highest rung passed at it. There is no gym equivalent of the
        # legacy `progression` table, so position is derived, not stored.
        cur_w, cur_col = None, None
        if ex['last_day']:
            at_last = [w for (d, w) in ex['days'] if d == ex['last_day']]
            if at_last:
                cur_w = max(at_last)
                cols_at = [ci for (ci, w) in pass_counts if w == cur_w]
                cur_col = max(cols_at) if cols_at else None

        extra = {cur_w} if cur_w is not None else set()
        weights = sorted({w for (_ci, w) in pass_counts} | extra)
        widx = {w: i for i, w in enumerate(weights)}
        passes = {'%d,%d' % (ci, widx[w]): n for (ci, w), n in pass_counts.items()}

        totals[exid] = sum(pass_counts.values())
        data[str(exid)] = {
            'exercise_id': exid,
            'name': ex['name'],
            'tier': ex['tier'],
            'cols': [{'label': '%d\u00d7%d' % (sets_, reps_)} for sets_, reps_ in ladder],
            'weights': [{'kg': w, 'label': '%.1f kg' % w} for w in weights],
            'passes': passes,
            'current': {'weight_kg': cur_w, 'col': cur_col},
            'T': T,
            'last_day': ex['last_day'],
        }

    order = sorted(totals, key=lambda e: (-totals[e], data[str(e)]['name']))
    return {'exercises': [str(e) for e in order], 'data': data}


def close_to_mastery(viz, today, limit=5, groups=None):
    """D72: the exercises nearest to mastering a rung at their current weight,
    from the accumulation seed (_build_scheme_viz). The target rung is the one
    the Train card suggests (exercise_track): the highest rung passed at that
    weight, or the next one once it is mastered. Only rungs already started
    (>= 1 pass) count; fewest passes to go first, then most recently trained.
    groups: {exercise_id: muscle_group} for the colour dot."""
    out = []
    for key in (viz or {}).get('exercises') or []:
        d = viz['data'][key]
        cur = (d.get('current') or {}).get('weight_kg')
        if cur is None:
            continue
        wi = next((i for i, w in enumerate(d['weights']) if w['kg'] == cur), None)
        if wi is None:
            continue
        T, cols = d['T'], d['cols']
        n = [d['passes'].get('%d,%d' % (ci, wi), 0) for ci in range(len(cols))]
        hi = max([i for i, x in enumerate(n) if x > 0], default=-1)
        if hi < 0:
            continue
        sug = hi if n[hi] < T else next((i for i in range(hi + 1, len(cols)) if n[i] < T), None)
        if sug is None or n[sug] < 1:
            continue
        ladder = [('done' if x >= T else 'now' if i == sug else 'part' if x > 0 else 'off') for i, x in enumerate(n)]
        out.append({'id': d['exercise_id'], 'name': d['name'], 'tier': d['tier'],
                    'group': (groups or {}).get(d['exercise_id']),
                    'rung': cols[sug]['label'], 'weight': cur, 'have': n[sug], 'T': T, 'togo': T - n[sug],
                    'ladder': ladder, 'mastered': sum(1 for x in n if x >= T), 'rungs': len(cols),
                    'last_day': d.get('last_day'),
                    'when': rel_day(d['last_day'], today) if d.get('last_day') else None})
    out.sort(key=lambda x: (x['togo'], -(date_type.fromisoformat(x['last_day']).toordinal() if x['last_day'] else 0), x['name']))
    return out[:limit]


def _home_rows(rows, today, today_finished):
    """The day-rows that count on the home accumulation panel (HANDOFF §5.2).

    Every finished day counts: day < today always, plus today itself once its
    session is finished (Feature 02b). `rows` must come from
    get_weight_rep_day_groups(before_today=False) so today is present to filter.
    `today` is the training-day string from training_today()."""
    return [r for r in rows
            if r['day'] < today or (r['day'] == today and today_finished)]


def _scheme_delta(live, day=None, threshold=None):
    """Passes a day's session banked, for the finish recap (HANDOFF §5.2).

    Diffs the home-panel pass counts WITHOUT day D against WITH day D, for any
    training day D (D = day or today). Returns one item per (exercise, weight)
    whose pass count rose: before/after per rung, the rungs that crossed T
    ('mastered'), total passes gained (incl. overflow past T), and that day's reps
    at that weight from live['sets']. Items follow first appearance in
    live['sets'], then weight descending. The day boundary is training_today()/
    TODAY_SQL only (REVIEW §1.1); an unfinished today never leaks into base or
    after when D is a past day, because _home_rows gates today on its finished
    state.
    """
    from .accumulation import mastery_for
    _T = (lambda tier: max(1, int(threshold))) if threshold is not None else mastery_for
    today = training_today()
    D = day or today
    all_rows = get_weight_rep_day_groups(before_today=False)
    base = [r for r in _home_rows(all_rows, today, is_today_session_finished())
            if r['day'] != D]
    day_rows = [r for r in all_rows if r['day'] == D]
    before = _scheme_pass_counts(base)
    after = _scheme_pass_counts(base + day_rows)

    # live['sets'] is the authoritative order of what happened on D.
    sets = live.get('sets') or []
    ex_order = []
    for s in sets:
        exid = s.get('exercise_id')
        if exid not in ex_order:
            ex_order.append(exid)

    items, seen = [], set()
    for exid in ex_order:
        aex = after.get(exid)
        if not aex:
            continue
        ladder = aex['ladder']
        if not ladder:
            continue
        T = _T(aex['tier'])
        bpc = (before.get(exid) or {}).get('pass_counts', {}) if before.get(exid) else {}
        apc = aex['pass_counts']
        # weights where some rung's pass count rose on D, heaviest first.
        weights = sorted({w for (ci, w) in apc if apc[(ci, w)] > bpc.get((ci, w), 0)},
                         reverse=True)
        for w in weights:
            key = (exid, w)
            if key in seen:
                continue
            seen.add(key)
            cols, gained, mastered = [], 0, []
            for ci, (s_, r_) in enumerate(ladder):
                b = bpc.get((ci, w), 0)
                a = apc.get((ci, w), 0)
                gained += a - b
                lbl = '%d\u00d7%d' % (s_, r_)
                cols.append({'label': lbl, 'before': b, 'after': a})
                if b < T <= a:
                    mastered.append(lbl)
            day_reps = [s['reps'] for s in sets
                        if s.get('exercise_id') == exid
                        and s.get('weight_kg') == w
                        and s.get('tracking_type') == 'weight_reps'
                        and s.get('reps')]
            items.append({
                'exercise_id': exid,
                'name': aex['name'],
                'tier': aex['tier'],
                'T': T,
                'weight_kg': w,
                'weight_label': ('%.1f kg' % w) if (w % 1) else ('%d kg' % int(w)),
                'day_reps': day_reps,
                'cols': cols,
                'gained': gained,
                'mastered': mastered,
            })
    return items



# ── Home v2 (docs/PLAN-home-redesign-v2.md) ───────────────────────────────
# Status vocabulary for the This-week grid: hit · par (partial/over) · mis · rest · up.
HOME_CAL_HIT_BAND = 0.10      # within ±10% of goal = hit (locked 2026-11-23)
HOME_CAL_PARTIAL_BAND = 0.25  # 10–25% off = partial; >25% off = missed
HOME_PROT_PARTIAL = 0.70      # protein: >=100% hit, 70–99% partial, <70% missed


def home_cal_status(cal, goal):
    if not goal or goal <= 0:
        return 'rest'
    if not cal:
        return 'mis'
    off = abs(cal - goal) / goal
    if off <= HOME_CAL_HIT_BAND:
        return 'hit'
    return 'par' if off <= HOME_CAL_PARTIAL_BAND else 'mis'


def home_prot_status(prot, goal):
    if not goal or goal <= 0:
        return 'rest'
    r = (prot or 0) / goal
    if r >= 1:
        return 'hit'
    return 'par' if r >= HOME_PROT_PARTIAL else 'mis'


def _home_v2_week(pid, today, monday, goals, week_days, weekly_goals, streak, gym, target=None, pace=None):
    """This-week grid + Weekly summary for home v2.

    Past days are scored; today is scored only once it is a hit (otherwise it is
    still in progress → 'up'); future days are 'up'. Training rows exist only when
    `gym` (the profile holds gym_panels). target / pace: the gym row's target and
    the 4-week pace it came from (D72); None -> workout_target."""
    sunday = monday + timedelta(days=6)
    db = get_db()
    rows = db.execute(
        'SELECT date, COALESCE(SUM(calories),0) AS cal, COALESCE(SUM(protein_g),0) AS prot '
        'FROM food_log WHERE date BETWEEN ? AND ? AND profile_id=? GROUP BY date',
        (monday.isoformat(), sunday.isoformat(), pid)).fetchall()
    db.close()
    by_day = {r['date']: r for r in rows}
    cal_goal = (goals or {}).get('calories') or 0
    prot_goal = (goals or {}).get('protein_g') or 0

    grid, cal_hits, prot_hits, gym_done, mt_done = [], 0, 0, 0, 0
    days_scored = 0
    for wd in week_days:
        d = date_type.fromisoformat(wd['date'])
        r = by_day.get(wd['date'])
        cal = (r['cal'] if r else 0) or 0
        prot = (r['prot'] if r else 0) or 0
        acts = wd.get('activities') or []
        cs, ps = home_cal_status(cal, cal_goal), home_prot_status(prot, prot_goal)
        if d > today:
            cs = ps = 'up'
        elif d == today:
            cs = cs if cs == 'hit' else 'up'
            ps = ps if ps == 'hit' else 'up'
        if d <= today:
            days_scored += 1
            cal_hits += cs == 'hit'
            prot_hits += ps == 'hit'
        trained = bool([x for x in acts if x != 'recovery'])
        if 'gym' in acts:
            gym_done += 1
        if 'muay_thai' in acts:
            mt_done += 1
        if d > today:
            ts = 'up'
        elif trained:
            ts = 'hit'
        else:
            ts = 'up' if d == today else 'rest'
        cell = {'date': wd['date'], 'day_short': wd['day_short'], 'day_num': wd['day_num'],
                'is_today': d == today, 'cal': cs, 'prot': ps, 'acts': acts}
        cell['stretch'] = wd.get('stretch')  # STRETCH-MODULE grid
        if gym:
            cell['train'] = ts
        grid.append(cell)

    summary = []
    if gym:
        if target is None:
            target = int((goals or {}).get('workout_target') or 5)
        summary.append({'key': 'gym', 'icon': 'fitness_center', 'label': 'Gym', 'done': gym_done, 'planned': target,
                        'sub': ('your %s/wk pace' % ('%g' % round(pace, 1))) if pace else None})
        summary.append({'key': 'muay_thai', 'icon': 'sports_mma', 'label': 'Muay Thai', 'done': mt_done, 'planned': None})
    summary.append({'key': 'cal', 'icon': 'local_fire_department', 'label': 'Calories', 'sub': 'in ±10%',
                    'done': cal_hits, 'planned': days_scored})
    summary.append({'key': 'prot', 'icon': 'egg_alt', 'label': 'Protein', 'sub': 'hit',
                    'done': prot_hits, 'planned': days_scored})
    if weekly_goals:
        summary.append({'key': 'goals', 'icon': 'flag', 'label': 'Food goals',
                        'done': sum(min(g.get('progress') or 0, g.get('target') or 0) for g in weekly_goals),
                        'planned': sum((g.get('target') or 0) for g in weekly_goals)})
    for s in summary:
        p = s['planned']
        s['pct'] = round(min(s['done'] / p, 1) * 100) if p else None
    return {'grid': grid, 'summary': summary,
            'streak_days': (streak or {}).get('days', 0) if gym else None,
            'streak': (streak or {}) if gym else None,
            'range': '%d – %d %s' % (monday.day, sunday.day, sunday.strftime('%b'))}


def _home_top_foods(pid, start_iso, end_iso, limit=5):
    """Top calorie contributors between two dates (inclusive), by food name."""
    db = get_db()
    rows = db.execute(
        'SELECT name, SUM(calories) AS kcal, COUNT(*) AS n FROM food_log '
        'WHERE profile_id=? AND date BETWEEN ? AND ? GROUP BY LOWER(name) '
        'HAVING SUM(calories) > 0 ORDER BY kcal DESC',
        (pid, start_iso, end_iso)).fetchall()
    db.close()
    total = sum(r['kcal'] or 0 for r in rows)
    out = [{'name': r['name'], 'kcal': round(r['kcal'] or 0), 'n': r['n'],
            'pct': round((r['kcal'] or 0) / total * 100) if total else 0} for r in rows[:limit]]
    return {'items': out, 'total': round(total)}


def _build_week_days(pid, monday, today):
    """Superset week_days (Mon..Sun around `monday`): multi-type activities
    (scheme) + gym `active` flag (ladder), plus the cycle week board data."""
    sunday = monday + timedelta(days=6)
    db = get_db()
    week_session_rows = db.execute(
        'SELECT date, type FROM sessions WHERE date BETWEEN ? AND ? AND profile_id = ?',
        (monday.isoformat(), sunday.isoformat(), pid)
    ).fetchall()
    db.close()
    week_activity = {}
    for r in week_session_rows:
        week_activity.setdefault(r['date'], [])
        if r['type'] not in week_activity[r['date']]:
            week_activity[r['date']].append(r['type'])

    # Scheme engine: gym days live in the modern gym_* tables, and muay-thai days
    # are detectable there (a 'muay_thai'-function set). Merge those in so the
    # week board shows a barbell for gym and a fist for muay thai, instead of a
    # rest tile. Legacy swim/pilates/cardio rows above are kept. Ladder profiles
    # read legacy only. See docs/PLAN-last-session-rewire.md.
    if get_workout_engine(pid) == 'scheme':
        modern_days = get_week_activity_days(monday.isoformat(), sunday.isoformat())
        for _day, _acts in modern_days.items():
            bucket = week_activity.setdefault(_day, [])
            for _a in _acts:
                if _a not in bucket:
                    bucket.append(_a)
    # 48-hour cycle week board (scheme engine): per-day pillar glyphs, active
    # recovery as its own kind (not counted toward the workouts target, D16) and
    # Cycle coverage bands. See logic/shared/ui-components.md § Week board.
    week_cycle = None
    if get_workout_engine(pid) == 'scheme':
        try:
            from .programs.cycle import week_summary
            week_cycle = week_summary(monday.isoformat(), sunday.isoformat())
        except Exception as e:   # the home page must never fail on this panel
            app.logger.warning('week_summary failed: %s', e)
    week_days = []
    for i in range(7):
        day = monday + timedelta(days=i)
        day_iso = day.isoformat()
        acts = list(week_activity.get(day_iso, []))
        cyc = (week_cycle or {}).get('days', {}).get(day_iso)
        if cyc and cyc['kind'] == 'recovery' and 'gym' in acts:
            acts = [a for a in acts if a != 'gym'] + ['recovery']
        week_days.append({
            'date': day_iso, 'iso': day_iso,
            'day_short': day.strftime('%a'), 'day_num': day.day,
            'is_today': day == today, 'is_past': day < today,
            'activities': acts, 'active': 'gym' in acts, 'cycle': cyc})
    # STRETCH-MODULE (§ 14): additive per-day stretch info; never sets 'active'.
    try:
        from . import stretch_db as _sdb
        if has_capability(pid, 'stretch'):
            _sd = _sdb.stretch_days(pid, monday.isoformat(), sunday.isoformat())
            for _w in week_days:
                _x = _sd.get(_w['date'])
                _w['stretch'] = ({'type': _x[-1]['type'], 'name': _x[-1]['name'], 'n': len(_x),
                                  'minutes': sum(i['minutes'] for i in _x), 'session_id': _x[-1]['session_id']}
                                 if _x else None)
    except Exception:
        pass
    return week_days, week_cycle


def _shared_home_context(pid, today, actual_today):
    """Build the context EVERY engine's home needs (the shared contract).

    Shapes are a superset so both the scheme and ladder home slots + all shared
    panels render from one contract (see Profile Convergence §4). week_days carries
    every key the week partials read (date, iso, day_short, day_num, is_today,
    is_past, active, activities); last_session uses the richer multi-type query for
    all engines.
    """
    today_iso = today.isoformat()
    is_today = (today == actual_today)
    prev_date = (today - timedelta(days=1)).isoformat()
    next_date = (today + timedelta(days=1)).isoformat() if today < actual_today else None
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)

    db = get_db()
    # Richer multi-type last-session (swim/cardio/volume) — shared for all engines.
    last_session = db.execute('''
        SELECT s.*,
               COALESCE(sw_agg.distance_m, 0) AS distance_m,
               COALESCE(agg.total_sets,   0)   AS total_sets,
               COALESCE(agg.total_volume, 0.0) AS total_volume,
               COALESCE(cd.cardio_dist, 0)     AS cardio_dist,
               COALESCE(cd.cardio_dur,  0)     AS cardio_dur,
               (SELECT e.name FROM session_cardio sc JOIN exercises e ON e.id = sc.exercise_id
                WHERE sc.session_id = s.id ORDER BY sc.id LIMIT 1) AS cardio_name
        FROM sessions s
        LEFT JOIN (
            SELECT session_id, SUM(distance_m) AS distance_m
            FROM swim_logs GROUP BY session_id
        ) sw_agg ON sw_agg.session_id = s.id
        LEFT JOIN (
            SELECT session_id, COUNT(*) AS total_sets, SUM(reps * weight_kg) AS total_volume
            FROM session_lifts GROUP BY session_id
        ) agg ON agg.session_id = s.id
        LEFT JOIN (
            SELECT session_id, SUM(distance_m) AS cardio_dist, SUM(duration_s) AS cardio_dur
            FROM session_cardio GROUP BY session_id
        ) cd ON cd.session_id = s.id
        WHERE s.profile_id = ?
        ORDER BY s.date DESC, s.id DESC LIMIT 1
    ''', (pid,)).fetchone()

    # The legacy query above still serves ladder-engine profiles and remains the
    # fallback for swim/cardio (not yet migrated off the legacy tables). The
    # scheme engine's gym logging lives in the modern gym_* tables, so for it we
    # pick the most recent session across every live source (modern gym +
    # legacy swim/cardio). See docs/PLAN-last-session-rewire.md.
    _legacy_last = dict(last_session) if last_session is not None else None
    if _legacy_last is not None:
        _legacy_last.setdefault('detail_href', '/session/%s' % _legacy_last.get('id'))
    if get_workout_engine(pid) == 'scheme':
        last_session = get_last_session_multisource(pid, legacy_fallback=_legacy_last)
    else:
        last_session = _legacy_last

    today_weight = get_body_weight(today_iso, pid)
    weight_history = get_body_weight_history(pid, days=30)
    macro_goals = get_macro_goals(pid)

    # Food (viewed date == today for the home logger).
    food_rows = get_food_log(today_iso, pid)
    food_totals = {
        'calories': round(sum((r['calories'] or 0) for r in food_rows), 1),
        'protein_g': round(sum((r['protein_g'] or 0) for r in food_rows), 1),
        'carbs_g': round(sum((r['carbs_g'] or 0) for r in food_rows), 1),
        'fat_g': round(sum((r['fat_g'] or 0) for r in food_rows), 1)}
    food_entries = [dict(r) for r in food_rows]
    enrich_log_entries(food_entries)
    recent_foods = get_recent_foods(pid, limit=8)
    food_suggestions = get_food_suggestions(pid)   # TODAY autofill (food_match.js)

    db.close()
    week_days, week_cycle = _build_week_days(pid, monday, today)

    macro = {'cal': (food_totals.get('calories') or 0), 'cal_goal': ((macro_goals or {}).get('calories') or 0),
             'prot': (food_totals.get('protein_g') or 0), 'prot_goal': ((macro_goals or {}).get('protein_g') or 0)}
    scheme = get_workout_engine(pid) == 'scheme'
    gym_days = get_gym_training_days() if scheme else None
    workouts, adherence, streak = _home_week_metrics(pid, today, monday, macro_goals, week_days, gym_days)
    # Capability set + (privately) nicotine data, read only when the capability is held.
    caps = get_profile_capabilities(pid)
    gym = 'gym_panels' in caps
    # Weekly food goals are profile-capability-gated (home v2): not read otherwise.
    if 'food_goals' in caps:
        weekly_goals = get_weekly_goal_progress(pid, monday.isoformat(), sunday.isoformat())
        goal_foods = get_goal_foods()
    else:
        weekly_goals, goal_foods = [], []
    target, pace = gym_target(gym_days, monday, macro_goals) if gym_days is not None else (None, None)
    home_week = _home_v2_week(pid, today, monday, macro_goals, week_days, weekly_goals,
                              streak, gym, target, pace)
    # D72: a new week reads all zeros on Monday. Until anything lands, show
    # last week's result (dimmed) instead.
    if gym and today.weekday() == 0 and not any(r['done'] for r in home_week['summary']):
        try:
            p_mon, p_sun = monday - timedelta(days=7), monday - timedelta(days=1)
            p_days, _ = _build_week_days(pid, p_mon, p_sun)
            p_goals = (get_weekly_goal_progress(pid, p_mon.isoformat(), p_sun.isoformat())
                       if 'food_goals' in caps else [])
            p_target, p_pace = gym_target(gym_days, p_mon, macro_goals) if gym_days is not None else (None, None)
            prev = _home_v2_week(pid, p_sun, p_mon, macro_goals, p_days, p_goals, None, gym, p_target, p_pace)
            home_week['last_week'] = {'summary': prev['summary'], 'range': prev['range']}
        except Exception as e:   # the home page must never fail on this panel
            app.logger.warning('last week summary failed: %s', e)
    if last_session and last_session.get('date'):
        last_session['when'] = rel_day(last_session['date'], actual_today)
    top_foods = {'wk': _home_top_foods(pid, monday.isoformat(), today_iso),
                 'td': _home_top_foods(pid, today_iso, today_iso)}
    # Recovery strips (D69): today only, gym profiles on the scheme engine.
    fatigue = None
    if is_today and 'gym_panels' in caps and get_workout_engine(pid) == 'scheme':
        try:
            fatigue = _fatigue_overview()
        except Exception as e:   # the home page must never fail on this panel
            app.logger.warning('fatigue overview failed: %s', e)
    nic_today = get_nicotine_today(pid) if 'nicotine_counter' in caps else 0
    nic_week = get_nicotine_week(pid, monday.isoformat(), sunday.isoformat()) if 'nicotine_counter' in caps else []

    return {
        'today': today_iso, 'is_today': is_today, 'prev_date': prev_date, 'next_date': next_date,
        'week_days': week_days, 'week_cycle': week_cycle, 'last_session': last_session,
        'fatigue': fatigue,
        'today_weight': today_weight,
        'weight_history': [dict(r) for r in (weight_history or [])],
        'weight_trend': weight_trend(weight_history, today),
        'macro': macro, 'macro_goals': macro_goals, 'food_goals': macro_goals,
        'workouts': workouts, 'adherence': adherence, 'streak': streak,
        'food_entries': food_entries, 'recent_foods': recent_foods,
        'food_suggestions': food_suggestions,
        'food_totals': food_totals,
        'weekly_goals': weekly_goals, 'goal_foods': goal_foods,
        'home_week': home_week, 'top_foods': top_foods,
        # Energy display: DB is canonical kcal; the Day-fill panel offers a
        # client-side kcal/kJ toggle and uses this factor to convert for display
        # only (see gymtracker/energy.py — single source of truth for the factor).
        'kj_per_kcal': KJ_PER_KCAL,
        # capability set drives per-profile shared panels (e.g. nicotine counter)
        'profile_caps': caps,
        # Private nicotine counter data — ONLY populated when the profile holds the
        # capability (otherwise the panel isn't rendered and no data is read).
        'nicotine_today': nic_today,
        'nicotine_week': nic_week,
    }


def _ago(h):
    """Hours since -> '9h' / '52h' / '4d'."""
    return '%dh' % round(h) if h < 72 else '%dd' % round(h / 24.0)


def _clock_at(local_str, now=None):
    """'YYYY-MM-DD HH:MM' local -> '4:59pm' today, 'tmrw 9am', 'Tue 9am'."""
    try:
        t = _datetime.strptime(local_str, '%Y-%m-%d %H:%M')
    except (TypeError, ValueError):
        return None
    now = now or _datetime.now()
    hm = (t.strftime('%-I:%M%p') if t.minute else t.strftime('%-I%p')).lower()
    k = (t.date() - now.date()).days
    return hm if k <= 0 else ('tmrw ' + hm if k == 1 else t.strftime('%a ') + hm)


def today_session_card(live, fatigue=None, now=None):
    """D72: the Home "Today's session" card from a get_live_session_state()
    payload: the two slot groups (plan, else the cycle's pick), each with its
    lift, 48 h clock and recovery; state next / live / done. None without a
    program pick."""
    prog = (live or {}).get('program') or {}
    groups = list(prog.get('groups') or [])[:2]
    if not groups:
        return None
    rec = prog.get('recommend') or {}
    clock = prog.get('clock') or {}
    hours, thr = clock.get('hours') or {}, clock.get('threshold_h') or 48
    plan = prog.get('plan') or {}
    lifts = dict(rec.get('lifts') or {})
    lifts.update({g: i for g, i in (plan.get('lifts') or {}).items() if i})
    names = {}
    for rot in (rec.get('rotation') or {}).values():
        for e in rot or []:
            names[e['id']] = e['name']
    fnow = (fatigue or {}).get('now') or {}
    sets = (live or {}).get('sets') or []
    out = []
    for g in groups:
        h, f = hours.get(g), fnow.get(g) or {}
        lid = lifts.get(g)
        try:
            lid = int(lid) if lid is not None else None
        except (TypeError, ValueError):
            lid = None
        out.append({'g': g, 'label': g.title(), 'lift': names.get(lid), 'hours': h,
                    'ago': _ago(h) if h is not None else None,
                    'due': h is None or h >= thr,
                    'load': f.get('load'), 'ready': f.get('ready', True) if f else True,
                    'ready_at': _clock_at(f.get('ready_at'), now) if f.get('ready_at') else None})
    state = 'done' if (live or {}).get('finished') else ('live' if sets else 'next')
    return {'state': state, 'planned': bool(prog.get('has_plan')), 'groups': out,
            'sets': len(sets), 'threshold_h': thr}


def build_scheme_home_context(pid, today, actual_today, shared):
    """Scheme engine extras: the accumulation viz + food-date navigation labels."""
    food_date = shared['today']
    food_d = date_type.fromisoformat(food_date)
    food_is_today = (food_d == today)
    if food_is_today:
        food_date_label = 'Today'
    elif food_d == today - timedelta(days=1):
        food_date_label = 'Yesterday'
    else:
        food_date_label = food_d.strftime('%a, %b %-d')
    caps = shared.get('profile_caps') or set()
    today_session = None
    if shared.get('is_today') and 'gym_panels' in caps:
        try:
            live = get_live_session_state()
            finished = bool(live.get('finished'))
            today_session = today_session_card(live, shared.get('fatigue'))
        except Exception as e:   # the home page must never fail on this panel
            app.logger.warning('today session card failed: %s', e)
            finished = is_today_session_finished()
    else:
        finished = is_today_session_finished()
    scheme_viz = _build_scheme_viz(include_today=finished)
    near = None
    if 'gym_panels' in caps:
        try:
            meta = get_gym_exercise_groups()
            near = close_to_mastery(scheme_viz, actual_today, groups=meta)
        except Exception as e:   # the home page must never fail on this panel
            app.logger.warning('close to mastery failed: %s', e)
    return {
        'today_session': today_session,
        'near_mastery': near,
        'scheme_viz': scheme_viz,
        'food_date': food_date,
        'food_prev_date': (food_d - timedelta(days=1)).isoformat(),
        'food_next_date': (food_d + timedelta(days=1)).isoformat(),
        'food_date_label': food_date_label,
        'food_is_today': food_is_today,
    }


def build_ladder_home_context(pid, today, actual_today, shared):
    """Ladder engine extras: weekly-stats cards (active workout days + kcal today)."""
    active_days = len([d for d in shared['week_days'] if d.get('active')])
    total_cal = round((shared.get('food_totals') or {}).get('calories') or 0)
    total_prot = round((shared.get('food_totals') or {}).get('protein_g') or 0)
    return {
        '_active_days': active_days,
        'total_cal': total_cal,
        'total_prot': total_prot,
    }


# Map each engine to its home-context builder (merged on top of the shared context).
_ENGINE_HOME_CONTEXT_BUILDERS = {
    'scheme': build_scheme_home_context,
    'ladder': build_ladder_home_context,
}

# Attach each builder onto its engine descriptor so the registry is the single
# source of truth: ENGINES[key]['build_home_context'](pid, today, actual_today, shared).
for _ek, _fn in _ENGINE_HOME_CONTEXT_BUILDERS.items():
    ENGINES[_ek]['build_home_context'] = _fn


@app.route('/')
def dashboard():
    """Unified home for every profile. Builds the shared context, merges the active
    engine's extras, and renders the single home.html shell with the engine's slot.
    No profile-id fork — engine identity comes from profiles.workout_engine."""
    pid = _profile_id()
    actual_today = date_type.today()
    date_param = request.args.get('date', '')
    try:
        today = date_type.fromisoformat(date_param) if date_param else actual_today
    except (ValueError, TypeError):
        today = actual_today
    today = min(today, actual_today)  # never navigate into the future

    ctx = _shared_home_context(pid, today, actual_today)

    engine_key = get_workout_engine(pid)
    descriptor = get_engine_descriptor(engine_key)
    builder = descriptor.get('build_home_context') or build_scheme_home_context
    ctx.update(builder(pid, today, actual_today, ctx))
    ctx['current_engine'] = descriptor
    # STRETCH-MODULE home chip (S11): every profile with 'stretch'.
    ctx['stretch_today'] = None
    try:
        if has_capability(pid, 'stretch'):
            from . import stretch_db as _sdb
            _d = today.isoformat()
            ctx['stretch_today'] = {'sessions': _sdb.stretch_days(pid, _d, _d).get(_d, []),
                                    'is_today': today == actual_today}
    except Exception as e:
        app.logger.warning('stretch chip failed: %s', e)

    return render_template('home.html', **ctx)


@app.route('/session/new')
def session_new():
    return redirect(url_for('train'))


def _gayathri_item_shape(name, timed, default=None, desc='', location='home'):
    timed = bool(timed)
    val = default if default is not None else (30 if timed else 8)
    rng = [max(5, val - 30), val + 60] if timed else [max(1, val - 5), val + 20]
    return {
        'name': name, 'timed': timed, 'location': location,
        'reps': val, 'sets': 3,
        'reps_range': rng, 'sets_range': [1, 5],
        'desc': desc,
    }


def _gayathri_tally_fill(count):
    """10-box tile fill count for a lifetime occurrence count. The 10th log
    fills all 10 tiles; the 11th wraps back to 1 filled, etc."""
    return 0 if count == 0 else ((count - 1) % 10) + 1


def _gayathri_annotate_tally(items, profile_id):
    """Mutate a list of exercise-shaped dicts (each with a 'name' key) in
    place, adding tally_count / tally_filled / tally_pending fields based on
    the lifetime exercise_tally table. Never creates exercises or
    exercise_tally rows merely from viewing — a never-logged exercise simply
    reads as count 0 / filled 0 / pending False."""
    if not items:
        return items
    if not profile_id:
        for it in items:
            it['tally_count'] = 0
            it['tally_filled'] = 0
            it['tally_pending'] = False
        return items
    names = [it['name'] for it in items]
    db = get_db()
    placeholders = ','.join('?' for _ in names)
    rows = db.execute(f'SELECT id, name FROM exercises WHERE name COLLATE NOCASE IN ({placeholders})', names).fetchall()
    db.close()
    name_to_id = {r['name'].lower(): r['id'] for r in rows}
    tallies = get_exercise_tallies(profile_id)
    for it in items:
        ex_id = name_to_id.get(it['name'].lower())
        t = tallies.get(ex_id) if ex_id is not None else None
        t = t or {'count': 0, 'last_prompted': 0}
        count = t['count']
        it['tally_count'] = count
        it['tally_filled'] = _gayathri_tally_fill(count)
        it['tally_pending'] = bool(count > 0 and count % 10 == 0 and count != t['last_prompted'])
    return items


def _gayathri_ladder_lookup_by_name(name):
    """Given an exercise name, return (ladder_key, stage_index) if it matches
    the current benchmark rung or the currently-unlocked baseline of some
    ladder for the active profile; else None (i.e. it's standalone)."""
    lname = name.strip().lower()
    for ladder in _gayathri_ladder_state(_profile_id()):
        current_bench = next((b for b in ladder['benchmarks'] if b['status'] == 'current'), None)
        if current_bench is not None and current_bench['name'].strip().lower() == lname:
            return ladder['key'], current_bench['index']
        if ladder['baseline']['status'] == 'unlocked' and ladder['baseline']['name'].strip().lower() == lname:
            return ladder['key'], ladder['baseline']['index']
    return None


def _gayathri_standalone_by_group():
    by = {g: [] for g in _GAYATHRI_GROUPS}
    items = []
    for ex in _GAYATHRI_STANDALONE:
        shaped = _gayathri_item_shape(ex['name'], ex['timed'], ex.get('step'), ex.get('desc', ''))
        shaped['muscle_group'] = ex['category']
        items.append(shaped)
        by.setdefault(ex['category'], []).append(shaped)
    _gayathri_annotate_tally(items, _profile_id())
    return {g: by[g] for g in _GAYATHRI_GROUPS if by[g]}


# ── Gayathri: all-day "tap a set" model ─────────────────────────────────────
_GAYATHRI_GROUPS = ['Push', 'Pull', 'Legs', 'Stability', 'Mobility', 'Cardio']
_GAYATHRI_GROUP_LABELS = {'Mobility': 'Mobility + Coordination'}
_GAYATHRI_GROUP_MAP = {
    'Push': 'Push', 'Chest': 'Push', 'Shoulders': 'Push', 'Triceps': 'Push', 'Arms': 'Push',
    'Pull': 'Pull', 'Back': 'Pull', 'Upper Back': 'Pull', 'Biceps': 'Pull',
    'Legs': 'Legs', 'Posterior Chain': 'Legs',
    'Stability': 'Stability', 'Core': 'Stability', 'Balance': 'Stability',
    'Mobility': 'Mobility',
    'Cardio': 'Cardio',
}

def _gayathri_display_group(mg):
    return _GAYATHRI_GROUP_MAP.get(mg, 'Mobility')


def _gayathri_ladder_state(profile_id):
    """Return _GAYATHRI_LADDERS annotated with live progress for profile_id."""
    prog = get_mission_progress(profile_id) if profile_id else {}
    out = []
    all_items = []
    for ladder in _GAYATHRI_LADDERS:
        mkey = f"ladder__{ladder['key']}"
        cleared = prog.get(mkey, ladder['initial_cleared'])
        n_bench = len(ladder['benchmarks'])
        benchmarks = []
        for i, b in enumerate(ladder['benchmarks']):
            status = 'cleared' if i < cleared else ('current' if i == cleared else 'locked')
            shaped = _gayathri_item_shape(b['name'], b['timed'])
            benchmarks.append({**shaped, 'index': i, 'status': status})
        if cleared >= n_bench + 1:
            baseline_status = 'achieved'
        elif cleared >= n_bench:
            baseline_status = 'unlocked'
        else:
            baseline_status = 'locked'
        baseline_shaped = _gayathri_item_shape(ladder['baseline']['name'], ladder['baseline']['timed'])
        baseline = {**baseline_shaped, 'index': n_bench, 'status': baseline_status}
        all_items.extend(benchmarks)
        all_items.append(baseline)
        out.append({
            'key': ladder['key'],
            'category': ladder['category'],
            'baseline': baseline,
            'benchmarks': benchmarks,
            'benchmarks_display': list(reversed(benchmarks)),
            'cleared': cleared,
            'total_stages': n_bench + 1,
            'complete': baseline_status == 'achieved',
        })
    _gayathri_annotate_tally(all_items, profile_id)
    return out


def _gayathri_exercises():
    """Flat, loggable exercise list for the Today quick-tap panel: the single
    currently-actionable item per ladder (current benchmark, or the baseline
    once unlocked) plus every standalone exercise."""
    seen, out = set(), []
    def add(name, category, timed, location='home', step=None, desc='',
            kind='standalone', ladder_key=None, stage_index=None):
        if name in seen:
            return
        seen.add(name)
        st = step if step is not None else (30 if timed else 10)
        out.append({'name': name, 'group': _gayathri_display_group(category),
                    'timed': timed, 'location': location, 'step': st, 'desc': desc,
                    'tally_kind': kind, 'ladder_key': ladder_key, 'stage_index': stage_index})
    for ladder in _gayathri_ladder_state(_profile_id()):
        current_bench = next((b for b in ladder['benchmarks'] if b['status'] == 'current'), None)
        if current_bench is not None:
            add(current_bench['name'], ladder['category'], current_bench['timed'],
                kind='ladder', ladder_key=ladder['key'], stage_index=current_bench['index'])
        elif ladder['baseline']['status'] == 'unlocked':
            add(ladder['baseline']['name'], ladder['category'], ladder['baseline']['timed'],
                kind='ladder', ladder_key=ladder['key'], stage_index=ladder['baseline']['index'])
        # if 'achieved', nothing new to surface on the quick-tap panel
    for ex in _GAYATHRI_STANDALONE:
        add(ex['name'], ex['category'], ex['timed'], step=ex.get('step'), desc=ex.get('desc', ''))
    _gayathri_annotate_tally(out, _profile_id())
    return out


def _gayathri_exercises_by_group():
    by = {g: [] for g in _GAYATHRI_GROUPS}
    for ex in _gayathri_exercises():
        by[ex['group']].append(ex)
    return {g: by[g] for g in _GAYATHRI_GROUPS if by[g]}


def _gayathri_today_session(db, date_iso, create=False):
    row = db.execute("SELECT id FROM sessions WHERE date=? AND type='gym' AND profile_id=? ORDER BY id LIMIT 1",
                     (date_iso, _profile_id())).fetchone()
    if row:
        return row['id']
    if not create:
        return None
    return db.execute('INSERT INTO sessions (date, type, notes, started_at, profile_id) VALUES (?,?,?,?,?)',
                      (date_iso, 'gym', 'daily', _datetime.utcnow().isoformat() + 'Z', _profile_id())).lastrowid


def _gayathri_today_tallies(db, date_iso):
    sid = _gayathri_today_session(db, date_iso, create=False)
    tallies, covered = {}, set()
    if sid is None:
        return tallies, covered
    rows = db.execute("""
        SELECT e.name AS name, e.muscle_group AS mg,
               COUNT(sl.id) AS sets, COALESCE(SUM(sl.reps), 0) AS total
        FROM session_lifts sl JOIN exercises e ON e.id = sl.exercise_id
        WHERE sl.session_id = ?
        GROUP BY sl.exercise_id
    """, (sid,)).fetchall()
    for r in rows:
        tallies[r['name']] = {'sets': r['sets'], 'total': r['total']}
        covered.add(_gayathri_display_group(r['mg']))
    return tallies, covered


def _gayathri_ensure_exercise(db, name):
    row = db.execute('SELECT id FROM exercises WHERE name=? COLLATE NOCASE', (name,)).fetchone()
    if row:
        return row['id']
    spec = next((e for e in _gayathri_exercises() if e['name'].lower() == name.lower()), None)
    if not spec:
        return None
    return db.execute('INSERT INTO exercises (name, tier, muscle_group, day_type, reps_only, is_timed) VALUES (?,?,?,?,?,?)',
                      (spec['name'], 3, spec['group'], 'any', 1, 1 if spec['timed'] else 0)).lastrowid


@app.route('/workout/quick-set', methods=['POST'])
def workout_quick_set():
    data = request.get_json(silent=True) or {}
    name = str(data.get('exercise', '')).strip()
    amount = _safe_int(data.get('amount'), 0)
    if not name or amount <= 0:
        return {'error': 'bad_request'}, 400
    date_iso = date_type.today().isoformat()
    profile_id = _profile_id()
    db = get_db()
    ex_id = _gayathri_ensure_exercise(db, name)
    if ex_id is None:
        db.close()
        return {'error': 'unknown_exercise'}, 400
    sid = _gayathri_today_session(db, date_iso, create=True)
    next_set = (db.execute('SELECT COALESCE(MAX(set_number), 0) AS mx FROM session_lifts WHERE session_id=? AND exercise_id=?',
                           (sid, ex_id)).fetchone()['mx']) + 1
    new_id = db.execute('INSERT INTO session_lifts (session_id, exercise_id, set_number, reps, weight_kg) VALUES (?,?,?,?,?)',
                        (sid, ex_id, next_set, amount, 0.0)).lastrowid
    db.execute('UPDATE sessions SET ended_at=? WHERE id=?', (_datetime.utcnow().isoformat() + 'Z', sid))
    db.commit()
    tallies, covered = _gayathri_today_tallies(db, date_iso)
    prior_row = db.execute('SELECT last_prompted FROM exercise_tally WHERE profile_id=? AND exercise_id=?',
                           (profile_id, ex_id)).fetchone()
    prior_last_prompted = prior_row['last_prompted'] if prior_row else 0
    db.close()
    tally = tallies.get(name, {'sets': 0, 'total': 0})

    new_count = bump_exercise_tally(profile_id, ex_id, 1)
    tally_pending = bool(new_count > 0 and new_count % 10 == 0 and new_count != prior_last_prompted)
    ladder_match = _gayathri_ladder_lookup_by_name(name)
    if ladder_match:
        tally_kind, (ladder_key, stage_index) = 'ladder', ladder_match
    else:
        tally_kind, ladder_key, stage_index = 'standalone', None, None

    return {'id': new_id, 'exercise': name, 'sets': tally['sets'], 'total': tally['total'],
            'covered': sorted(covered), 'covered_count': len(covered),
            'group_count': len(_gayathri_exercises_by_group()),
            'tally_count': new_count, 'tally_filled': _gayathri_tally_fill(new_count),
            'tally_pending': tally_pending, 'tally_kind': tally_kind,
            'ladder_key': ladder_key, 'stage_index': stage_index}


@app.route('/workout/quick-set/<int:lift_id>', methods=['DELETE'])
def workout_quick_set_delete(lift_id):
    date_iso = date_type.today().isoformat()
    db = get_db()
    row = db.execute("""
        SELECT sl.id, e.name AS name
        FROM session_lifts sl
        JOIN sessions s  ON s.id = sl.session_id
        JOIN exercises e ON e.id = sl.exercise_id
        WHERE sl.id = ? AND s.date = ? AND s.type = 'gym' AND s.profile_id = ?
    """, (lift_id, date_iso, _profile_id())).fetchone()
    if not row:
        db.close()
        return {'error': 'not_found'}, 404
    db.execute('DELETE FROM session_lifts WHERE id = ?', (lift_id,))
    db.commit()
    tallies, covered = _gayathri_today_tallies(db, date_iso)
    db.close()
    tally = tallies.get(row['name'], {'sets': 0, 'total': 0})
    return {'exercise': row['name'], 'sets': tally['sets'], 'total': tally['total'],
            'covered': sorted(covered), 'covered_count': len(covered),
            'group_count': len(_gayathri_exercises_by_group())}


@app.route('/workout/log/new')
def workout_log_new():
    today_iso = date_type.today().isoformat()
    return render_template('workout_log_new.html', today=today_iso,
                           groups=_GAYATHRI_GROUPS, group_labels=_GAYATHRI_GROUP_LABELS,
                           ladders=_gayathri_ladder_state(_profile_id()),
                           standalone_by_group=_gayathri_standalone_by_group())


@app.route('/workout/ladder/advance', methods=['POST'])
def workout_ladder_advance():
    data = request.get_json(silent=True) or {}
    ladder_key = str(data.get('ladder_key', '')).strip()
    stage_index = _safe_int(data.get('stage_index'), -1)
    ladder = next((l for l in _GAYATHRI_LADDERS if l['key'] == ladder_key), None)
    if not ladder or stage_index < 0 or stage_index >= len(ladder['benchmarks']) + 1:
        return {'error': 'bad_request'}, 400
    profile_id = _profile_id()
    prog = get_mission_progress(profile_id)
    mkey = f'ladder__{ladder_key}'
    current_cleared = prog.get(mkey, ladder['initial_cleared'])
    if stage_index != current_cleared:
        return {'error': 'not_next_stage', 'current_cleared': current_cleared}, 400
    clear_mission_stage(profile_id, mkey, stage_index)
    state = next(l for l in _gayathri_ladder_state(profile_id) if l['key'] == ladder_key)
    return {'ladder_key': ladder_key, 'cleared': state['cleared'],
            'baseline_status': state['baseline']['status'], 'complete': state['complete']}


@app.route('/workout/tally/ack', methods=['POST'])
def workout_tally_ack():
    data = request.get_json(silent=True) or {}
    name = str(data.get('exercise_name', '')).strip()
    if not name:
        return {'error': 'bad_request'}, 400
    db = get_db()
    row = db.execute('SELECT id FROM exercises WHERE name=? COLLATE NOCASE', (name,)).fetchone()
    db.close()
    if not row:
        # Never logged (no exercises row) — nothing to acknowledge.
        return {'ok': True}
    ack_exercise_tally(_profile_id(), row['id'])
    return {'ok': True}


@app.route('/workout/log', methods=[ 'POST'])
def workout_log():
    routine_key = request.form.get('routine', '').strip()
    date_val = request.form.get('date', date_type.today().isoformat()).strip()
    routine = _GAYATHRI_ROUTINES.get(routine_key)
    if not routine:
        return redirect(url_for('workout'))
    db = get_db()
    warmup = routine.get('warmup')
    notes = 'Warmup: ' + warmup if warmup else None
    sess_id = db.execute('INSERT INTO sessions (date, type, notes, started_at, profile_id) VALUES (?,?,?,?,?)',
                         (date_val, 'gym', notes, _datetime.utcnow().isoformat() + 'Z', _profile_id())).lastrowid
    any_lifts = False
    for i, ex_spec in enumerate(routine['exercises']):
        ex = db.execute('SELECT id FROM exercises WHERE name=? COLLATE NOCASE', (ex_spec['name'],)).fetchone()
        if not ex:
            continue
        weight = 0.0
        if ex_spec['weighted']:
            w_str = request.form.get(f'weight_{i}', '').strip()
            try:
                weight = float(w_str) if w_str else 0.0
            except ValueError:
                weight = 0.0
        for set_num in range(1, ex_spec['sets'] + 1):
            db.execute('INSERT INTO session_lifts (session_id, exercise_id, set_number, reps, weight_kg) VALUES (?,?,?,?,?)',
                       (sess_id, ex['id'], set_num, ex_spec['reps'], weight))
            any_lifts = True
    if not any_lifts:
        db.rollback()
        db.close()
        return redirect(url_for('workout'))
    db.execute('UPDATE sessions SET ended_at=? WHERE id=? AND ended_at IS NULL',
               (_datetime.utcnow().isoformat() + 'Z', sess_id))
    db.commit()
    db.close()
    return redirect(url_for('workout', done=1))


@app.route('/workout/custom/log', methods=[ 'POST'])
def workout_custom_log():
    date_val = _validate_date(request.form.get('date', ''))
    ex_names = request.form.getlist('ex_name')
    ex_reps = request.form.getlist('ex_reps')
    ex_sets = request.form.getlist('ex_sets')
    db = get_db()
    continuing = False
    existing_max_sets = {}
    continue_id_str = request.form.get('continue_session_id', '').strip()
    if continue_id_str and continue_id_str.isdigit():
        csid = int(continue_id_str)
        existing = db.execute('SELECT id FROM sessions WHERE id=? AND type="gym" AND profile_id=?',
                              (csid, _profile_id())).fetchone()
        if existing:
            sess_id = csid
            continuing = True
            for row in db.execute('SELECT exercise_id, MAX(set_number) AS mx FROM session_lifts WHERE session_id=? GROUP BY exercise_id',
                                  (sess_id,)).fetchall():
                existing_max_sets[row['exercise_id']] = row['mx']
    if not continuing:
        if not ex_names:
            db.close()
            return redirect(url_for('workout_log_new'))
        now = _datetime.utcnow().isoformat() + 'Z'
        sess_id = db.execute('INSERT INTO sessions (date, type, notes, started_at, profile_id) VALUES (?,?,?,?,?)',
                             (date_val, 'gym', 'custom', now, _profile_id())).lastrowid
    any_lifts = False
    for name, reps_str, sets_str in zip(ex_names, ex_reps, ex_sets):
        ex = db.execute('SELECT id FROM exercises WHERE name=? COLLATE NOCASE', (name,)).fetchone()
        if not ex:
            continue
        try:
            reps = max(1, int(reps_str))
            sets = max(1, int(sets_str))
        except (ValueError, TypeError):
            continue
        set_offset = existing_max_sets.get(ex['id'], 0)
        for set_num in range(1, sets + 1):
            db.execute('INSERT INTO session_lifts (session_id, exercise_id, set_number, reps, weight_kg) VALUES (?,?,?,?,?)',
                       (sess_id, ex['id'], set_num + set_offset, reps, 0.0))
            any_lifts = True
        bump_exercise_tally(_profile_id(), ex['id'], sets)
    if not any_lifts:
        if continuing:
            db.close()
            return redirect(url_for('session_detail', session_id=sess_id))
        db.rollback()
        db.close()
        return redirect(url_for('workout_log_new'))
    db.execute('UPDATE sessions SET ended_at = ? WHERE id = ? AND ended_at IS NULL',
               (_datetime.utcnow().isoformat() + 'Z', sess_id))
    db.commit()
    db.close()
    return redirect(url_for('workout', done=1))


@app.route('/workout/session/start', methods=[ 'POST'])
def workout_session_start():
    routine_key = request.form.get('routine', '').strip()
    date_val = _validate_date(request.form.get('date', ''))
    if routine_key not in _GAYATHRI_ROUTINES and routine_key != 'custom':
        return redirect(url_for('workout'))
    db = get_db()
    sess_id = db.execute('INSERT INTO sessions (date, type, notes, started_at, profile_id) VALUES (?,?,?,?,?)', (date_val, 'gym', f'''routine:{routine_key}''', _datetime.utcnow().isoformat() + 'Z', _profile_id())).lastrowid
    db.commit()
    db.close()
    return redirect(url_for('workout_session', session_id=sess_id))


@app.route('/workout/session/<int:session_id>')
def workout_session(session_id):
    db = get_db()
    sess = db.execute('SELECT * FROM sessions WHERE id=?', (session_id,)).fetchone()
    if not sess or sess['type'] != 'gym' or sess['profile_id'] != _profile_id():
        db.close()
        return redirect(url_for('workout'))
    notes = sess['notes'] or ''
    routine_key = notes[len('routine:'):] if notes.startswith('routine:') else None
    routine = _GAYATHRI_ROUTINES.get(routine_key) if routine_key and routine_key != 'custom' else None
    lift_rows = db.execute('''
        SELECT sl.id AS lift_id, sl.exercise_id, sl.set_number, sl.reps, sl.weight_kg,
               e.name AS ex_name, e.muscle_group
        FROM session_lifts sl
        JOIN exercises e ON e.id = sl.exercise_id
        WHERE sl.session_id = ?
        ORDER BY (SELECT MIN(sl2.id) FROM session_lifts sl2
                  WHERE sl2.session_id = sl.session_id
                    AND sl2.exercise_id = sl.exercise_id),
                 sl.set_number
    ''', (session_id,)).fetchall()
    logged_by_exid = {}
    for r in lift_rows:
        eid = r['exercise_id']
        if eid not in logged_by_exid:
            logged_by_exid[eid] = []
        logged_by_exid[eid].append({
            'lift_id': r['lift_id'], 'set_number': r['set_number'],
            'reps': r['reps'], 'weight_kg': r['weight_kg']})
    exercises = []
    routine_ex_ids = set()
    _g_by_name = {ex['name']: ex for rtn in _GAYATHRI_ROUTINES.values() for ex in rtn['exercises']}
    if routine:
        for ex in routine['exercises']:
            row = db.execute('SELECT id FROM exercises WHERE name=? COLLATE NOCASE', (ex['name'],)).fetchone()
            if row:
                eid = row['id']
                routine_ex_ids.add(eid)
                exercises.append({**ex, 'exercise_id': eid,
                                  'sets_logged': logged_by_exid.get(eid, [])})
    for eid, sets in logged_by_exid.items():
        if eid not in routine_ex_ids:
            ex_row = db.execute('SELECT name, muscle_group FROM exercises WHERE id=?', (eid,)).fetchone()
            if ex_row:
                template = _g_by_name.get(ex_row['name'], {})
                exercises.append({
                    'exercise_id': eid, 'name': ex_row['name'], 'muscle_group': ex_row['muscle_group'],
                    'weighted': template.get('weighted', True), 'timed': template.get('timed', False),
                    'reps': template.get('reps', 8), 'sets': template.get('sets', 3),
                    'reps_range': template.get('reps_range', [6, 15]),
                    'sets_range': template.get('sets_range', [2, 4]),
                    'sets_logged': sets})
    in_session = {e['exercise_id'] for e in exercises}
    bank_scope = bank_scope_for_profile(_profile_id())
    picker_rows = db.execute(
        'SELECT e.id, e.name, COALESCE(cfg.muscle_group, e.muscle_group) AS muscle_group '
        'FROM exercises e '
        'LEFT JOIN exercise_bank_config cfg '
        'ON cfg.exercise_id = e.id AND cfg.bank_scope = ? '
        'WHERE COALESCE(cfg.is_enabled, 1) = 1 '
        'ORDER BY COALESCE(cfg.muscle_group, e.muscle_group), e.name',
        (bank_scope,)
    ).fetchall()
    db.close()
    picker_exs = []
    for r in picker_rows:
        if r['id'] in in_session:
            continue
        tmpl = _g_by_name.get(r['name'], {})
        picker_exs.append({
            'id': r['id'], 'name': r['name'], 'mg': r['muscle_group'],
            'weighted': tmpl.get('weighted', True), 'timed': tmpl.get('timed', False),
            'reps': tmpl.get('reps', 8), 'sets': tmpl.get('sets', 3),
            'reps_range': tmpl.get('reps_range', [6, 15]),
            'sets_range': tmpl.get('sets_range', [2, 4])})
    return render_template('workout_session.html', session=dict(sess), routine=routine,
                           routine_key=routine_key, exercises=exercises,
                           picker_exs_json=_json.dumps(picker_exs),
                           today=date_type.today().isoformat())

@app.route('/sessions')
def sessions():
    _d = date_type
    _td = timedelta
    rows = get_sessions_with_headlines(_profile_id())
    today = _d.today()
    for r in rows:
        d = _d.fromisoformat(r['date'])
        r['date_fmt'] = _fmt_date(r['date'])
        iso = d.isocalendar()
        r['week_group'] = f'''{iso[0]}-W{iso[1]:02d}'''
        monday = d - _td(days=d.weekday())
        sunday = monday + _td(days=6)
        days_ago = (today - monday).days
        if days_ago < 7:
            r['week_display'] = 'This week'
            continue
        if days_ago < 14:
            r['week_display'] = 'Last week'
            continue
        if monday.month == sunday.month:
            r['week_display'] = f'''{_DAYS[0]} {monday.day} – {_DAYS[6]} {sunday.day} {_MONTHS[monday.month - 1]} {monday.year if monday.year != today.year else ''}'''.strip()
            continue
        r['week_display'] = f'''{monday.day} {_MONTHS[monday.month - 1]} – {sunday.day} {_MONTHS[sunday.month - 1]}'''
    return render_template('sessions.html', sessions=rows)


@app.route('/cardio', methods=[ 'GET', 'POST'])
def cardio():
    date_val = _validate_date(request.args.get('date', '') or request.form.get('date', ''))
    if request.method == 'POST':
        ex_str = request.form.get('exercise_id', '').strip()
        if not ex_str.isdigit():
            return redirect(url_for('cardio', date=date_val))
        ex_id = int(ex_str)
        distance = _safe_float(request.form.get('distance_m'), None)
        duration_min = _safe_float(request.form.get('duration_min'), None)
        duration_s = int(duration_min * 60) if duration_min else None
        resistance = _safe_float(request.form.get('resistance'), None)
        speed = _safe_float(request.form.get('speed'), None)
        log_cardio_session(_profile_id(), date_val, ex_id,
                           distance_m=distance, duration_s=duration_s,
                           resistance=resistance, speed=speed)
        return redirect(url_for('dashboard'))
    return render_template('cardio.html', date_str=date_val, choices=get_cardio_choices(_profile_id()))


@app.route('/session/<int:session_id>')
def session_detail(session_id):
    (sess, lifts, duration_min) = get_session_detail_with_progression(session_id)
    if sess is None:
        return ('Session not found', 404)
    if sess['profile_id'] != _profile_id():
        abort(403)
    if sess['type'] == 'pilates':
        detail = get_pilates_session(session_id)
        if detail is None:
            return ('Session not found', 404)
        return render_template('pilates/pilates_session.html', session=sess, detail=detail)
    cardio = get_session_cardio(session_id) if sess['type'] in ('gym', 'cardio') else []
    swim_dist = None
    if sess['type'] == 'swim':
        db = get_db()
        rows = db.execute('SELECT distance_m, rep_distance_m, sets FROM swim_logs WHERE session_id = ? ORDER BY id', (session_id,)).fetchall()
        db.close()
        if rows:
            swim_dist = {
                'groups': [{'sets': r['sets'], 'rep_distance': r['rep_distance_m'], 'distance': r['distance_m']} for r in rows],
                'total': sum(r['distance_m'] for r in rows) }
    return render_template('session_detail.html', session=sess, lifts=lifts, cardio=cardio, swim_dist=swim_dist, duration_min=duration_min)


@app.route('/session/<int:session_id>/finish', methods=[ 'POST'])
def session_finish(session_id):
    '''Called by JS when user navigates away from session logging.'''
    db = get_db()
    sess = db.execute('SELECT profile_id FROM sessions WHERE id=?', (session_id,)).fetchone()
    if not sess or sess['profile_id'] != _profile_id():
        db.close()
        return ('', 403)
    db.execute('UPDATE sessions SET ended_at = ? WHERE id = ? AND ended_at IS NULL', (_datetime.utcnow().isoformat() + 'Z', session_id))
    db.commit()
    db.close()
    return ('', 204)


@app.route('/session/<int:session_id>/lift/<int:lift_id>/edit', methods=[ 'POST'])
def lift_edit(session_id, lift_id):
    """Inline set edit from session detail."""
    data = request.get_json(silent=True) or {}
    try:
        reps = int(data['reps'])
        weight_kg = float(data['weight_kg'])
    except (KeyError, ValueError):
        return _json.dumps({'error': 'invalid'}), 400, {'Content-Type': 'application/json'}
    db = get_db()
    sess = db.execute('SELECT profile_id FROM sessions WHERE id=?', (session_id,)).fetchone()
    if not sess or sess['profile_id'] != _profile_id():
        db.close()
        return _json.dumps({'error': 'forbidden'}), 403, {'Content-Type': 'application/json'}
    db.execute('UPDATE session_lifts SET reps = ?, weight_kg = ? WHERE id = ? AND session_id = ?',
               (reps, weight_kg, lift_id, session_id))
    db.commit()
    db.close()
    return _json.dumps({'ok': True, 'reps': reps, 'weight_kg': weight_kg}), 200, {'Content-Type': 'application/json'}


@app.route('/session/<int:session_id>/add_set', methods=[ 'POST'])
def add_set(session_id):
    """Add a set to an existing exercise in a session."""
    data = request.get_json(silent=True) or {}
    try:
        exercise_id = int(data['exercise_id'])
        reps = int(data['reps'])
        weight_kg = float(data['weight_kg'])
    except (KeyError, ValueError):
        return _json.dumps({'error': 'invalid'}), 400, {'Content-Type': 'application/json'}
    db = get_db()
    sess = db.execute('SELECT profile_id FROM sessions WHERE id=?', (session_id,)).fetchone()
    if not sess or sess['profile_id'] != _profile_id():
        db.close()
        return _json.dumps({'error': 'forbidden'}), 403, {'Content-Type': 'application/json'}
    next_set = db.execute('SELECT COALESCE(MAX(set_number), 0) + 1 FROM session_lifts WHERE session_id = ? AND exercise_id = ?',
                          (session_id, exercise_id)).fetchone()[0]
    try:
        lift_id = db.execute('INSERT INTO session_lifts (session_id, exercise_id, set_number, reps, weight_kg) VALUES (?,?,?,?,?)',
                             (session_id, exercise_id, next_set, reps, weight_kg)).lastrowid
        db.commit()
    except Exception as e:
        db.rollback()
        db.close()
        return _json.dumps({'error': str(e)}), 400, {'Content-Type': 'application/json'}
    db.close()
    return _json.dumps({'ok': True, 'lift_id': lift_id, 'set_number': next_set}), 201, {'Content-Type': 'application/json'}


@app.route('/session/<int:session_id>/delete', methods=[ 'POST'])
def session_delete(session_id):
    db = get_db()
    sess = db.execute('SELECT profile_id FROM sessions WHERE id=?', (session_id,)).fetchone()
    if not sess or sess['profile_id'] != _profile_id():
        db.close()
        abort(403)
    db.execute('DELETE FROM sessions WHERE id = ?', (session_id,))
    db.commit()
    db.close()
    return redirect(url_for('sessions'))


# ── GYM Exercise Bank: TRAIN screen ─────────────────────────────────────────
# Groups exercises by muscle_group with Gayathri-style accordion UI.
# Replaces the old /exercises and /exercise-bank routes for Arjun's profile.

_GYM_GROUP_ORDER = ['chest', 'shoulders', 'back', 'legs', 'core', 'arms', 'stability', 'muay_thai', 'cardio']
_GYM_GROUP_LABELS = {
    'chest': 'Chest', 'shoulders': 'Shoulders', 'back': 'Back',
    'legs': 'Legs', 'core': 'Core', 'arms': 'Arms', 'stability': 'Stability',
    'muay_thai': 'Muay Thai', 'cardio': 'Cardio',
}
# 'muay_thai' and 'stability' are kept in the order/label maps above so any
# historical row still resolves to a proper label, but no exercise lives in
# either group now: the Muay Thai drills were re-homed under cardio (function
# 'muay_thai') by migrations/migrate_muay_thai_under_cardio.py, and the two
# stability exercises are archived.
#
# There WAS a _GYM_ONE_TOUCH_GROUPS = {'muay_thai'} here, for a tap-to-log row
# the pre-rewrite Train page had. That flow went with the rewrite and nothing
# referenced the constant, which is how the drills ended up unreachable.
# /api/gym/quick-log survives it — see the note on that route.

# ── Muscle taxonomy (static, code-only — NO schema change) ───────────────────
# Three classes govern how a muscle behaves on the live Train page:
#   PRIMARY  — selectable as the day's muscle (pick -> function checklist).
#   CONSTANT — never selectable; always rendered as standing checklist strips
#              on every session (arms/core/shoulders), full function breakdown.
#   loggable-only — any group in neither list. It gets no picker tile and no
#              strip, so it is reachable ONLY from the databank. Note that
#              syncActiveMuscles() in train.html filters out CONSTANT muscles
#              but not these, so a set logged against one from elsewhere still
#              renders a full day-driver section. Nothing is in this class
#              today; adding a group here means accepting that.
_GYM_PRIMARY_MUSCLES = ['chest', 'back', 'legs', 'cardio']
_GYM_CONSTANT_MUSCLES = ['arms', 'core', 'shoulders']

# ── Coverage strip (Train page) ─────────────────────────────────────────────
# The single ordered list of lifting groups the coverage strip renders, every-
# session groups first. Cardio is deliberately absent: it is a separate
# activity reached by its own button, never a row in a lifting instrument.
#
# This is a third list alongside _GYM_PRIMARY_MUSCLES / _GYM_CONSTANT_MUSCLES
# rather than a reconciliation of them (REVIEW §2.10) — collapsing all three,
# plus gym_bank's mirrored _muscle_order()/_muscle_labels(), is its own
# change-set and would drag the databank page in with it.
_GYM_COVERAGE_ORDER = ['shoulders', 'arms', 'core', 'chest', 'back', 'legs']

# Default rest target per tier, in seconds. Heavier work earns longer: a T1
# main lift needs three minutes, an accessory ninety seconds. Overridable per
# exercise via engagement.rest_s.
_GYM_REST_BY_TIER = {1: 180, 2: 120, 3: 90, 4: 90, 5: 60}


def _scheme_of(e):
    from .accumulation import scheme_of
    return scheme_of(e)


def _train_bank_entry(e, fn, recency, bests):
    """One exercise as the Train page needs it.

    Widened from the original projection to carry what the redesigned page
    reads on every render, so the coverage strip and the exercise card need no
    extra round-trip: days_since (staleness readout), best_e1rm (the PR badge)
    and rest_s (the countdown target). days_since and best_e1rm are one GROUP
    BY each, computed once per page load; rest_s and bar_kg ride the existing
    engagement blob — the same place target_s already lives — so neither needs
    a schema change.
    """
    eng = _cardio_spec(e.get('engagement'))
    rec = recency.get(e['id']) or {}
    return {
        'id': e['id'], 'name': e['name'], 'tier': e['tier'],
        'tracking_type': e.get('tracking_type', 'weight_reps'),
        'function': fn['key'], 'function_label': fn['label'],
        'engagement': eng,
        'notes': e.get('notes'),
        'days_since': rec.get('days_since'),
        'last_day': rec.get('last_day'),
        'best_e1rm': bests.get(e['id']),
        'rest_s': _safe_int(eng.get('rest_s'), 0) or _GYM_REST_BY_TIER.get(e['tier'], 90),
        'bar_kg': _safe_float(eng.get('bar_kg'), 0.0) or None,
        # D70: the exercise's own ladder, as [sets, target] pairs (None = its tier's).
        'schemes': _scheme_of(e),
    }


@app.route('/train')
def train():
    """Live workout engine — a "working out right now" surface.

    Rewrite of the old browse-and-log Train page. On load we:
      - apply the lazy ~4 AM roll-over stamp (via get_live_session_state),
      - rehydrate today's open session (all logged sets + derived muscles +
        per-muscle function checklist + the current open exercise) so a phone
        refresh never loses confirmed sets, and
      - hand the frontend the full muscle -> function -> exercise bank so a new
        muscle group can be added mid-session without a round-trip.

    Every set is persisted the instant it's logged via /api/gym/log-set; there
    is no client-only workout state. Muscle groups are DERIVED from the sets
    logged against the session, not stored on it."""
    tree = get_gym_bank_grouped()

    # Flatten bank into a JSON-friendly shape for the live picker. Only enabled,
    # non-archived, non-Fa-Jin (tier != 4) exercises are loggable in the engine.
    recency = get_exercise_recency()
    bests = get_e1rm_bests()

    bank = []
    for group in tree:
        functions = []
        for fn in group['functions']:
            exs = [
                _train_bank_entry(e, fn, recency, bests)
                for e in fn['exercises']
                if e.get('is_enabled') and not e.get('archived_at') and e['tier'] != 4
            ]
            if exs:
                functions.append({'key': fn['key'], 'label': fn['label'], 'exercises': exs})
        if functions:
            bank.append({'key': group['key'], 'label': group['label'], 'functions': functions})

    # Fa Jin (tier 4) exercises are deliberately kept OUT of the main `bank`
    # picker above. They surface only as a contextual recommendation popup:
    # when a T1-T3 exercise is selected, the frontend offers the Fa Jin that
    # pairs with that muscle+function. Hand the frontend a flat lookup here.
    # Run Fa Jin through the same projection as everything else. Since the
    # rewrite a Fa Jin is a first-class current exercise logged through the
    # normal path, so without this its card reads "LAST NEVER" however recently
    # it was done, and a timed one falls back to a generic 60s target instead of
    # its own engagement.target_s.
    fajin = []
    for group in tree:
        for fn in group['functions']:
            for e in fn['exercises']:
                if e['tier'] == 4 and e.get('is_enabled') and not e.get('archived_at'):
                    entry = _train_bank_entry(e, fn, recency, bests)
                    entry['muscle_group'] = group['key']
                    entry['muscle_label'] = group['label']
                    fajin.append(entry)

    # Coverage strip: one row per lifting group, standing goals first, each
    # carrying its functions and how stale each one is. Folded here from the
    # per-exercise recency map rather than queried again — a function is as
    # fresh as its freshest exercise, a group as fresh as its freshest function.
    by_key = {g['key']: g for g in bank}
    coverage = []
    for mkey in _GYM_COVERAGE_ORDER:
        grp = by_key.get(mkey)
        if not grp:
            # Still render the row. A group whose exercises are all Fa Jin,
            # disabled or archived produces no `bank` entry, and skipping it
            # here silently dropped it from the one instrument whose whole job
            # is "what have I not hit" — REVIEW §1.5 in reduced form.
            coverage.append({
                'key': mkey, 'label': _GYM_GROUP_LABELS.get(mkey, mkey.title()),
                'every_session': mkey in _GYM_CONSTANT_MUSCLES,
                'days_since': None, 'functions': [],
            })
            continue
        fns = []
        for fn in grp['functions']:
            ds = [x['days_since'] for x in fn['exercises'] if x['days_since'] is not None]
            fns.append({'key': fn['key'], 'label': fn['label'],
                        'days_since': min(ds) if ds else None,
                        'n_exercises': len(fn['exercises'])})
        gds = [f['days_since'] for f in fns if f['days_since'] is not None]
        coverage.append({
            'key': grp['key'], 'label': grp['label'],
            'every_session': mkey in _GYM_CONSTANT_MUSCLES,
            'days_since': min(gds) if gds else None,
            'functions': fns,
        })

    live = get_live_session_state()
    total_enabled = sum(g['active_count'] for g in tree)
    taxonomy = {'primary': _GYM_PRIMARY_MUSCLES,
                'constant': _GYM_CONSTANT_MUSCLES,
                'coverage': _GYM_COVERAGE_ORDER}
    # Cockpit UI (docs/PLAN-cockpit-train.md §1): ?ui=cockpit sets the cookie,
    # ?ui=classic clears it. Same URL either way, so sw.js keeps one copy.
    ui = request.args.get('ui')
    cockpit = ui == 'cockpit' or (ui != 'classic' and request.cookies.get('train_ui') == 'cockpit')
    resp = make_response(render_template(
        'train_cockpit.html' if cockpit else 'train.html',
        bank=bank, live=live, fajin=fajin, taxonomy=taxonomy, coverage=coverage,
        total_enabled=total_enabled,
        recent_sessions=get_recent_sessions() if cockpit else [],
        actual_today=training_today()))   # R1: the 4 AM training day, as every server path uses
    if ui == 'cockpit':
        resp.set_cookie('train_ui', 'cockpit', max_age=400 * 86400, samesite='Lax', secure=request.is_secure)
    elif ui == 'classic':
        resp.delete_cookie('train_ui')
    return resp


@app.route('/api/gym/exercise/<int:exercise_id>/schemes', methods=['GET', 'POST'])
def api_gym_exercise_schemes(exercise_id):
    """The bank's scheme editor (D70). GET: the grid, the tier default, what is
    on, and banked passes per cell at the working weight. POST {schemes: [...]}
    saves a per-exercise override into engagement.schemes; null, or the tier's
    own slice, removes it. Passes are recounted from the raw sets, so nothing
    is deleted when a rung leaves the ladder."""
    from .accumulation import scheme_editor, parse_scheme, rungs, schema_kind, MIN_RUNGS
    ex = get_gym_exercise(exercise_id)
    if not ex:
        return {'ok': False, 'error': 'No such exercise'}, 404
    tt = ex.get('tracking_type') or 'weight_reps'
    if schema_kind(ex.get('tier'), tt, ex.get('muscle_group')) != 'ladder':
        return {'ok': False, 'error': 'This exercise has no scheme ladder'}, 400
    if request.method == 'POST':
        data = request.get_json(silent=True) or {}
        raw = data.get('schemes')
        eng = dict(ex.get('engagement') or {})
        if raw is None:
            eng.pop('schemes', None)
        else:
            sc = parse_scheme(raw, tt)
            if not sc or len(sc) < MIN_RUNGS:
                return {'ok': False, 'error': 'Keep at least %d schemes on the ladder' % MIN_RUNGS}, 400
            if sc == rungs(ex.get('tier'), tt):
                eng.pop('schemes', None)          # same as the tier: no override
            else:
                from .accumulation import rung_label
                eng['schemes'] = [rung_label(p, tt) for p in sc]
        ok, err = gym_update_exercise(exercise_id, engagement=eng)
        if not ok:
            return {'ok': False, 'error': err}, 400
        ex = get_gym_exercise(exercise_id)
    return {'ok': True, 'editor': scheme_editor(ex)}


@app.route('/api/gym/exercise/<int:exercise_id>', methods=['POST'])
def api_gym_exercise_update(exercise_id):
    """Update a gym exercise's metadata. Accepts tracking_type / sort_order /
    archived_at in addition to the original fields — gym_update_exercise
    whitelists them and keeps the deprecated is_weighted flag in sync."""
    data = request.get_json(silent=True) or {}
    # Only forward known keys; ignore anything unexpected the client sends.
    try:
        ok, err = gym_update_exercise(exercise_id, **data)
    except Exception as e:  # never leak an opaque 500 to the client
        return {'ok': False, 'error': f'Unexpected error: {e}'}, 400
    if not ok:
        return {'ok': False, 'error': err}, 400
    return {'ok': True}


@app.route('/api/gym/exercise/<int:exercise_id>', methods=['DELETE'])
def api_gym_exercise_delete(exercise_id):
    """Hard delete — refused with 409 if the exercise has logged history.
    The UI must offer Archive in that case; the API enforces it regardless."""
    ok, err = gym_delete_exercise(exercise_id)
    if not ok:
        # 409 Conflict when it has history; 404 when it doesn't exist.
        status = 404 if err == 'Exercise not found.' else 409
        return {'ok': False, 'error': err}, status
    return {'ok': True}


@app.route('/api/gym/exercise/<int:exercise_id>/archive', methods=['POST'])
def api_gym_exercise_archive(exercise_id):
    """Archive / unarchive. Body: {archived: true|false}."""
    data = request.get_json(silent=True) or {}
    if bool(data.get('archived', True)):
        gym_archive_exercise(exercise_id)
    else:
        gym_unarchive_exercise(exercise_id)
    return {'ok': True}


@app.route('/api/gym/exercise/reorder', methods=['POST'])
def api_gym_exercise_reorder():
    """Persist a new sort_order for exercises within one function.
    Body: {function: <key|null>, order: [id, id, ...]}."""
    data = request.get_json(silent=True) or {}
    order = data.get('order') or []
    if not isinstance(order, list) or not all(isinstance(i, int) for i in order):
        return {'ok': False, 'error': 'order must be a list of exercise ids'}, 400
    ok, err = gym_reorder_function(data.get('function'), order)
    if not ok:
        return {'ok': False, 'error': err}, 400
    return {'ok': True}


@app.route('/api/gym/functions', methods=['GET', 'POST'])
def api_gym_functions():
    """GET: list all function rows. POST: add one
    ({muscle_group, key, label, sort_order?})."""
    if request.method == 'GET':
        return {'functions': get_gym_functions()}
    data = request.get_json(silent=True) or {}
    ok, err = gym_add_function(
        muscle_group=data.get('muscle_group', ''),
        key=data.get('key', ''),
        label=data.get('label', ''),
        sort_order=(_safe_int(data.get('sort_order'), None) if data.get('sort_order') not in (None, '') else None),
    )
    if not ok:
        return {'ok': False, 'error': err}, 400
    return {'ok': True}


@app.route('/api/gym/exercise/add', methods=['POST'])
def api_gym_exercise_add():
    """Add a new gym exercise."""
    data = request.get_json(silent=True) or {}
    try:
        ok, err = gym_add_exercise(
            name=data.get('name', ''),
            tier=_safe_int(data.get('tier'), 2),
            muscle_group=data.get('muscle_group', ''),
            function=data.get('function') or None,
            is_enabled=bool(data.get('is_enabled', True)),
            notes=data.get('notes') or None,
            tracking_type=data.get('tracking_type') or 'weight_reps',
            sort_order=_safe_int(data.get('sort_order'), 0),
            exercise_class=data.get('exercise_class') or 'strength',
        )
    except Exception as e:  # never leak an opaque 500 to the client
        return {'ok': False, 'error': f'Unexpected error: {e}'}, 400
    if not ok:
        return {'ok': False, 'error': err}, 400
    return {'ok': True}


@app.route('/api/gym/exercise/<int:exercise_id>/toggle', methods=['POST'])
def api_gym_exercise_toggle(exercise_id):
    """Toggle enabled/disabled."""
    data = request.get_json(silent=True) or {}
    gym_set_enabled(exercise_id, bool(data.get('enabled', True)))
    return {'ok': True}


# Legacy redirect — old /exercises URL points to /train now
@app.route('/exercises')
def exercises():
    """Legacy URL for the exercise bank: the databank page, not Train."""
    return redirect(url_for('exercise_db'))



@app.route('/session/log')
def session_log():
    """Legacy redirect — old /session/log URL now points to the live Train engine."""
    return redirect(url_for('train'))


@app.route('/api/gym/history/<int:exercise_id>')
def api_gym_history(exercise_id):
    """Return the last several logged sets for an exercise (for list + chart)."""
    from .gym_bank import get_gym_history
    history = get_gym_history(exercise_id, limit=8)
    return {'history': history}





def _tracking_type_for(exercise_id):
    """Fetch an exercise's tracking_type, or None if the exercise is unknown.

    Returning a default for a missing exercise used to let a bad id through to
    an INSERT that then tripped the foreign key and surfaced as an opaque 500,
    which the client read as a transient failure and retried forever.
    """
    ex = get_gym_exercise(exercise_id)
    if not ex:
        return None
    return ex.get('tracking_type') or 'weight_reps'


# Sanity ceilings. These are not a training opinion — they exist so a fat-finger
# or a rogue client can't write a number that then wrecks every chart and PR
# readout downstream.
_MAX_WEIGHT_KG = 1000
_MAX_REPS = 1000
_MAX_DURATION_S = 24 * 60 * 60
_MAX_DISTANCE_M = 1000 * 1000
_MAX_SETTING_LEN = 60


def _cardio_spec(engagement):
    """Normalise an exercise's engagement column into a dict. Cardio exercises
    store their per-activity field spec here, e.g.
    {"duration": true, "distance": "m", "setting": true}. Tolerates a JSON
    string, an already-parsed dict, or None/blank."""
    if isinstance(engagement, dict):
        return engagement
    if not engagement:
        return {}
    try:
        return _json.loads(engagement)
    except (ValueError, TypeError):
        return {}


@app.route('/api/gym/log-set', methods=['POST'])
def api_gym_log_set():
    """Log one set for the live workout engine (§5).

    Resolves today's open session via get_or_create_today_gym_session() (no
    separate Start step), persists the set immediately via log_gym_set, and
    returns enough state to update workout-so-far + the function checklist
    without a full reload.

    Request: {exercise_id, weight_kg?, reps?, duration_s?, successful=true}.
    Fields present per tracking_type:
      weight_reps -> weight_kg + reps       reps -> reps
      weight_time -> weight_kg + duration_s  time -> duration_s
    Response: {ok, id, workout_so_far, checklist}. On failure returns a non-2xx
    so the client shows the failed ✓ state and retries (§6) — a confirmed set is
    never silently dropped."""
    data = request.get_json(silent=True) or {}
    exercise_id = _safe_int(data.get('exercise_id'), 0)
    if not exercise_id:
        return {'ok': False, 'error': 'Missing exercise_id'}, 400

    tt = _tracking_type_for(exercise_id)
    if tt is None:
        # 404, not 500: a stale tab pointing at a deleted exercise should tell
        # the user so, not sit in the client's retry loop.
        return {'ok': False, 'error': 'Exercise not found'}, 404

    weight_kg = _safe_float(data.get('weight_kg'), 0.0)
    reps = _safe_int(data.get('reps'), 0)
    duration_s = _safe_int(data.get('duration_s'), 0) or None
    distance_m = _safe_int(data.get('distance_m'), 0) or None
    setting = (data.get('setting') or '').strip()[:_MAX_SETTING_LEN] or None
    successful = bool(data.get('successful', True))

    # Reject nonsense outright rather than storing it. Negatives are always a
    # client bug; the ceilings catch a mistyped extra digit.
    if not (0 <= weight_kg <= _MAX_WEIGHT_KG):
        return {'ok': False, 'error': 'weight out of range'}, 400
    if not (0 <= reps <= _MAX_REPS):
        return {'ok': False, 'error': 'reps out of range'}, 400
    if duration_s is not None and not (0 < duration_s <= _MAX_DURATION_S):
        return {'ok': False, 'error': 'duration out of range'}, 400
    if distance_m is not None and not (0 < distance_m <= _MAX_DISTANCE_M):
        return {'ok': False, 'error': 'distance out of range'}, 400

    # Per-tracking-type minimum validity so we never persist an empty set.
    if tt in ('weight_reps', 'reps') and reps <= 0:
        return {'ok': False, 'error': 'reps required'}, 400
    if tt in ('time', 'weight_time', 'cardio') and not duration_s:
        return {'ok': False, 'error': 'duration required'}, 400

    # Optional back-dated logging: a past training day from the Train date
    # header. Absent/empty -> today (live path unchanged). Future/garbage -> 400.
    raw_date = (data.get('date') or '').strip()
    day = _valid_training_day(raw_date) if raw_date else None
    if raw_date and day is None:
        return {'ok': False, 'error': 'Invalid or future date'}, 400

    # Offline outbox (logic/shared/session-model.md): `client_id` makes the call
    # idempotent, `client_ts` (epoch ms) is when the set was actually lifted, so
    # a set synced minutes or hours later keeps its place in the chronology and
    # lands on the training day it belongs to, even across the 4 AM rollover.
    from .programs import ensure_schema
    import re as _re
    ensure_schema()
    client_id = str(data.get('client_id') or '').strip()
    client_id = client_id if _re.fullmatch(r'[A-Za-z0-9_-]{8,64}', client_id) else None
    recorded_at = None
    if client_id:
        from .gym_bank import _gym_db
        conn = _gym_db()
        dup = conn.execute("SELECT id FROM gym_progression WHERE client_id = ?", (client_id,)).fetchone()
        conn.close()
        if dup:
            live = get_live_session_state(day)
            return {'ok': True, 'id': dup['id'], 'duplicate': True,
                    'workout_so_far': live, 'checklist': live['muscles']}
        import time as _time
        from datetime import timezone as _tz
        from .gym_bank import ROLLOVER_HOUR as _RH
        ts = _safe_float(data.get('client_ts'), 0.0) / 1000.0
        now = _time.time()
        if ts and (now - 48 * 3600) <= ts <= (now + 120) and not day:
            local = _datetime.fromtimestamp(ts)                      # process TZ = Melbourne
            t_day = (local - timedelta(hours=_RH)).date().isoformat()
            today_ = training_today()
            if t_day <= today_:                                      # a clock ahead of ours never opens tomorrow
                if t_day != today_:
                    day = t_day                                      # queued before the rollover
                recorded_at = _datetime.fromtimestamp(ts, _tz.utc).strftime('%Y-%m-%d %H:%M:%S')

    try:
        session_id = get_or_create_today_gym_session(day)
        # Back-dated sets must carry a recorded_at inside the target training
        # day; otherwise every recorded_at-grouped view (undo, PREV column, week
        # board) files them under today. D56: 2 PM plus one second per set
        # already in the session, so they stay strictly ordered instead of
        # sharing a timestamp and relying on the `id` tie-break.
        if recorded_at is None and day:
            from .gym_bank import backdate_stamp, _gym_db as _db
            _c = _db()
            _r = _c.execute("SELECT COUNT(*) AS n, MAX(recorded_at) AS last FROM gym_progression "
                            "WHERE session_id = ?", (session_id,)).fetchone()
            _c.close()
            recorded_at = backdate_stamp(day, _r['n'], after=_r['last'])
        log_id = log_gym_set(
            exercise_id, weight_kg, reps, sets=1, successful=successful,
            session_id=session_id, duration_s=duration_s,
            distance_m=distance_m, setting=setting, recorded_at=recorded_at,
            client_id=client_id,
        )
        live = get_live_session_state(day)
    except Exception as e:
        return {'ok': False, 'error': f'Could not save the set: {e}'}, 500
    return {'ok': True, 'id': log_id, 'day': day or training_today(),
            'workout_so_far': live, 'checklist': live['muscles']}


@app.route('/api/gym/log-set/undo', methods=['POST'])
def api_gym_log_set_undo():
    """Walk back the last set for an exercise today (§5), then return the
    refreshed live state so workout-so-far + checklist update in place."""
    data = request.get_json(silent=True) or {}
    exercise_id = _safe_int(data.get('exercise_id'), 0)
    if not exercise_id:
        return {'ok': False, 'error': 'Missing exercise_id'}, 400
    raw_date = (data.get('date') or '').strip()
    day = _valid_training_day(raw_date) if raw_date else None
    if raw_date and day is None:
        return {'ok': False, 'error': 'Invalid or future date'}, 400
    # Scope the undo to the day's live session so it can never reach back into an
    # earlier session that happens to fall on the same day — and, for a
    # back-dated day, can never reach today's session.
    live = get_live_session_state(day)
    removed = undo_last_today(exercise_id, session_id=live.get('session_id'), day=day)
    if removed:
        live = get_live_session_state(day)
    return {'ok': True, 'removed': removed,
            'workout_so_far': live, 'checklist': live['muscles']}


@app.route('/api/gym/live-session')
def api_gym_live_session():
    """Live-session state for rehydrate on load/refresh (§4.5).
    Applies the ~4 AM lazy roll-over stamp (inside get_live_session_state).
    Optional ?date=YYYY-MM-DD rehydrates a past training day (Train date header);
    absent -> today. A future/garbage date returns the empty-today state rather
    than erroring, so a stale tab can never wedge the rehydrate."""
    raw_date = request.args.get('date', '').strip()
    day = _valid_training_day(raw_date) if raw_date else None
    return get_live_session_state(day)


@app.route('/api/gym/tracks')
def api_gym_tracks():
    """Rung tracks for several exercises at once (?ids=1,2,3, at most 12), for
    the cockpit's accumulation sequencer: one request on gym Wi-Fi instead of
    one per row. Same exercise_track() as the prefill, counting the day's
    working sets, with the same ?date= contract (docs/PLAN-cockpit-train.md §6)."""
    from .accumulation import exercise_track
    try:
        ids = list(dict.fromkeys(int(x) for x in request.args.get('ids', '').split(',') if x.strip()))[:12]
    except ValueError:
        return {'ok': False, 'error': 'ids must be numbers'}, 400
    raw_date = request.args.get('date', '').strip()
    before = _valid_training_day(raw_date) if raw_date else None
    if raw_date and before is None:
        return {'ok': False, 'error': 'Invalid or future date'}, 400
    sets = get_live_session_state(before).get('sets') or []
    tracks = {}
    for i in ids:
        ex = get_gym_exercise(i)
        if not ex:
            continue
        today = [s for s in sets if s['exercise_id'] == i and s.get('phase') not in ('warm', None)]
        tracks[str(i)] = exercise_track(ex, today, before_day=before, prefer_next=True)
    return {'ok': True, 'tracks': tracks}


@app.route('/api/gym/exercise/<int:exercise_id>/prefill')
def api_gym_exercise_prefill(exercise_id):
    """Pre-fill payload when an exercise opens (§3): most-recent set (drives the
    pre-filled working set) + best recent set (reference only)."""
    ex = get_gym_exercise(exercise_id)
    if not ex:
        return {'ok': False, 'error': 'Exercise not found'}, 404
    pf = get_exercise_prefill(exercise_id)
    # The PREV column of the set table. Fetched per exercise on open rather
    # than for all ~50 up front, so page load is unchanged. ?date= aligns the
    # PREV outing with the day being logged (the newest outing strictly before
    # it), not before today.
    raw_date = request.args.get('date', '').strip()
    before = _valid_training_day(raw_date) if raw_date else None
    prev = get_previous_session_sets(exercise_id, before=before)
    # Rung track + suggestion for the card (D32), counting today's WORKING sets.
    from .accumulation import exercise_track
    live = get_live_session_state(before)
    today = [s for s in (live.get('sets') or [])
             if s['exercise_id'] == exercise_id and s.get('phase') not in ('warm', None)]
    track = exercise_track(ex, today, before_day=before, prefer_next=True)
    return {'ok': True, 'track': track,
            'tracking_type': ex.get('tracking_type', 'weight_reps'),
            'name': ex.get('name'),
            'engagement': _cardio_spec(ex.get('engagement')),
            'most_recent': pf['most_recent'],
            'best_recent': pf['best_recent'],
            'previous_session': prev}


@app.route('/api/gym/set/delete', methods=['POST'])
def api_gym_set_delete():
    """Remove one specific set from the day's live session (today, or `date`).

    The redesigned Train page deletes by set id rather than by recency: its set
    table shows every set of the current exercise, and the one you want gone is
    usually not the newest by the time you notice it. Membership of today's
    live session is re-checked here, so the endpoint cannot be used to prune
    arbitrary history.

    Response mirrors /api/gym/log-set: {ok, removed, workout_so_far, checklist}
    so the client re-renders from server state rather than guessing.
    """
    data = request.get_json(silent=True) or {}
    set_id = _safe_int(data.get('set_id'), 0)
    if not set_id:
        return {'ok': False, 'error': 'Missing set_id'}, 400

    # Back-dated logging: the Train date header can show a PAST training day,
    # and its set table offers the same delete button. Before this took a date
    # the membership check below ran against TODAY's session, so deleting a
    # set on a past day 404'd ("not in today's session") — or, with no session
    # today, "No live session today". Same date contract as /api/gym/log-set:
    # absent/empty -> today, future/garbage -> 400.
    raw_date = (data.get('date') or '').strip()
    day = _valid_training_day(raw_date) if raw_date else None
    if raw_date and day is None:
        return {'ok': False, 'error': 'Invalid or future date'}, 400

    live = get_live_session_state(day)
    if not live.get('session_id'):
        return {'ok': False, 'error': 'No session on that day' if day else 'No live session today'}, 404
    # 404, not 403: a stale tab pointing at an already-removed set should be
    # told so rather than left retrying.
    if not any(s['id'] == set_id for s in (live.get('sets') or [])):
        return {'ok': False, 'error': 'That set is not in that day\'s session' if day
                else 'That set is not in today\'s session'}, 404

    try:
        removed = delete_gym_set(set_id, session_id=live['session_id'])
    except Exception as e:
        return {'ok': False, 'error': f'Could not remove the set: {e}'}, 500

    fresh = get_live_session_state(day)
    return {'ok': True, 'removed': removed,
            'workout_so_far': fresh, 'checklist': fresh['muscles']}


@app.route('/train/past')
def train_past():
    """The past-session composer (D57).

    A transcription surface, deliberately separate from /train: /train is
    "working out right now" and carries a live session, an outbox, a rest timer
    and a service worker. Entering a workout you did on Tuesday shares none of
    that — it only needs the bank and a date.

    The page gets a flat, minimal bank: id, name, group, tier and tracking_type
    for every loggable (enabled, non-archived) exercise. Fa Jin (tier 4) IS
    included here, unlike /train's picker, because a past session may well have
    had one and there is no "recommend a primer" flow to keep it out of.
    """
    tree = get_gym_bank_grouped()
    groups, by_id = [], {}
    for group in tree:
        exs = []
        for fi, fn in enumerate(group['functions']):
            for ei, e in enumerate(fn['exercises']):
                if not e.get('is_enabled') or e.get('archived_at'):
                    continue
                eng = e.get('engagement') or {}
                row = {'id': e['id'], 'name': e['name'], 'tier': e['tier'],
                       'group': group['key'], 'group_label': group['label'],
                       'function': fn['key'] or '', 'function_label': fn['label'] or '',
                       'tracking_type': e.get('tracking_type') or 'weight_reps',
                       # Cardio machines say which extra fields they take (distance,
                       # setting); timed work may carry a default length (target_s).
                       'distance': bool(eng.get('distance')) if isinstance(eng, dict) else False,
                       'setting': bool(eng.get('setting')) if isinstance(eng, dict) else False,
                       'target_s': (eng.get('target_s') if isinstance(eng, dict) else None),
                       '_order': (fi, ei)}
                exs.append(row)
                by_id[e['id']] = row
        if exs:
            # Lifts read best by tier; cardio by the bank's own function order,
            # so machines come first and the Muay Thai functions stay together.
            if group['key'] == 'cardio':
                exs.sort(key=lambda r: r['_order'])
            else:
                exs.sort(key=lambda r: (r['tier'], r['name']))
            for r in exs:
                r.pop('_order', None)
            groups.append({'key': group['key'], 'label': group['label'], 'exercises': exs})
    return render_template('train_past.html', groups=groups,
                           exercises=list(by_id.values()),
                           actual_today=training_today())   # R1: the 4 AM training day, as every server path uses


# ── Past-session composer (D57, docs/PLAN-past-session-composer.md) ─────────
# Ceilings for a back-filled receipt. These are not the per-set ceilings above
# (which guard the VALUE of one set); these guard how many rows one request can
# write, because a line expands to `sets` rows and a typo would otherwise be an
# unbounded insert.
_MAX_BACKFILL_SETS_PER_LINE = 20
_MAX_BACKFILL_LINES = 60


@app.route('/api/gym/session/backfill', methods=['POST'])
def api_gym_session_backfill():
    """Write a whole past session in one call, then finish and stamp it.

    The composer posts STRUCTURED lines, never prose (D57): the client parses
    the text and renders the receipt, and what it renders is exactly what it
    sends. A server-side re-parse would be a second grammar that could drift
    from the preview, which is the one failure the two-pane editor must not
    have. /api/import-history keeps its own parser for the bulk/CLI path.

    Request:
      {date: 'YYYY-MM-DD',
       lines: [{exercise_id, sets, reps?, weight_kg?, duration_s?}, ...],
       replace: false}

    Each line expands to `sets` INDIVIDUAL rows — the modern shape. The legacy
    import_history rows (session_id NULL, bare date, sets collapsed into one
    row) are why gym_bank still carries COALESCE(sets, 1) and the
    length(recorded_at) <= 10 branch; nothing written from here adds to that.

    One call rather than N x /api/gym/log-set, for two reasons: a half-written
    past session is worse than none, and N calls would re-stamp N times instead
    of once at the end.
    """
    from .gym_bank import backdate_stamp, _gym_db
    from .programs import ensure_schema, stamp_session, restamp_from, get_plan, save_plan

    data = request.get_json(silent=True) or {}
    raw_date = (data.get('date') or '').strip()
    day = _valid_training_day(raw_date) if raw_date else None
    if day is None:
        return {'ok': False, 'error': 'A past date is required'}, 400
    if day == training_today():
        # Today is the live path. Letting the composer rewrite today would mean
        # a `replace` that silently deletes a session in progress.
        return {'ok': False, 'error': 'Use the Train page to log today'}, 400

    raw_lines = data.get('lines')
    if not isinstance(raw_lines, list) or not raw_lines:
        return {'ok': False, 'error': 'No lines to save'}, 400
    if len(raw_lines) > _MAX_BACKFILL_LINES:
        return {'ok': False, 'error': f'Too many lines (max {_MAX_BACKFILL_LINES})'}, 400

    # ── Validate every line BEFORE writing anything ────────────────────────
    parsed, errors = [], []
    for i, raw in enumerate(raw_lines):
        if not isinstance(raw, dict):
            errors.append(f'line {i + 1}: not an object')
            continue
        ex_id = _safe_int(raw.get('exercise_id'), 0)
        tt = _tracking_type_for(ex_id) if ex_id else None
        if tt is None:
            errors.append(f'line {i + 1}: unknown exercise')
            continue
        n_sets = _safe_int(raw.get('sets'), 0)
        if not (0 < n_sets <= _MAX_BACKFILL_SETS_PER_LINE):
            errors.append(f'line {i + 1}: sets must be 1-{_MAX_BACKFILL_SETS_PER_LINE}')
            continue
        reps = _safe_int(raw.get('reps'), 0)
        weight = _safe_float(raw.get('weight_kg'), 0.0)
        dur = _safe_int(raw.get('duration_s'), 0) or None
        if not (0 <= weight <= _MAX_WEIGHT_KG):
            errors.append(f'line {i + 1}: weight out of range')
            continue
        if not (0 <= reps <= _MAX_REPS):
            errors.append(f'line {i + 1}: reps out of range')
            continue
        if dur is not None and not (0 < dur <= _MAX_DURATION_S):
            errors.append(f'line {i + 1}: duration out of range')
            continue
        if tt in ('weight_reps', 'reps') and reps <= 0:
            errors.append(f'line {i + 1}: reps required')
            continue
        if tt in ('time', 'weight_time', 'cardio') and not dur:
            errors.append(f'line {i + 1}: duration required')
            continue
        # Cardio machines also carry distance + a free-text setting (same caps
        # as /api/gym/log-set). Anything else ignores them.
        distance_m = setting = None
        if tt == 'cardio':
            distance_m = _safe_int(raw.get('distance_m'), 0) or None
            setting = (str(raw.get('setting') or '')).strip()[:_MAX_SETTING_LEN] or None
            if distance_m is not None and not (0 < distance_m <= _MAX_DISTANCE_M):
                errors.append(f'line {i + 1}: distance out of range')
                continue
            reps, weight = 0, 0.0
        parsed.append({'exercise_id': ex_id, 'sets': n_sets, 'reps': reps,
                       'weight_kg': weight, 'duration_s': dur,
                       'distance_m': distance_m, 'setting': setting})
    if errors:
        return {'ok': False, 'error': 'Nothing was saved — ' + errors[0],
                'errors': errors}, 400

    replace = bool(data.get('replace'))
    ensure_schema()

    try:
        session_id = get_or_create_today_gym_session(day)
        conn = _gym_db()
        try:
            last = None
            if replace:
                conn.execute("DELETE FROM gym_progression WHERE session_id = ?", (session_id,))
                start_n = 0
            else:
                _r = conn.execute(
                    "SELECT COUNT(*) AS n, MAX(recorded_at) AS last FROM gym_progression WHERE session_id = ?",
                    (session_id,)).fetchone()
                start_n, last = _r['n'], _r['last']
            n = start_n
            written = 0
            for line in parsed:
                for _ in range(line['sets']):
                    conn.execute(
                        "INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, "
                        "successful, session_id, duration_s, distance_m, setting, recorded_at) "
                        "VALUES (?, ?, 1, ?, 1, ?, ?, ?, ?, ?)",
                        (line['exercise_id'], line['weight_kg'], line['reps'], session_id,
                         line['duration_s'], line['distance_m'], line['setting'],
                         (last := backdate_stamp(day, n, after=last))))
                    n += 1
                    written += 1
            conn.commit()
        finally:
            conn.close()

        # Finish + stamp, exactly as /api/gym/session/finish does: a past
        # session is over by definition, and the stamp is what gives its sets a
        # `phase` (so warm-ups never bank passes, D38) and the session a `kind`.
        end_gym_session(session_id)
        live = get_live_session_state(day)
        groups_seen = ((live.get('program') or {}).get('groups') or [])[:2]
        if get_plan(day) is None and len(groups_seen) == 2:
            save_plan({'groups': groups_seen, 'lifts': {}, 'skips': [], 'auto': True}, day)
        stamp_session(session_id)

        # D58: every LATER session's learned-recovery event was computed from a
        # fatigue model that did not know about this one.
        restamped = restamp_from(day)
    except Exception as e:
        return {'ok': False, 'error': f'Could not save the session: {e}'}, 500

    fresh = get_live_session_state(day)
    return {'ok': True, 'day': day, 'session_id': session_id,
            'sets_written': written, 'restamped': len(restamped),
            'workout_so_far': fresh, 'checklist': fresh['muscles']}


@app.route('/api/gym/session/backfill', methods=['GET'])
def api_gym_session_backfill_get():
    """Load a past day's session back into the composer as lines.

    Consecutive sets of the same exercise at the same weight/reps fold into one
    line, which is how the receipt reads them out and how they were typed in.
    Going back to an exercise later starts a new line (D17: grouping is only
    allowed for CONSECUTIVE sets).
    """
    raw_date = (request.args.get('date') or '').strip()
    day = _valid_training_day(raw_date) if raw_date else None
    if day is None:
        return {'ok': False, 'error': 'A past date is required'}, 400

    live = get_live_session_state(day)
    lines = []
    for s in (live.get('sets') or []):
        key = (s['exercise_id'], s.get('weight_kg'), s.get('reps'), s.get('duration_s'),
               s.get('distance_m'), s.get('setting'))
        if lines and lines[-1]['_key'] == key:
            lines[-1]['sets'] += 1
            continue
        lines.append({'_key': key, 'exercise_id': s['exercise_id'],
                      'name': s.get('exercise_name'), 'sets': 1,
                      'reps': s.get('reps'), 'weight_kg': s.get('weight_kg'),
                      'duration_s': s.get('duration_s'),
                      'distance_m': s.get('distance_m'), 'setting': s.get('setting'),
                      'tracking_type': s.get('tracking_type')})
    for l in lines:
        l.pop('_key', None)
    return {'ok': True, 'day': day, 'session_id': live.get('session_id'), 'lines': lines}


# ── Program endpoints (logic/programs/cycle/session-flow.md) ─────────────
def _req_day(data):
    raw = (data.get('date') or '').strip()
    if not raw:
        return None, None
    d = _valid_training_day(raw)
    return (d, None) if d else (None, ({'ok': False, 'error': 'Invalid or future date'}, 400))


@app.route('/api/gym/plan', methods=['POST'])
def api_gym_plan():
    """Save the day plan: {groups: [g1, g2], lifts: {group: exercise_id},
    fj?: {group: exercise_id}, skips?: ['fj1'|'fj2'], closed?: [step],
    p2?: {t2: exercise_id, goals: {sh|ar|co: exercise_id}}, date?}. Two DISTINCT
    cycle groups; the order is slot order. Seeds names, never constrains logging.
    `fj` is the primer: a Fa Jin or a same-group T2/T3 (D61). `closed` lists the
    steps Finished was tapped on; `p2` is the phase-2 plan (D61). `short` lists
    the exercise ids stopped early ON PURPOSE (D64) — it banks nothing and
    changes no count, it only stops the exercise reading as outstanding.
    Returns the refreshed live state."""
    from .programs import save_plan, get_plan, cycle
    data = request.get_json(silent=True) or {}
    day, err = _req_day(data)
    if err:
        return err
    raw_groups, raw_lifts, raw_fj = data.get('groups') or [], data.get('lifts') or {}, data.get('fj') or {}
    raw_skips, raw_closed, raw_p2 = data.get('skips'), data.get('closed'), data.get('p2')
    raw_short = data.get('short')
    if not isinstance(raw_groups, list) or not isinstance(raw_lifts, dict) or not isinstance(raw_fj, dict) \
            or (raw_skips is not None and not isinstance(raw_skips, list)) \
            or (raw_closed is not None and not isinstance(raw_closed, list)) \
            or (raw_short is not None and not isinstance(raw_short, list)) \
            or (raw_p2 is not None and not isinstance(raw_p2, dict)):
        return {'ok': False, 'error': 'groups/skips/closed/short must be lists and lifts/fj/p2 objects'}, 400
    groups = [g for g in raw_groups if isinstance(g, str) and g in cycle.CYCLE_GROUPS]
    if len(groups) != 2 or groups[0] == groups[1]:
        return {'ok': False, 'error': 'Pick two different groups'}, 400
    lifts = {}
    for g, ex_id in raw_lifts.items():
        ex = get_gym_exercise(_safe_int(ex_id, 0)) if g in groups else None
        if ex and ex.get('tier') == 1 and ex.get('muscle_group') == g:
            lifts[g] = ex['id']
    fj = {}
    for g, ex_id in raw_fj.items():                 # the Fa Jin picked on the skeleton (D51)
        ex = get_gym_exercise(_safe_int(ex_id, 0)) if g in groups else None
        if ex and ex.get('tier') in (2, 3, 4) and ex.get('muscle_group') == g:
            fj[g] = ex['id']
    prev = get_plan(day) or {}
    same = prev.get('groups') == groups             # Finished taps belong to the slots they were made on
    closed = sorted({k for k in (raw_closed if raw_closed is not None else (prev.get('closed') or []) if same else []) if k in cycle.STEPS})
    p2 = {}
    src_p2 = raw_p2 if raw_p2 is not None else (prev.get('p2') or {})
    t2x = get_gym_exercise(_safe_int(src_p2.get('t2'), 0)) if src_p2.get('t2') else None
    if t2x and t2x.get('tier') == 2:
        p2['t2'] = t2x['id']
    goals = {}
    for k, gname in cycle.STANDING.items():
        gx = get_gym_exercise(_safe_int((src_p2.get('goals') or {}).get(k), 0)) if (src_p2.get('goals') or {}).get(k) else None
        if gx and gx.get('tier') in (2, 3) and gx.get('muscle_group') == gname:
            goals[k] = gx['id']
    if goals:
        p2['goals'] = goals
    if raw_skips is not None:
        keep = sorted({k for k in raw_skips if k in ('fj1', 'fj2')})
    else:
        keep = (prev.get('skips') or []) if prev.get('groups') == groups else []   # skips belong to the slots they were made for
    # D64: cut short. Exercise ids, not steps — the grain is the exercise-day,
    # and it carries across a group change because it is not tied to a slot.
    src_short = raw_short if raw_short is not None else (prev.get('short') or [])
    short = sorted({ex['id'] for ex in
                    (get_gym_exercise(_safe_int(i, 0)) for i in src_short if _safe_int(i, 0))
                    if ex and ex.get('tier') in (1, 2, 3)})
    save_plan({'groups': groups, 'lifts': lifts, 'fj': fj, 'skips': keep,
               'closed': closed, 'short': short, 'p2': p2}, day)
    live = get_live_session_state(day)
    return {'ok': True, 'workout_so_far': live}


def _live_phases():
    """Today's sets are not stamped until finish: their live tags, so a warm-up
    deposits 40% and a T1 ramp never counts as a T1 (as the fatigue state)."""
    from .programs import ensure_schema
    ensure_schema()
    sets = get_live_session_state(None).get('sets') or []
    phases = {s['id']: s.get('phase') for s in sets if s.get('id')}
    ramps = [s['id'] for s in sets if s.get('id') and s.get('tier') == 1 and s.get('phase') == 'warm']
    return phases, ramps


def _fatigue_overview():
    from .fatigue import overview
    phases, ramps = _live_phases()
    return overview(phases, ramps)


@app.route('/api/gym/fatigue/checkin', methods=['POST'])
def api_gym_fatigue_checkin():
    """How a group feels today: {group, feel: 'fresh'|'normal'|'sore'|null,
    view?: 'home'}. D69: sore / fresh scale that group's drain time +/-15% for
    72 h or until its next T1; every answer is stored with the model's view at
    that moment. view 'home' returns the recovery overview instead of the
    Train state."""
    from .fatigue import set_checkin, overview, GROUPS, CHECKIN_K
    data = request.get_json(silent=True) or {}
    g, feel = data.get('group'), data.get('feel')
    if g not in GROUPS or feel not in (None,) + tuple(CHECKIN_K):
        return {'ok': False, 'error': 'group must be a muscle group and feel fresh, normal, sore or null'}, 400
    phases, ramps = _live_phases()
    set_checkin(g, feel, phases=phases)
    if data.get('view') == 'home':
        return {'ok': True, 'fatigue': overview(phases, ramps)}
    return {'ok': True, 'workout_so_far': get_live_session_state(None)}


@app.route('/api/gym/fatigue/checkins', methods=['GET'])
def api_gym_fatigue_checkins():
    """Every check-in with its snapshot (D69), newest first: the learning data.
    ?format=csv downloads it as a spreadsheet."""
    from .fatigue import checkin_log
    rows = checkin_log(limit=_safe_int(request.args.get('limit'), 2000) or 2000)
    if request.args.get('format') == 'csv':
        import csv
        import io
        buf = io.StringIO()
        cols = list(rows[0].keys()) if rows else ['id', 'muscle_group', 'day', 'feel', 'at']
        w = csv.DictWriter(buf, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
        return app.response_class(buf.getvalue(), mimetype='text/csv',
                                  headers={'Content-Disposition': 'attachment; filename=checkins.csv'})
    return {'ok': True, 'checkins': rows}


@app.route('/api/gym/fatigue/series', methods=['GET'])
def api_gym_fatigue_series():
    """The load sheet: load per group, 4 days back to 2 days ahead (2 h steps),
    plus when each clock group is due and its T1 sets in the window, and each
    group's now (load, ready time, check-in window)."""
    return {'ok': True, **_fatigue_overview()}


@app.route('/api/gym/fajin/skip', methods=['POST'])
def api_gym_fajin_skip():
    """Toggle a Fa Jin wedge skip: {key: 'fj1'|'fj2', skip: bool, date?}."""
    from .programs import save_plan, get_plan
    data = request.get_json(silent=True) or {}
    day, err = _req_day(data)
    if err:
        return err
    key = data.get('key')
    if key not in ('fj1', 'fj2'):
        return {'ok': False, 'error': 'Unknown Fa Jin slot'}, 400
    plan = get_plan(day) or {'groups': [], 'lifts': {}, 'skips': []}
    skips = set(plan.get('skips') or [])
    skip = data.get('skip', True)
    if not isinstance(skip, bool):
        return {'ok': False, 'error': 'skip must be true or false'}, 400
    (skips.add if skip else skips.discard)(key)
    plan['skips'] = sorted(skips)
    save_plan(plan, day)
    return {'ok': True, 'workout_so_far': get_live_session_state(day)}


@app.route('/api/gym/set/<int:set_id>/phase', methods=['POST'])
def api_gym_set_phase(set_id):
    """Receipt override: {override: 'warm'|'work'|null, date?}. Tier 1-3 sets of
    the day's live session only (T1: hand-marked warm-up vs working, D59); returns the
    refreshed live state."""
    from .programs import set_phase_override
    data = request.get_json(silent=True) or {}
    day, err = _req_day(data)
    if err:
        return err
    ov = data.get('override')
    if ov not in ('warm', 'work', None):
        return {'ok': False, 'error': 'override must be warm, work or null'}, 400
    live = get_live_session_state(day)
    s = next((x for x in (live.get('sets') or []) if x['id'] == set_id), None)
    if not s:
        return {'ok': False, 'error': "That set is not in that day's session"}, 404
    if s.get('tier') not in (1, 2, 3):
        return {'ok': False, 'error': 'Only T1-T3 sets can be flipped'}, 400
    set_phase_override(set_id, ov)
    return {'ok': True, 'workout_so_far': get_live_session_state(day)}


@app.route('/api/gym/exercise/<int:exercise_id>/next-weight', methods=['POST'])
def api_gym_next_weight(exercise_id):
    """Mastered-weight choice (D31): {kg} becomes the exercise's next working weight."""
    data = request.get_json(silent=True) or {}
    kg = _safe_float(data.get('kg'), 0.0)
    if not (0 < kg <= _MAX_WEIGHT_KG):
        return {'ok': False, 'error': 'weight out of range'}, 400
    from .gym_bank import _gym_db
    conn = _gym_db()
    row = conn.execute('SELECT engagement FROM gym_exercises WHERE id = ?', (exercise_id,)).fetchone()
    if not row:
        conn.close()
        return {'ok': False, 'error': 'Exercise not found'}, 404
    try:
        eng = _json.loads(row['engagement'] or '{}') or {}
    except (TypeError, ValueError):
        eng = {}
    eng['next_weight_kg'] = kg
    eng['next_weight_day'] = training_today()      # the card switches to it only on the day it was chosen
    conn.execute('UPDATE gym_exercises SET engagement = ? WHERE id = ?', (_json.dumps(eng), exercise_id))
    conn.commit()
    conn.close()
    return {'ok': True, 'next_weight_kg': kg}


@app.route('/api/gym/session/finish', methods=['POST'])
def api_gym_session_finish():
    """Close the live session for today, or for a back-dated day if `date` is sent.

    end_gym_session() has existed since the gym session tables were added, but
    nothing ever called it — ended_at was only ever stamped days late by the
    lazy roll-over, which is why it has been meaningless (REVIEW §2.3).
    Finishing is cosmetic (every set is already persisted); what it buys is
    making "I am done" an explicit act instead of something inferred at 4 AM.
    """
    # Back-dated logging: finishing while the date header shows a past day must
    # close THAT day's session. Before this took a date it always closed today's
    # (or 404'd when today had none), while the page went on showing the past
    # day as open. Same date contract as /api/gym/log-set.
    data = request.get_json(silent=True) or {}
    raw_date = (data.get('date') or '').strip()
    day = _valid_training_day(raw_date) if raw_date else None
    if raw_date and day is None:
        return {'ok': False, 'error': 'Invalid or future date'}, 400

    live = get_live_session_state(day)
    sid = live.get('session_id')
    if not sid:
        return {'ok': False, 'error': 'No session on that day' if day else 'No live session today'}, 404
    try:
        end_gym_session(sid)
        # Stamp program / kind / per-set phase so history never reclassifies
        # (logic/shared/session-model.md § Stamped at finish). With no plan, the
        # groups you saw live become the plan, so the stamp matches the screen.
        from .programs import stamp_session, get_plan, save_plan
        groups_seen = ((live.get('program') or {}).get('groups') or [])[:2]
        if get_plan(day) is None and len(groups_seen) == 2:
            save_plan({'groups': groups_seen, 'lifts': {}, 'skips': [], 'auto': True}, day)
        stamp_session(sid)
    except Exception as e:
        return {'ok': False, 'error': f'Could not finish the session: {e}'}, 500
    live = get_live_session_state(day)
    # The live view re-classifies, so mirror the stamp: a recovery session's
    # provisional warm-ups are working sets once finished (D30).
    try:
        from .programs import resolve_recovery
        prog = live.get('program') or {}
        sets_ = live.get('sets') or []
        tags = resolve_recovery(sets_, [s.get('phase') for s in sets_], prog.get('kind'))
        for s, t in zip(sets_, tags):
            s['phase'] = t
        if prog:
            prog['tags'] = tags
    except Exception as e:
        app.logger.warning('finish recovery resolve failed: %s', e)
    # Merged finish screen: every exercise's rung track with today's passes, in
    # first-logged order (logic/shared/motion-and-aesthetics.md § Dusk).
    tracks = []
    try:
        from .accumulation import exercise_track
        seen = []
        for s in live.get('sets') or []:
            if s['exercise_id'] not in seen and s.get('phase') not in (None, 'warm') and s.get('tier') in (1, 2, 3):
                seen.append(s['exercise_id'])
        for ex_id in seen:
            ex = get_gym_exercise(ex_id)
            mine = [s for s in live['sets'] if s['exercise_id'] == ex_id and s.get('phase') not in (None, 'warm')]
            t = exercise_track(ex, mine, before_day=day)
            if t.get('kind') == 'ladder':
                tracks.append({'exercise_id': ex_id, 'name': ex['name'], 'tier': ex['tier'], 'track': t})
    except Exception as e:
        app.logger.warning('finish tracks failed: %s', e)
    # Finish recap (Feature 02, HANDOFF §5.2): the passes this day's session
    # banked, measured against every other counted day. Computed in its OWN
    # try/except so a recap failure can never fail the finish — every set is
    # already persisted and the session is already closed above.
    try:
        delta = _scheme_delta(live, day)
    except Exception as e:
        app.logger.warning('finish recap delta failed: %s', e)
        delta = []
    return {'ok': True, 'workout_so_far': live, 'tracks': tracks,
            'accumulation_delta': delta, 'day': day or training_today()}


@app.route('/api/gym/quick-log', methods=['POST'])
def api_gym_quick_log():
    """One-touch set logging: one tap = one set, no session start step.

    NOTE: nothing in the app calls this any more. It served the pre-rewrite
    Train page's tap-to-log row for Muay Thai; those drills now log through the
    normal exercise sheet under Cardio. It is kept deliberately — it is exactly
    the shape an iOS Shortcut or a home-screen tap-to-log would want, and it is
    the one endpoint that needs no CSRF-bearing page load. Delete it if that
    never materialises.

    Unlike /api/gym/log-set it transparently drops into (or starts) today's open
    gym session, so a single tap is enough."""
    data = request.get_json(silent=True) or {}
    exercise_id = _safe_int(data.get('exercise_id'), 0)
    reps = _safe_int(data.get('reps'), 1)
    weight_kg = _safe_float(data.get('weight_kg'), 0.0)

    if not exercise_id or reps <= 0:
        return {'ok': False, 'error': 'Invalid data'}, 400
    if not (0 < reps <= _MAX_REPS) or not (0 <= weight_kg <= _MAX_WEIGHT_KG):
        return {'ok': False, 'error': 'Value out of range'}, 400
    if _tracking_type_for(exercise_id) is None:
        return {'ok': False, 'error': 'Exercise not found'}, 404

    session_id = get_or_create_today_gym_session()
    log_id = log_gym_set(exercise_id, weight_kg, reps, sets=1, successful=True, session_id=session_id)
    tally = get_today_tally(exercise_id)
    return {'ok': True, 'id': log_id, 'today_sets': tally['sets'], 'today_reps': tally['reps']}


@app.route('/api/gym/quick-log/undo', methods=['POST'])
def api_gym_quick_log_undo():
    """Undo the most recent one-touch tap for an exercise (today only) —
    lets a misclick on the Train page be walked back instantly."""
    data = request.get_json(silent=True) or {}
    exercise_id = _safe_int(data.get('exercise_id'), 0)
    if not exercise_id:
        return {'ok': False, 'error': 'Invalid data'}, 400
    removed = undo_last_today(exercise_id)
    tally = get_today_tally(exercise_id)
    return {'ok': True, 'removed': removed, 'today_sets': tally['sets'], 'today_reps': tally['reps']}


@app.route('/api/gym/log-cardio', methods=['POST'])
def api_gym_log_cardio():
    """Log a cardio entry using the existing session_cardio table."""
    data = request.get_json(silent=True) or {}
    exercise_name = (data.get('exercise_name') or '').strip()
    exercise_id = _safe_int(data.get('exercise_id'), 0) or None
    duration_min = _safe_int(data.get('duration_min'), 0)
    distance_m = _safe_int(data.get('distance_m'), 0)

    if not exercise_name:
        return {'ok': False, 'error': 'No exercise name'}, 400

    # Optional back-dated logging (legacy session_cardio path). Absent -> today.
    raw_date = (data.get('date') or '').strip()
    day = _valid_training_day(raw_date) if raw_date else None
    if raw_date and day is None:
        return {'ok': False, 'error': 'Invalid or future date'}, 400

    pid = _profile_id()
    db = get_db()

    # Resolve exercise_id if not provided (e.g. "Kicks + Run" first time)
    if not exercise_id:
        row = db.execute("SELECT id FROM exercises WHERE name=? COLLATE NOCASE", (exercise_name,)).fetchone()
        if row:
            exercise_id = row['id']
        else:
            # Create the exercise in the exercises table as tier 4 cardio.
            # This MUST be committed before log_cardio_session runs: that
            # helper opens its own connection, so without the commit the new
            # row is invisible to it (and is rolled back by db.close()), and
            # the open write transaction here would block its commit.
            exercise_id = db.execute(
                "INSERT INTO exercises (name, tier, muscle_group, day_type, cardio_metrics) "
                "VALUES (?, 4, 'Cardio', 'any', ?)",
                (exercise_name, '{"time":true,"distance":"m"}')
            ).lastrowid
            db.commit()
    db.close()

    duration_s = duration_min * 60 if duration_min else None
    log_cardio_session(pid, day or date_type.today().isoformat(), exercise_id,
                       distance_m=distance_m if distance_m else None,
                       duration_s=duration_s)
    return {'ok': True}


@app.route('/api/import-history', methods=['POST'])
def api_import_history():
    """Import training history from pasted text."""
    data = request.get_json(silent=True) or {}
    text = data.get('text', '')
    dry_run = bool(data.get('dry_run', False))
    if not text.strip():
        return {'days': 0, 'lifts': 0, 'cardio': 0, 'errors': ['No text provided']}, 400
    try:
        from .import_history import run_import as _do_import
        summary = _do_import(text, profile_id=_profile_id(), dry_run=dry_run)
        return summary
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {'days': 0, 'lifts': 0, 'cardio': 0, 'errors': [str(e)]}, 500


@app.route('/analytics')
def analytics():
    today = date_type.today()
    db = get_db()
    pid = _profile_id()
    # PRs from gym_progression
    prs = db.execute('''
        SELECT ge.name, ge.muscle_group, ge.tier,
               gp.weight_kg AS best_weight, gp.reps, gp.recorded_at AS date
        FROM gym_progression gp
        JOIN gym_exercises ge ON ge.id = gp.exercise_id
        WHERE gp.weight_kg = (
            SELECT MAX(gp2.weight_kg) FROM gym_progression gp2
            WHERE gp2.exercise_id = gp.exercise_id
        )
        GROUP BY gp.exercise_id
        ORDER BY gp.weight_kg DESC
    ''').fetchall()
    # Progression history from gym_progression
    prog_rows = db.execute('''
        SELECT ge.name, gp.recorded_at AS date, gp.weight_kg AS max_weight
        FROM gym_progression gp
        JOIN gym_exercises ge ON ge.id = gp.exercise_id
        WHERE gp.weight_kg > 0
        ORDER BY ge.name, gp.recorded_at
    ''').fetchall()
    progression = { }
    for r in prog_rows:
        name = r['name']
        if name not in progression:
            progression[name] = {
                'dates': [],
                'weights': [] }
        progression[name]['dates'].append(r['date'])
        progression[name]['weights'].append(r['max_weight'])
    exercise_names = sorted(progression.keys())
    week_labels = []
    volume_data = []
    swim_data = []
    for i in range(11, -1, -1):
        ws = today - timedelta(days=today.weekday()) - timedelta(weeks=i)
        we = ws + timedelta(days=6)
        week_labels.append(ws.strftime('%b %-d'))
        # Volume from gym_progression
        vol = db.execute("""
            SELECT COALESCE(SUM(gp.weight_kg * gp.sets * gp.reps), 0) AS v
            FROM gym_progression gp
            WHERE DATE(gp.recorded_at) BETWEEN ? AND ?
        """, (ws.isoformat(), we.isoformat())).fetchone()['v']
        volume_data.append(round(float(vol), 1))
        dist = db.execute('\n            SELECT COALESCE(SUM(sw.distance_m), 0) AS d\n            FROM swim_logs sw\n            JOIN sessions s ON s.id = sw.session_id\n            WHERE s.date BETWEEN ? AND ? AND s.profile_id = ?\n        ', (ws.isoformat(), we.isoformat(), pid)).fetchone()['d']
        swim_data.append(int(dist))
    db.close()

    return render_template('analytics.html', prs=prs, progression_json=_json.dumps(progression), exercise_names=exercise_names, week_labels=_json.dumps(week_labels), volume_data=_json.dumps(volume_data), swim_data=_json.dumps(swim_data), heatmap_json=_json.dumps(get_activity_calendar()))


# /exercise-bank now points to the databank management page (was /train).
@app.route('/exercise-bank')
def exercise_bank():
    return redirect(url_for('exercise_db'))


@app.route('/exercise-db')
def exercise_db():
    """Databank management page — browse, add, edit, reorder, archive, delete.
    Arjun-only (profile 1); Gayathri/Raj are redirected to dashboard."""
    tree = get_gym_bank_grouped(include_archived=True)
    # Split active vs archived for the two-section layout. A group's functions
    # keep only active exercises; archived ones are collected into a flat list.
    archived = []
    active_total = 0
    for group in tree:
        kept_fns = []
        for fn in group['functions']:
            active_exs = []
            for e in fn['exercises']:
                if e.get('archived_at'):
                    archived.append(e)
                else:
                    active_exs.append(e)
                    active_total += 1
            if active_exs:
                kept_fns.append({**fn, 'exercises': active_exs})
        group['functions'] = kept_fns
        group['active_count'] = sum(len(fn['exercises']) for fn in kept_fns)
    # Drop groups that ended up with no active functions (their only members
    # were archived) — but keep the archived rows in the Archived section.
    groups = [g for g in tree if g['functions']]
    archived.sort(key=lambda e: (e['muscle_group'], e['name']))
    functions_by_muscle = {mg: get_gym_functions(mg) for mg in _GYM_GROUP_ORDER}

    # ── Group the active bank by exercise class (bodyweight / strength) ──
    # Each class section carries its own muscle→function→exercise sub-tree,
    # filtered to that class. Empty functions/groups are pruned per section so a
    # section only lists muscles that actually contain exercises of that class.
    def _filter_groups_by_class(src_groups, cls):
        out = []
        for g in src_groups:
            fns = []
            for fn in g['functions']:
                exs = [e for e in fn['exercises'] if (e.get('exercise_class') or 'strength') == cls]
                if exs:
                    fns.append({**fn, 'exercises': exs})
            if fns:
                cnt = sum(len(fn['exercises']) for fn in fns)
                out.append({**g, 'functions': fns, 'active_count': cnt})
        return out

    class_sections = [
        {'class': 'bodyweight', 'label': 'Bodyweight',
         'groups': _filter_groups_by_class(groups, 'bodyweight')},
        {'class': 'strength', 'label': 'Strength',
         'groups': _filter_groups_by_class(groups, 'strength')},
    ]
    # D70: every laddered exercise's scheme grid, for the row thumbnails and
    # the editor sheet (one history read per exercise, no extra round-trip).
    from .accumulation import scheme_editor
    schemes = {}
    for g in groups:
        for fn in g['functions']:
            for e in fn['exercises']:
                try:
                    ed = scheme_editor(e)
                except Exception as err:   # a bad row must not take the bank down
                    app.logger.warning('scheme_editor(%s) failed: %s', e.get('id'), err)
                    ed = None
                if ed:
                    schemes[e['id']] = ed
    return render_template('exercise_db.html',
                           groups=groups,
                           schemes=schemes,
                           class_sections=class_sections,
                           archived=archived,
                           active_total=active_total,
                           archived_count=len(archived),
                           muscle_groups=list(_GYM_GROUP_LABELS.keys()),
                           functions_by_muscle=functions_by_muscle,
                           exercise_classes=['bodyweight', 'strength'],
                           tracking_types=list(TRACKING_TYPES),
                           tracking_fields=TRACKING_FIELDS,
                           progression_field_labels=PROGRESSION_FIELD_LABELS)


@app.route('/food/shared')
def food_shared():
    date_str = request.args.get('date', date_type.today().isoformat())
    d = date_type.fromisoformat(date_str)
    today = date_type.today()
    prev_date = (d - timedelta(days=1)).isoformat()
    next_date = (d + timedelta(days=1)).isoformat()
    if d == today:
        date_label = 'Today'
    elif d == today - timedelta(days=1):
        date_label = 'Yesterday'
    else:
        date_label = d.strftime('%a, %b %-d')
    profiles_data = []
    for pid, pname in ((1, 'Arjun'), (2, 'Gayathri')):
        sync_food_log_from_library(date_str, pid)
        goals = get_macro_goals(pid)
        entries = [ dict(e) for e in get_food_log(date_str, pid)]
        profiles_data.append({
            'id': pid,
            'name': pname,
            'goals': goals,
            'entries': entries })
    return render_template('food_shared.html', date_str=date_str, date_label=date_label, prev_date=prev_date, next_date=next_date, is_today=d == today, profiles=profiles_data)


@app.route('/food')
def food():
    pid = _profile_id()
    date_str = _validate_date(request.args.get('date', ''))
    d = date_type.fromisoformat(date_str)
    today = date_type.today()
    prev_date = (d - timedelta(days=1)).isoformat()
    next_date = (d + timedelta(days=1)).isoformat()
    if d == today:
        date_label = 'Today'
    elif d == today - timedelta(days=1):
        date_label = 'Yesterday'
    else:
        date_label = d.strftime('%a, %b %-d')
    sync_food_log_from_library(date_str, pid)
    goals = get_macro_goals(pid)
    _rows = get_food_log(date_str, pid)
    entries = [ dict(e) for e in _rows ]
    enrich_log_entries(entries)   # attach source/type/std-serving/unit_type for the food card
    totals = {
        'calories': round(sum(e['calories'] for e in entries), 1),
        'protein_g': round(sum(e['protein_g'] for e in entries), 1),
        'carbs_g': round(sum(e['carbs_g'] for e in entries), 1),
        'fat_g': round(sum(e['fat_g'] for e in entries), 1) }
    library = [dict(r) for r in get_food_library() if r['calories'] > 0]
    food_map = {r['name'].lower(): r for r in library}
    components = get_food_components()
    weight_history = get_body_weight_history(pid, days=30)
    is_today = d == today
    pending = get_pending_foods(pid)
    history = get_food_history(pid)
    return render_template('food.html', date_str=date_str, date_label=date_label, prev_date=prev_date, next_date=next_date, is_today=is_today, goals=goals, entries=entries, totals=totals, pending=pending, history=history, food_library=library, food_map=food_map, food_components=components, weight_history=weight_history)


@app.route('/food/log', methods=[ 'POST'])
def food_log_add():
    date_str = _validate_date(request.form.get('date', ''))
    raw_name = request.form.get('food_entry', '').strip()
    quantity = _safe_float(request.form.get('quantity'))
    if not raw_name:
        return redirect(url_for('food', date=date_str))
    pid = _profile_id()
    (name, was_normalized) = _normalize_food_name(raw_name)
    if was_normalized:
        log_food_reconciliation(raw_name, name, pid)
    log_food_entry(date_str, name, profile_id=pid, quantity=quantity or None)
    return redirect(url_for('food', date=date_str))


@app.route('/food/api/entry/<int:entry_id>/meal', methods=[ 'POST'])
def food_api_entry_meal(entry_id):
    data = request.get_json(silent=True) or {}
    meal_type = data.get('meal_type', 'snack')
    if meal_type not in ('breakfast', 'lunch', 'dinner', 'snack'):
        return (_json.dumps({
            'error': 'invalid meal_type' }), 400, {
            'Content-Type': 'application/json' })
    conn = get_db()
    row = conn.execute('SELECT profile_id FROM food_log WHERE id=?', (entry_id,)).fetchone()
    if not row or row['profile_id'] != _profile_id():
        conn.close()
        return (_json.dumps({
            'error': 'forbidden' }), 403, {
            'Content-Type': 'application/json' })
    conn.execute('UPDATE food_log SET meal_type=? WHERE id=?', (meal_type, entry_id))
    conn.commit()
    conn.close()
    return (_json.dumps({
        'ok': True,
        'meal_type': meal_type }), 200, {
        'Content-Type': 'application/json' })


@app.route('/food/api/entry/<int:entry_id>/update', methods=[ 'POST'])
def food_api_entry_update(entry_id):
    """Edit a logged entry's name and/or macros in place (ownership-checked)."""
    data = request.get_json(silent=True) or {}
    conn = get_db()
    row = conn.execute('SELECT * FROM food_log WHERE id=?', (entry_id,)).fetchone()
    if not row or row['profile_id'] != _profile_id():
        conn.close()
        return (_json.dumps({
            'error': 'forbidden' }), 403, {
            'Content-Type': 'application/json' })
    name = row['name']
    cal = round(_safe_float(data.get('calories'), row['calories']), 1)
    pro = round(_safe_float(data.get('protein_g'), row['protein_g']), 1)
    carb = round(_safe_float(data.get('carbs_g'), row['carbs_g']), 1)
    fat = round(_safe_float(data.get('fat_g'), row['fat_g']), 1)
    conn.execute('UPDATE food_log SET name=?, calories=?, protein_g=?, carbs_g=?, fat_g=? WHERE id=?', (name, cal, pro, carb, fat, entry_id))
    conn.commit()
    updated = conn.execute('SELECT * FROM food_log WHERE id=?', (entry_id,)).fetchone()
    conn.close()
    return (_json.dumps({
        'entry': {
            'id': updated['id'],
            'name': updated['name'],
            'meal_type': updated['meal_type'],
            'calories': updated['calories'],
            'protein_g': updated['protein_g'],
            'carbs_g': updated['carbs_g'],
            'fat_g': updated['fat_g'],
            'logged_at': updated['logged_at'] } }), 200, {
        'Content-Type': 'application/json' })


@app.route('/food/api/entry', methods=[ 'POST'])
def food_api_entry():
    data = request.get_json(silent=True) or {}
    pid = _profile_id()
    date_str = _validate_date(data.get('date', ''), date_type.today().isoformat())
    raw_name = (data.get('name') or '').strip()
    meal_type = data.get('meal_type', 'snack')
    if meal_type not in ('breakfast', 'lunch', 'dinner', 'snack'):
        meal_type = 'snack'
    if not raw_name:
        return (_json.dumps({
            'error': 'name required' }), 400, {
            'Content-Type': 'application/json' })
    (name, was_normalized) = _normalize_food_name(raw_name)
    if was_normalized:
        log_food_reconciliation(raw_name, name, pid)
    explicit = {
        'calories': _safe_float(data.get('calories')),
        'protein_g': _safe_float(data.get('protein_g')),
        'carbs_g': _safe_float(data.get('carbs_g')),
        'fat_g': _safe_float(data.get('fat_g')) }
    quantity = data.get('quantity')
    row = log_food_entry(date_str, name, profile_id=pid, meal_type=meal_type, quantity=quantity, explicit_macros=explicit)
    return (_json.dumps({
        'entry': {
            'id': row['id'],
            'name': row['name'],
            'meal_type': row['meal_type'],
            'calories': row['calories'],
            'protein_g': row['protein_g'],
            'carbs_g': row['carbs_g'],
            'fat_g': row['fat_g'],
            'logged_at': row['logged_at'] } }), 201, {
        'Content-Type': 'application/json' })


@app.route('/food/api/define', methods=[ 'POST'])
def food_api_define():
    """Define macros for a food inline (from the 'define it now?' prompt shown after
    logging an undefined food). Backfills any matching 0-cal log rows — including the
    just-logged entry — and returns that entry's fresh values so the client can animate
    the calorie/protein bars without a full page reload."""
    data = request.get_json(silent=True) or {}
    pid = _profile_id()
    name = (data.get('name') or '').strip()
    if not name:
        return (_json.dumps({
            'error': 'name required' }), 400, {
            'Content-Type': 'application/json' })
    unit_type = 'unit' if data.get('unit_type') == 'unit' else 'g'
    cal  = _safe_float(data.get('calories'))
    pro  = _safe_float(data.get('protein_g'))
    carb = _safe_float(data.get('carbs_g'))
    fat  = _safe_float(data.get('fat_g'))
    define_food_item(name, cal, pro, carb, fat, unit_type)

    entry = None
    entry_id = data.get('entry_id')
    if entry_id:
        conn = get_db()
        row = conn.execute('SELECT * FROM food_log WHERE id=? AND profile_id=?', (entry_id, pid)).fetchone()
        conn.close()
        if row:
            entry = {
                'id': row['id'],
                'name': row['name'],
                'meal_type': row['meal_type'],
                'calories': row['calories'],
                'protein_g': row['protein_g'],
                'carbs_g': row['carbs_g'],
                'fat_g': row['fat_g'],
                'logged_at': row['logged_at'] }
    return (_json.dumps({
        'ok': True,
        'entry': entry }), 200, {
        'Content-Type': 'application/json' })


@app.route('/food/delete/<int:entry_id>', methods=[ 'POST'])
def food_log_delete(entry_id):
    date_str = request.form.get('date', date_type.today().isoformat())
    conn = get_db()
    row = conn.execute('SELECT profile_id FROM food_log WHERE id=?', (entry_id,)).fetchone()
    conn.close()
    if not row or row['profile_id'] != _profile_id():
        abort(403)
    delete_food_entry(entry_id)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return (_json.dumps({
            'ok': True }), 200, {
            'Content-Type': 'application/json' })
    return redirect(url_for('food', date=date_str))


@app.route('/food/goals', methods=[ 'POST'])
def food_goals_set():
    pid = _profile_id()
    current = get_macro_goals(pid)
    set_macro_goals(_safe_float(request.form.get('calories'), current['calories']), _safe_float(request.form.get('protein_g'), current['protein_g']), _safe_float(request.form.get('carbs_g'), current['carbs_g']), _safe_float(request.form.get('fat_g'), current['fat_g']), pid)
    return redirect(url_for('food'))


@app.route('/food/api/calorie-goal', methods=['POST'])
def food_api_calorie_goal():
    """Set the daily calorie goal from the home Day-fill settings panel.
    Body: {calories} in canonical kcal (the client converts from kJ). Other macro
    goals are preserved. Returns JSON so the panel can re-render in place."""
    data = request.get_json(silent=True) or {}
    cal = _safe_float(data.get('calories'), -1)
    if not (500 <= cal <= 10000):
        return {'ok': False, 'error': 'Goal must be 500–10,000 kcal'}, 400
    pid = _profile_id()
    cur = get_macro_goals(pid)
    set_macro_goals(round(cal), cur['protein_g'], cur['carbs_g'], cur['fat_g'], pid)
    return {'ok': True, 'calories': round(cal)}


# ── Weekly food goals (quest log) ───────────────────────────────────────
# Inline CRUD on the home panel. All endpoints are profile-scoped and mirror the
# ownership + CSRF conventions used by the /food/api/entry/* family. The home route
# supplies live progress via get_weekly_goal_progress(), so these endpoints only
# mutate; they return JSON for the panel's inline fetch flow.

def _goals_json(payload, status=200):
    return (_json.dumps(payload), status, {'Content-Type': 'application/json'})


@app.route('/goals/add', methods=['POST'])
def goals_add():
    """Create a weekly goal for the active profile from a picked library food + target.
    Accepts JSON or form. goal_type + name_key are derived server-side from the food."""
    if not has_capability(_profile_id(), 'food_goals'):
        return _goals_json({'error': 'forbidden'}, 403)
    data = request.get_json(silent=True) or request.form
    food_name = (data.get('food_name') or '').strip()
    target = data.get('target')
    if not food_name:
        return _goals_json({'error': 'food required'}, 400)
    try:
        goal = add_food_goal(food_name, target, _profile_id())
    except ValueError as e:
        code = str(e)
        msg = {
            'duplicate':      'You already have a goal for that food.',
            'unknown_food':   'Pick a food from your library first.',
            'invalid_target': 'Enter a target greater than zero.',
        }.get(code, 'Could not add goal.')
        return _goals_json({'error': msg, 'code': code}, 409 if code == 'duplicate' else 400)
    return _goals_json({'ok': True, 'goal': goal}, 201)


@app.route('/goals/<int:goal_id>/update', methods=['POST'])
def goals_update(goal_id):
    """Update a goal's target and/or sort_order, iff owned by the active profile."""
    if not has_capability(_profile_id(), 'food_goals'):
        return _goals_json({'error': 'forbidden'}, 403)
    data = request.get_json(silent=True) or request.form
    target = data.get('target')
    sort_order = data.get('sort_order')
    if target is None and sort_order is None:
        return _goals_json({'error': 'nothing to update'}, 400)
    try:
        goal = update_food_goal(goal_id, _profile_id(),
                                target=target if target is not None else None,
                                sort_order=sort_order if sort_order is not None else None)
    except ValueError:
        return _goals_json({'error': 'Enter a target greater than zero.', 'code': 'invalid_target'}, 400)
    if goal is None:
        return _goals_json({'error': 'forbidden'}, 403)
    return _goals_json({'ok': True, 'goal': goal})


@app.route('/goals/<int:goal_id>/delete', methods=['POST'])
def goals_delete(goal_id):
    """Delete a goal iff owned by the active profile."""
    if not has_capability(_profile_id(), 'food_goals'):
        return _goals_json({'error': 'forbidden'}, 403)
    ok = delete_food_goal(goal_id, _profile_id())
    if not ok:
        return _goals_json({'error': 'forbidden'}, 403)
    return _goals_json({'ok': True})


# ── Nicotine-pouch counter (private, capability-gated — §9) ──────────────
# All three endpoints require the active profile to hold the 'nicotine_counter'
# capability; without it they 403. These + the panel are the ONLY readers of
# nicotine_log, keeping the data panel-private (no shared/aggregate query touches it).

def _require_nicotine_cap():
    """Return the active profile id if it holds nicotine_counter, else None."""
    pid = _profile_id()
    return pid if has_capability(pid, 'nicotine_counter') else None


def _nic_json(payload, status=200):
    return (_json.dumps(payload), status, {'Content-Type': 'application/json'})


@app.route('/nicotine/bump', methods=['POST'])
def nicotine_bump_route():
    pid = _require_nicotine_cap()
    if pid is None:
        return _nic_json({'error': 'forbidden'}, 403)
    count = nicotine_bump(pid)
    return _nic_json({'ok': True, 'count': count})


@app.route('/nicotine/undo', methods=['POST'])
def nicotine_undo_route():
    pid = _require_nicotine_cap()
    if pid is None:
        return _nic_json({'error': 'forbidden'}, 403)
    count = nicotine_undo(pid)
    return _nic_json({'ok': True, 'count': count})


@app.route('/nicotine/week')
def nicotine_week():
    pid = _require_nicotine_cap()
    if pid is None:
        return _nic_json({'error': 'forbidden'}, 403)
    today = date_type.today()
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)
    week = get_nicotine_week(pid, monday.isoformat(), sunday.isoformat())
    return _nic_json({'ok': True, 'week': week,
                      'today_count': get_nicotine_today(pid)})



@app.route('/food/meal', methods=[ 'POST'])
def food_meal_log():
    '''Create/refresh a reusable recipe (whole-recipe compound food) from its
    ingredients, then optionally log a portion today as a percentage of the whole.'''
    date_str = _validate_date(request.form.get('date', ''))
    meal_name = request.form.get('meal_name', '').strip()
    meal_type = request.form.get('meal_type', 'snack')
    if meal_type not in ('breakfast', 'lunch', 'dinner', 'snack'):
        meal_type = 'snack'
    log_percent = _safe_float(request.form.get('log_percent'), 100)
    ings = request.form.getlist('ing')
    qtys = request.form.getlist('qty')
    components = []
    for ing, qty_s in zip(ings, qtys):
        ing = ing.strip()
        qty = _safe_float(qty_s)
        if ing and qty > 0:
            components.append((ing, qty))
    if not meal_name or not components:
        return redirect(url_for('food', date=date_str))
    pid = _profile_id()
    save_food_components(meal_name, components)
    fraction = max(0, log_percent) / 100
    if fraction > 0:
        name = meal_name if abs(fraction - 1) < 1e-09 else f'''{fraction:g}x {meal_name}'''
        log_food_entry(date_str, name, profile_id=pid, meal_type=meal_type)
    return redirect(url_for('food', date=date_str))


@app.route('/food/components/<path:name>', methods=[ 'POST'])
def food_components_save(name):
    date_str = request.form.get('date', date_type.today().isoformat())
    mode = 'pct' if request.form.get('recipe_mode') == 'pct' else 'quantity'
    ings = request.form.getlist('ing')
    if mode == 'pct':
        pcts = request.form.getlist('pct')
        components = [(ing.strip(), _safe_float(p)) for ing, p in zip(ings, pcts)]
        components = [(ing, p) for ing, p in components if ing and p > 0]
        save_food_components_pct(name, components)
    else:
        qtys = request.form.getlist('qty')
        components = [(ing.strip(), _safe_float(q)) for ing, q in zip(ings, qtys)]
        components = [(ing, q) for ing, q in components if ing and q > 0]
        save_food_components(name, components)
    return redirect(url_for('food_edit', name=name))


@app.route('/food/database')
def food_database():
    pid = _profile_id()
    library = [dict(r) for r in get_food_library()]
    lib_names_lower = {item['name'].lower() for item in library}
    for pname in get_pending_foods(pid):
        if pname.lower() not in lib_names_lower:
            library.append({'name': pname, 'calories': 0, 'protein_g': 0, 'carbs_g': 0, 'fat_g': 0, 'unit_type': 'g'})
    comps_map = get_food_components()
    recipe_keys = set(comps_map.keys())
    composite_keys = {k for k, v in comps_map.items() if any((c.get('pct') or 0) > 0 for c in v)}
    types = get_food_types()
    type_map = {t['id']: t for t in types}
    for item in library:
        nl = item['name'].lower()
        item['is_pending'] = item['calories'] == 0
        item['is_composite'] = nl in composite_keys
        # 'recipe' now means a fixed-portion recipe; percentage composites get their own badge.
        item['is_recipe'] = nl in recipe_keys and not item['is_composite']
        t = type_map.get(item.get('type_id'))
        item['type_name'] = t['name'] if t else None
        item['type_color'] = t['color'] if t else None
    library.sort(key=lambda x: (not x['is_pending'], x['name'].lower()))
    counts = {'all': len(library), 'defined': sum(1 for i in library if not i['is_pending']), 'pending': sum(1 for i in library if i['is_pending']), 'recipes': sum(1 for i in library if i['is_recipe']), 'composites': sum(1 for i in library if i['is_composite'])}
    return render_template('food_database.html', food_library=library, counts=counts, food_types=types)


@app.route('/food/edit/new', methods=['GET', 'POST'])
def food_edit_new():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        if not name:
            return redirect(url_for('food_edit_new'))
        unit_type = 'unit' if request.form.get('unit_type') == 'unit' else 'g'
        _meta = _read_food_meta(request.form, unit_type)
        define_food_item(name,
            float(request.form.get('calories', 0) or 0),
            float(request.form.get('protein_g', 0) or 0),
            float(request.form.get('carbs_g', 0) or 0),
            float(request.form.get('fat_g', 0) or 0),
            unit_type, **_meta)
        return redirect(url_for('food_edit', name=name))
    return render_template('food_edit.html', mode='new', name='',
                           existing=None, components=[], food_library=[], macros_json='{}',
                           food_types=get_food_types(), source_names=get_distinct_source_names())


@app.route('/food/edit/<path:name>', methods=['GET', 'POST'])
def food_edit(name):
    pid = _profile_id()
    conn = get_db()
    existing = conn.execute('SELECT * FROM food_items WHERE name=? COLLATE NOCASE', (name,)).fetchone()
    conn.close()
    existing_dict = dict(existing) if existing else None
    if request.method == 'POST':
        unit_type = 'unit' if request.form.get('unit_type') == 'unit' else 'g'
        _meta = _read_food_meta(request.form, unit_type)
        define_food_item(name,
            float(request.form.get('calories', 0) or 0),
            float(request.form.get('protein_g', 0) or 0),
            float(request.form.get('carbs_g', 0) or 0),
            float(request.form.get('fat_g', 0) or 0),
            unit_type, **_meta)
        sync_food_log_from_library(date_type.today().isoformat(), pid)
        return redirect(url_for('food_edit', name=name))
    comps = get_food_components().get(name.lower(), [])
    recipe_mode = get_food_component_mode(name) or 'pct'
    library = get_food_library()
    macros_json = _json.dumps({item['name'].lower(): {
        'calories': item['calories'], 'protein_g': item['protein_g'],
        'carbs_g': item['carbs_g'], 'fat_g': item['fat_g'],
        'unit_type': item['unit_type']} for item in library})
    if existing_dict is None:
        mode = 'pending'
    elif existing_dict['calories'] == 0:
        mode = 'pending'
    else:
        mode = 'existing'
    return render_template('food_edit.html', mode=mode, name=name,
                           existing=existing_dict, components=comps,
                           recipe_mode=recipe_mode,
                           food_library=library, macros_json=macros_json,
                           food_types=get_food_types(), source_names=get_distinct_source_names())


@app.route('/food/delete/<path:name>', methods=['POST'])
def food_delete(name):
    delete_food_item(name)
    return redirect(url_for('food_database'))


@app.route('/food/define/<path:name>')
def food_define_redirect(name):
    return redirect(url_for('food_edit', name=name), 301)


def _read_food_meta(form, unit_type):
    """Extract the optional source/type/std-serving fields from a food-edit POST.
    Empty strings -> None (stored NULL). std_serving_g is ignored for unit-type foods."""
    st = (form.get('source_type', '') or '').strip().lower()
    source_type = st if st in ('restaurant', 'brand', 'homemade') else None
    source_name = (form.get('source_name', '') or '').strip() or None
    if source_type == 'homemade' or source_type is None:
        source_name = None if source_type == 'homemade' else source_name
    tid_raw = (form.get('type_id', '') or '').strip()
    try:
        type_id = int(tid_raw) if tid_raw else None
    except ValueError:
        type_id = None
    std_raw = (form.get('std_serving_g', '') or '').strip()
    if unit_type == 'unit':
        std_serving_g = None            # ignored for count-based foods
    else:
        try:
            std_serving_g = float(std_raw) if std_raw else None
        except ValueError:
            std_serving_g = None
    return {'source_type': source_type, 'source_name': source_name,
            'type_id': type_id, 'std_serving_g': std_serving_g}


# ── Managed food types ──────────────────────────────────────────────────────────
@app.route('/food/types')
def food_types():
    types = get_food_types()
    # attach usage counts so the manage screen can show "N foods" and the delete confirm.
    for t in types:
        t['count'] = count_foods_with_type(t['id'])
    return render_template('food_types.html', food_types=types)


@app.route('/food/types', methods=['POST'])
def food_types_create():
    name = request.form.get('name', '')
    color = request.form.get('color', '') or '#888888'
    _id, err = create_food_type(name, color)
    if err == 'duplicate':
        # Re-render with an inline error rather than a bare 409 page.
        types = get_food_types()
        for t in types:
            t['count'] = count_foods_with_type(t['id'])
        return render_template('food_types.html', food_types=types,
                               error='A type called "%s" already exists.' % name.strip()), 409
    return redirect(url_for('food_types'))


@app.route('/food/types/<int:type_id>/edit', methods=['POST'])
def food_types_edit(type_id):
    name = request.form.get('name', '')
    color = request.form.get('color', '') or '#888888'
    ok, err = update_food_type(type_id, name, color)
    if err == 'duplicate':
        types = get_food_types()
        for t in types:
            t['count'] = count_foods_with_type(t['id'])
        return render_template('food_types.html', food_types=types,
                               error='A type called "%s" already exists.' % name.strip()), 409
    return redirect(url_for('food_types'))


@app.route('/food/types/<int:type_id>/delete', methods=['POST'])
def food_types_delete(type_id):
    delete_food_type(type_id)   # nulls out referencing food_items.type_id; never deletes foods
    return redirect(url_for('food_types'))


@app.route('/command-centre')
def command_centre():
    return render_template('command_centre.html', reconciliations=get_food_reconciliations())


@app.route('/command-centre/reconciliation/<int:rec_id>/dismiss', methods=['POST'])
def reconciliation_dismiss(rec_id):
    db = get_db()
    db.execute('DELETE FROM food_reconciliations WHERE id=?', (rec_id,))
    db.commit()
    db.close()
    return redirect(url_for('command_centre'))


@app.route('/body-weight', methods=['POST'])
def body_weight_log():
    pid = _profile_id()
    weight_str = request.form.get('weight_kg', '').strip()
    date_str = _validate_date(request.form.get('date', ''))
    try:
        weight_kg = float(weight_str)
        if weight_kg > 0:
            log_body_weight(date_str, weight_kg, pid)
    except ValueError:
        pass
    ref = request.referrer or ''
    if ref.startswith(request.host_url):
        return redirect(ref)
    return redirect(url_for('dashboard'))


@app.route('/api/weight-history')
def api_weight_history():
    """Body-weight series for the home weight chart's range toggle.
    Returns [{date, weight_kg}] newest-first, scoped to the active profile."""
    try:
        days = int(request.args.get('days', 30))
    except (TypeError, ValueError):
        days = 30
    days = max(2, min(days, 3650))  # clamp: >=2 points meaningful, <=10y sane cap
    history = get_body_weight_history(_profile_id(), days=days)
    return _json.dumps([dict(r) for r in (history or [])]), 200, {'Content-Type': 'application/json'}


@app.route('/info')
def info():
    return render_template('info.html')


@app.route('/api/muscle-activity')
def api_muscle_activity():
    data = get_muscle_group_activity(21)
    return _json.dumps(data), 200, {'Content-Type': 'application/json'}


@app.route('/api/templates', methods=['GET'])
def api_templates_list():
    pid = _profile_id()
    db = get_db()
    rows = db.execute(
        'SELECT id, name, exercises, created_at, last_used_at FROM session_templates WHERE profile_id=? ORDER BY last_used_at DESC NULLS LAST, created_at DESC',
        (pid,)).fetchall()
    db.close()
    templates = []
    for r in rows:
        exs = _json.loads(r['exercises']) if r['exercises'] else []
        templates.append({'id': r['id'], 'name': r['name'], 'exercise_count': len(exs),
                          'last_used_at': r['last_used_at'], 'created_at': r['created_at']})
    return _json.dumps({'templates': templates}), 200, {'Content-Type': 'application/json'}


@app.route('/api/templates', methods=['POST'])
def api_templates_create():
    pid = _profile_id()
    data = request.get_json(force=True)
    name = (data.get('name') or '').strip()
    exercises = data.get('exercises', [])
    if not name or not exercises:
        return _json.dumps({'error': 'Name and exercises required'}), 400, {'Content-Type': 'application/json'}
    db = get_db()
    db.execute('INSERT INTO session_templates (profile_id, name, exercises, created_at) VALUES (?,?,?,?)',
               (pid, name, _json.dumps(exercises), _datetime.utcnow().isoformat() + 'Z'))
    db.commit()
    db.close()
    return _json.dumps({'ok': True}), 201, {'Content-Type': 'application/json'}


@app.route('/api/templates/<int:tid>', methods=['DELETE'])
def api_templates_delete(tid):
    pid = _profile_id()
    db = get_db()
    db.execute('DELETE FROM session_templates WHERE id=? AND profile_id=?', (tid, pid))
    db.commit()
    db.close()
    return _json.dumps({'ok': True}), 200, {'Content-Type': 'application/json'}


@app.route('/api/templates/<int:tid>/load', methods=['POST'])
def api_templates_load(tid):
    pid = _profile_id()
    db = get_db()
    row = db.execute('SELECT exercises FROM session_templates WHERE id=? AND profile_id=?', (tid, pid)).fetchone()
    if not row:
        db.close()
        return _json.dumps({'error': 'Not found'}), 404, {'Content-Type': 'application/json'}
    db.execute('UPDATE session_templates SET last_used_at=? WHERE id=?',
               (_datetime.utcnow().isoformat() + 'Z', tid))
    db.commit()
    db.close()
    exercises = _json.loads(row['exercises']) if row['exercises'] else []
    return _json.dumps({'exercises': exercises}), 200, {'Content-Type': 'application/json'}


