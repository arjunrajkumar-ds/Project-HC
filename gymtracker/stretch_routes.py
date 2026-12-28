"""
stretch_routes.py — the stretch module (docs/PLAN-stretch-module.md).

Capability-gated ('stretch'); 404 when missing. Reachable for both engines: the scheme
engine enters from Train → Cardio, ladder profiles from the home Today chip (S11).
All JSON writes carry the app's X-CSRF-Token (checked globally in require_profile).
"""
from datetime import date as _date, datetime as _dt, timedelta as _td

from flask import Blueprint, abort, jsonify, redirect, render_template, request, session, url_for

from . import stretch_db as S
from . import settings as ST
from .database import has_capability

bp = Blueprint('stretch', __name__, url_prefix='/stretch')

TYPE_LABEL = {'warmup': 'Warm-up', 'cooldown': 'Cooldown', 'recovery': 'Recovery', 'custom': 'Custom'}


def _pid():
    return session.get('profile_id', 1)


def _today():
    try:
        from .gym_bank import training_today
        return training_today()
    except Exception:
        return _date.today().isoformat()


@bp.before_request
def _guard():
    if not has_capability(_pid(), 'stretch'):
        abort(404)


def _cfg(pid):
    return {k[len('stretch.'):]: ST.get_setting(k, pid) for k in ST.SETTINGS if k.startswith('stretch.')}


def _err(msg, code=400):
    return jsonify(ok=False, error=str(msg)), code


def _body():
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}


def _training_context(pid):
    """(context, hours_since_training, last_kind) — scheme engine's modern gym log. Best-effort."""
    try:
        from .gym_bank import _gym_db
        c = _gym_db()
        r = c.execute('SELECT MAX(recorded_at) AS t FROM gym_progression').fetchone()
        c.close()
        if r and r['t']:
            t = _dt.fromisoformat(str(r['t']).replace('Z', '')[:19])
            h = max(0.0, (_dt.now() - t).total_seconds() / 3600.0)
            if h < 3:
                return 'post-training', round(h, 2), 'gym'
            return ('rest day' if h > 20 else 'pre-training'), round(h, 2), 'gym'
    except Exception:
        pass
    return None, None, None


def _suggest(routines, ctx):
    want = {'post-training': 'cooldown', 'pre-training': 'warmup', 'rest day': 'recovery'}.get(ctx, 'recovery')
    for r in routines:
        if r['is_preset'] and r['type'] == want:
            return r
    return routines[0] if routines else None


@bp.route('/')
def hub():
    pid = _pid()
    cfg = _cfg(pid)
    routines = S.list_routines(pid, cfg['hold_multiplier'], cfg['scale_dynamic'])
    ctx, _, _ = _training_context(pid)
    today = _date.fromisoformat(_today())
    monday = today - _td(days=today.weekday())
    days = S.stretch_days(pid, monday.isoformat(), (monday + _td(days=6)).isoformat())
    week = []
    for i in range(7):
        d = monday + _td(days=i)
        week.append(dict(iso=d.isoformat(), short=d.strftime('%a')[:1], num=d.day, done=d.isoformat() in days,
                         today=d == today))
    return render_template('stretch/hub.html', routines=routines, suggest=_suggest(routines, ctx), context=ctx,
                           week=week, recent=S.recent_sessions(pid, 5), open_sid=S.open_session_for(pid, today.isoformat()),
                           TYPE_LABEL=TYPE_LABEL, cfg=cfg)


@bp.route('/r/<slug>')
def preview(slug):
    pid = _pid()
    cfg = _cfg(pid)
    r = S.get_routine(slug, pid, cfg['hold_multiplier'], cfg['scale_dynamic'])
    if r is None:
        abort(404)
    base = S.get_routine(slug, pid, 1.0, cfg['scale_dynamic'])
    return render_template('stretch/preview.html', r=r, base=base, cfg=cfg,
                           areas={a['slug']: a['label'] for a in S.list_areas()}, TYPE_LABEL=TYPE_LABEL)


@bp.route('/play/<int:sid>')
def play(sid):
    pid = _pid()
    s = S.get_session(sid, pid)
    if s is None:
        abort(404)
    if s['status'] != 'open':
        return redirect(url_for('stretch.session_detail', sid=sid))
    return render_template('stretch/play.html', s=s, cfg=_cfg(pid), areas=S.list_areas())


