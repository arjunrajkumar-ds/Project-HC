"""
admin_routes.py — Admin panel (docs/PLAN-stretch-module.md § 8). Profile 1 only.

Guard: the active profile must hold 'admin' (404 otherwise); writes also require
profile 1 (S2). No PIN (S17). CSRF is enforced app-wide by require_profile.
"""
import csv
import io
from datetime import datetime

from flask import Blueprint, Response, abort, jsonify, render_template, request, session

from . import settings as ST
from .database import (get_db, get_macro_goals, get_profile_capabilities, grant_capability, has_capability,
                       revoke_capability, set_macro_goals)

bp = Blueprint('admin', __name__, url_prefix='/admin')

CAPS = [
    ('stretch', 'Stretch', 'Train → Cardio (scheme) · home chip (all)'),
    ('gym_panels', 'Gym panels', 'Home: session, recovery, week, summary, mastery'),
    ('food_goals', 'Food goals', 'Home: weekly food quest log'),
    ('nicotine_counter', 'Nicotine', 'Home: private daily counter'),
    ('admin', 'Admin', 'This panel'),
]
MACRO_FIELDS = [('calories', 'Calorie goal', 'kcal', 500, 10000, 10), ('protein_g', 'Protein goal', 'g', 0, 500, 1),
                ('carbs_g', 'Carbs goal', 'g', 0, 1000, 1), ('fat_g', 'Fat goal', 'g', 0, 400, 1)]


def _pid():
    return session.get('profile_id', 1)


@bp.before_request
def _guard():
    if not has_capability(_pid(), 'admin'):
        abort(404)
    if request.method != 'GET' and _pid() != 1:
        abort(404)


def _err(msg, code=400):
    return jsonify(ok=False, error=str(msg)), code


def _profiles():
    c = get_db()
    try:
        return [dict(r) for r in c.execute('SELECT id, name, workout_engine FROM profiles ORDER BY id')]
    finally:
        c.close()


@bp.route('/settings')
def settings_page():
    profiles = _profiles()
    try:
        pv = int(request.args.get('p', 1))
    except ValueError:
        pv = 1
    if pv not in {p['id'] for p in profiles}:
        pv = 1
    groups = {}
    for row in ST.snapshot(pv):
        groups.setdefault(row['group'], []).append(row)
    try:
        from .ml import features as F
        ml = F.data_stats()
    except Exception as e:
        ml = {'error': str(e)}
    return render_template('admin/settings.html', profiles=profiles, pv=pv, groups=groups,
                           caps={p['id']: get_profile_capabilities(p['id']) for p in profiles}, CAPS=CAPS,
                           macros=dict(get_macro_goals(pv)), MACRO_FIELDS=MACRO_FIELDS, log=ST.recent_log(20), ml=ml,
                           tab=request.args.get('tab', 'profile'))


@bp.route('/api/setting', methods=['PATCH', 'DELETE'])
def api_setting():
    d = request.get_json(silent=True) or {}
    key, scope = d.get('key'), d.get('scope', 'global')
    try:
        if request.method == 'DELETE':
            ST.reset_setting(key, scope, _pid())
        else:
            ST.set_setting(key, scope, d.get('value'), _pid())
        v, src = ST.resolve(key, None if scope == 'global' else int(str(scope).split(':')[-1]))
    except (ST.SettingError, ValueError, TypeError) as e:
        return _err(e)
    return jsonify(ok=True, key=key, value=v, source=src)


@bp.route('/api/settings/reset', methods=['POST'])
def api_reset_all():
    scope = (request.get_json(silent=True) or {}).get('scope', 'global')
    for k in ST.SETTINGS:
        try:
            ST.reset_setting(k, scope, _pid())
        except ST.SettingError:
            pass
    return jsonify(ok=True)


@bp.route('/api/macro', methods=['PATCH'])
def api_macro():
    d = request.get_json(silent=True) or {}
    try:
        pid, field, v = int(d['profile_id']), d['field'], float(d['value'])
        spec = {f[0]: f for f in MACRO_FIELDS}[field]
    except (KeyError, ValueError, TypeError):
        return _err('bad request')
    if not spec[3] <= v <= spec[4]:
        return _err('%s must be %s–%s' % (spec[1], spec[3], spec[4]))
    cur = dict(get_macro_goals(pid))
    old = cur.get(field)
    cur[field] = round(v) if field == 'calories' else v
    set_macro_goals(cur['calories'], cur['protein_g'], cur['carbs_g'], cur['fat_g'], pid)
    c = get_db()
    try:
        ST.ensure_schema(c)
        c.execute('INSERT INTO app_settings_log (key, scope, old_json, new_json, profile_id, at) VALUES (?,?,?,?,?,?)',
                  ('macro.' + field, 'profile:%d' % pid, str(old), str(cur[field]), _pid(),
                   datetime.utcnow().isoformat() + 'Z'))
        c.commit()
    finally:
        c.close()
    return jsonify(ok=True, value=cur[field])


@bp.route('/api/capability', methods=['PATCH'])
def api_capability():
    d = request.get_json(silent=True) or {}
    try:
        pid, key, on = int(d['profile_id']), d['key'], bool(d['on'])
    except (KeyError, ValueError, TypeError):
        return _err('bad request')
    if key not in {c[0] for c in CAPS}:
        return _err('unknown capability')
    if key == 'admin' and pid == 1 and not on:
        return _err("Can't remove your own admin", 409)
    (grant_capability if on else revoke_capability)(pid, key)
    return jsonify(ok=True, on=on)


@bp.route('/api/ml/consent', methods=['PATCH'])
def api_ml_consent():
    from .ml import features as F
    d = request.get_json(silent=True) or {}
    try:
        F.set_consent(int(d['profile_id']), collect=d.get('collect'), export=d.get('export'))
    except (KeyError, ValueError, TypeError):
        return _err('bad request')
    return jsonify(ok=True)


@bp.route('/api/ml/backfill', methods=['POST'])
def api_ml_backfill():
    from .ml import features as F
    return jsonify(ok=True, n=F.backfill())


@bp.route('/api/ml/export')
def api_ml_export():
    from .ml import features as F
    rows = F.export_rows()
    cols = sorted({k for r in rows for k in r})
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols)
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return Response(buf.getvalue(), mimetype='text/csv',
                    headers={'Content-Disposition': 'attachment; filename=%s.csv' % F.FEATURE_SET})