@bp.route('/build')
@bp.route('/build/<int:rid>')
def build(rid=None):
    pid = _pid()
    r = S.get_routine(rid, pid) if rid else None
    if rid and (r is None or r['is_preset']):
        abort(404)
    return render_template('stretch/build.html', r=r, moves=S.list_moves(pid), areas=S.list_areas(),
                           TYPE_LABEL=TYPE_LABEL)


@bp.route('/session/<int:sid>')
def session_detail(sid):
    s = S.get_session(sid, _pid())
    if s is None:
        abort(404)
    return render_template('stretch/session.html', s=s, by_ord={x['ord']: x for x in s['steps']},
                           areas={a['slug']: a['label'] for a in S.list_areas()}, TYPE_LABEL=TYPE_LABEL)


@bp.route('/api/session', methods=['POST'])
def api_start():
    pid = _pid()
    d = _body()
    cfg = _cfg(pid)
    try:
        mult = ST.coerce('stretch.hold_multiplier', d.get('multiplier') or cfg['hold_multiplier'])
    except ST.SettingError as e:
        return _err(e)
    ctx, hrs, kind = _training_context(pid)
    try:
        sid = S.start_session(pid, int(d.get('routine_id')), _today(), mult, cfg['scale_dynamic'],
                              client_id=d.get('client_id'),
                              context=dict(context=ctx, hours_since_training=hrs, last_training_kind=kind,
                                           device=(request.user_agent.string or '')[:120], app_version='stretch-1'))
        if d.get('pre'):
            S.save_ratings(sid, pid, 'pre', d['pre'])
    except (S.StretchError, TypeError, ValueError) as e:
        return _err(e)
    return jsonify(ok=True, session_id=sid, url=url_for('stretch.play', sid=sid))


@bp.route('/api/session/<int:sid>/step', methods=['POST'])
def api_step(sid):
    d = _body()
    try:
        S.log_step(sid, _pid(), int(d['ord']), int(d['planned_s']), int(d['actual_s']), d['outcome'], d.get('flag'))
        if d.get('events'):
            S.log_events(sid, _pid(), d['events'])
    except (S.StretchError, KeyError, TypeError, ValueError) as e:
        return _err(e, 422)
    return jsonify(ok=True)


@bp.route('/api/session/<int:sid>/finish', methods=['POST'])
def api_finish(sid):
    d = _body()
    try:
        S.finish_session(sid, _pid(), notes=(d.get('notes') or '')[:1000] or None, ratings=d.get('ratings'),
                         feel=d.get('feel'), context=d.get('context'))
    except S.StretchError as e:
        return _err(e, 422)
    return jsonify(ok=True, url=url_for('stretch.session_detail', sid=sid))


@bp.route('/api/session/<int:sid>/abandon', methods=['POST'])
def api_abandon(sid):
    S.abandon_session(sid, _pid())
    return jsonify(ok=True, url=url_for('stretch.hub'))


@bp.route('/api/routine', methods=['POST'])
@bp.route('/api/routine/<int:rid>', methods=['PUT', 'DELETE'])
def api_routine(rid=None):
    pid = _pid()
    try:
        if request.method == 'DELETE':
            S.archive_routine(pid, rid)
            return jsonify(ok=True, url=url_for('stretch.hub'))
        d = _body()
        nid = S.save_routine(pid, d.get('name'), d.get('type', 'custom'), d.get('steps') or [], rid)
    except S.StretchError as e:
        return _err(e, 409 if 'read-only' in str(e) else 400)
    return jsonify(ok=True, id=nid, url=url_for('stretch.preview', slug=S.get_routine(nid, pid)['slug']))


@bp.route('/api/routine/<int:rid>/duplicate', methods=['POST'])
def api_duplicate(rid):
    try:
        nid = S.duplicate_routine(_pid(), rid)
    except S.StretchError as e:
        return _err(e)
    return jsonify(ok=True, id=nid, url=url_for('stretch.build', rid=nid))


@bp.route('/api/move', methods=['POST'])
def api_move():
    try:
        nid = S.save_move(_pid(), _body())
    except (S.StretchError, TypeError, ValueError) as e:
        return _err(e)
    return jsonify(ok=True, move=[x for x in S.list_moves(_pid()) if x['id'] == nid][0])
