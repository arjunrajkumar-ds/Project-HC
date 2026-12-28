"""
apply_stretch_stageBF.py — wire the stretch module + Admin into existing files.
Each file is backed up as <file>.bak-stretch-<ts> before editing. Each edit is an
anchored insertion; if an anchor isn't found the edit is skipped and reported (no partial
guesses). Re-running is safe: edits carry a marker and are skipped if already present.
"""
import os, shutil, sys
from datetime import datetime

R = globals().get('REPO_OVERRIDE') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TS = datetime.now().strftime('%Y%m%d-%H%M%S')
MARK = 'STRETCH-MODULE'
report = []


def edit(rel, anchor, insert, where='after', once=True):
    p = os.path.join(R, rel)
    s = open(p, encoding='utf-8').read()
    if MARK in insert and insert.strip().splitlines()[0] in s:
        report.append(('skip (already)', rel, anchor[:50])); return
    tag = '%s:%s' % (MARK, insert.strip().splitlines()[0][:40])
    if tag in s or insert.strip() in s:
        report.append(('skip (already)', rel, anchor[:50])); return
    if anchor not in s:
        report.append(('ANCHOR MISSING', rel, anchor[:60])); return
    bak = p + '.bak-stretch-' + TS
    if not os.path.exists(bak):
        shutil.copy2(p, bak)
    if where == 'after':
        s = s.replace(anchor, anchor + insert, 1)
    elif where == 'before':
        s = s.replace(anchor, insert + anchor, 1)
    open(p, 'w', encoding='utf-8').write(s)
    report.append(('ok', rel, anchor[:50]))


# ── app.py: blueprints, context, streak union, home chip data ──────────
edit('gymtracker/app.py', 'app.register_blueprint(mt_bp)\n', """# STRETCH-MODULE: stretch + admin blueprints (docs/PLAN-stretch-module.md)
from .stretch_routes import bp as stretch_bp
from .admin_routes import bp as admin_bp
app.register_blueprint(stretch_bp)
app.register_blueprint(admin_bp)


@app.context_processor
def _inject_stretch_admin():
    # STRETCH-MODULE: capability flags + window.CFG for every template
    try:
        from . import settings as _st
        _pid_ = session.get('profile_id')
        if not _pid_:
            return {'has_stretch': False, 'has_admin': False, 'client_settings': {}}
        _caps = get_profile_capabilities(_pid_)
        return {'has_stretch': 'stretch' in _caps, 'has_admin': 'admin' in _caps,
                'client_settings': _st.client_settings(_pid_)}
    except Exception:
        return {'has_stretch': False, 'has_admin': False, 'client_settings': {}}
""")

# streak: union stretch days that qualify (S19) into the scheme streak
p = os.path.join(R, 'gymtracker/app.py'); s = open(p, encoding='utf-8').read()
old = """    if gym_days is not None:
        streak = cycle_streak(gym_days, today)
        streak['days'] = streak['sessions']
        streak['today'] = today.isoformat() in set(gym_days)"""
new = """    if gym_days is not None:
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
        streak['today'] = today.isoformat() in set(_all_days)"""
if 'STRETCH-MODULE (S19)' in s:
    report.append(('skip (already)', 'app.py', 'streak union'))
elif old in s:
    s = s.replace(old, new, 1); open(p, 'w', encoding='utf-8').write(s); report.append(('ok', 'app.py', 'streak union (scheme)'))
else:
    report.append(('ANCHOR MISSING', 'app.py', 'streak union'))

# ladder streak: legacy consecutive days — also count stretch days
s = open(p, encoding='utf-8').read()
old = """        gym_dates = {r['date'] for r in gym_rows}
        streak_days = 0"""
new = """        gym_dates = {r['date'] for r in gym_rows}
        try:  # STRETCH-MODULE (S19, ladder)
            from . import stretch_db as _sdb
            if has_capability(profile_id, 'stretch'):
                gym_dates |= set(_sdb.stretch_days(profile_id, (today - timedelta(days=400)).isoformat(),
                                                   today.isoformat(), streak_only=True).keys())
        except Exception:
            pass
        streak_days = 0"""
if 'STRETCH-MODULE (S19, ladder)' in s:
    report.append(('skip (already)', 'app.py', 'ladder streak'))
elif old in s:
    s = s.replace(old, new, 1); open(p, 'w', encoding='utf-8').write(s); report.append(('ok', 'app.py', 'streak union (ladder)'))
else:
    report.append(('ANCHOR MISSING', 'app.py', 'ladder streak'))

# week_days: add stretch info per day (additive key) — inside _build_week_days
s = open(p, encoding='utf-8').read()
old = """            'activities': acts, 'active': 'gym' in acts, 'cycle': cyc})
    return week_days, week_cycle"""
new = """            'activities': acts, 'active': 'gym' in acts, 'cycle': cyc})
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
    return week_days, week_cycle"""
if 'STRETCH-MODULE (§ 14)' in s:
    report.append(('skip (already)', 'app.py', 'week_days stretch'))
elif old in s:
    s = s.replace(old, new, 1); open(p, 'w', encoding='utf-8').write(s); report.append(('ok', 'app.py', 'week_days stretch'))
else:
    report.append(('ANCHOR MISSING', 'app.py', 'week_days stretch'))

# _home_v2_week: carry stretch into the grid cell
s = open(p, encoding='utf-8').read()
old = """        cell = {'date': wd['date'], 'day_short': wd['day_short'], 'day_num': wd['day_num'],
                'is_today': d == today, 'cal': cs, 'prot': ps, 'acts': acts}"""
new = old + """
        cell['stretch'] = wd.get('stretch')  # STRETCH-MODULE grid"""
if 'STRETCH-MODULE grid' in s:
    report.append(('skip (already)', 'app.py', 'grid stretch'))
elif old in s:
    s = s.replace(old, new, 1); open(p, 'w', encoding='utf-8').write(s); report.append(('ok', 'app.py', 'grid stretch'))
else:
    report.append(('ANCHOR MISSING', 'app.py', 'grid stretch'))

# dashboard(): stretch_today for the home chip
s = open(p, encoding='utf-8').read()
old = """    ctx['current_engine'] = descriptor

    return render_template('home.html', **ctx)"""
new = """    ctx['current_engine'] = descriptor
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

    return render_template('home.html', **ctx)"""
if 'STRETCH-MODULE home chip' in s:
    report.append(('skip (already)', 'app.py', 'dashboard chip'))
elif old in s:
    s = s.replace(old, new, 1); open(p, 'w', encoding='utf-8').write(s); report.append(('ok', 'app.py', 'dashboard chip'))
else:
    report.append(('ANCHOR MISSING', 'app.py', 'dashboard chip'))

# make has_capability importable in app.py (it already imports it from .database — verify)
s = open(p, encoding='utf-8').read()
report.append(('check', 'app.py', 'has_capability imported: %s' % ('has_capability' in s.split('\n', 20)[9] or ' has_capability,' in s[:4000])))

# ── database.py: init stretch + settings inside init_db ────────────────
d = os.path.join(R, 'gymtracker/database.py'); s = open(d, encoding='utf-8').read()
old = """    conn.commit()
    _init_swim_v2(conn)
    conn.close()"""
new = """    conn.commit()
    _init_swim_v2(conn)
    # STRETCH-MODULE: settings registry + stretch tables/presets/capabilities
    try:
        from . import settings as _settings, stretch_db as _stretch_db
        _settings.ensure_schema(conn)
        _stretch_db.init_stretch(conn)
    except Exception as _e:  # never block app start on the new module
        print('stretch init skipped:', _e)
    conn.close()"""
if 'STRETCH-MODULE: settings registry' in s:
    report.append(('skip (already)', 'database.py', 'init'))
elif old in s:
    shutil.copy2(d, d + '.bak-stretch-' + TS); s = s.replace(old, new, 1); open(d, 'w', encoding='utf-8').write(s); report.append(('ok', 'database.py', 'init_db hook'))
else:
    report.append(('ANCHOR MISSING', 'database.py', 'init_db end'))

# ── train.html: Stretch door under the Muay Thai door (scheme Train only) ──
t = os.path.join(R, 'templates/train.html'); s = open(t, encoding='utf-8').read()
old = "            + (mtHere ? mtDoor() : '')"
new = "            + (mtHere ? mtDoor() + stDoor() : '')"
css_anchor = "#mt-panel { min-height:70vh; }"
css = """
/* STRETCH-MODULE door (Cardio → Stretch, S7) — chalk, matches .mt-door geometry */
.st-door { display:flex; align-items:center; gap:12px; width:100%; text-align:left; cursor:pointer; text-decoration:none;
           background:rgba(205,214,224,.05); border:1px solid rgba(205,214,224,.22); border-radius:var(--radius-md);
           padding:14px 14px; margin:0 0 6px; min-height:60px; -webkit-tap-highlight-color:transparent; color:inherit; }
.st-door:active { background:rgba(205,214,224,.10); }
.st-door .mdn { font-size:15px; font-weight:600; color:var(--text-strong); display:block; }
.st-door .mds { font-family:var(--font-mono); font-size:7.5px; letter-spacing:.09em; text-transform:uppercase; color:var(--dimmer); display:block; margin-top:3px; }
.st-door .mdm { margin-left:auto; font-family:var(--font-mono); font-size:9px; color:var(--dimmer); flex:none; }
.st-door .mdm.live { color:#cdd6e0; }
.st-door .mdc { font-family:var(--font-mono); font-size:15px; color:#cdd6e0; flex:none; }
.st-door svg { width:22px; height:22px; color:#cdd6e0; flex:none; }
"""
js_anchor = "function mtDoor(){"
js = """// STRETCH-MODULE: Cardio → Stretch door (S7). Server says if the profile has it.
const ST_DOOR = {{ {'on': has_stretch, 'today': (stretch_door_meta or '')} | tojson }};
function stDoor(){
    if(!ST_DOOR.on) return '';
    return '<a class="st-door" href="/stretch/">'
        + '<svg viewBox="0 0 24 24"><use href="#ico-stretch"/></svg>'
        + '<span class="pcol"><span class="mdn">Stretch</span>'
        + '<span class="mds">Warm-up · Cooldown · Recovery</span></span>'
        + '<span class="mdm' + (ST_DOOR.today ? ' live' : '') + '">' + esc(ST_DOOR.today || '3 routines') + '</span>'
        + '<span class="mdc">&rsaquo;</span></a>';
}
"""
changed = False
if 'STRETCH-MODULE door' in s:
    report.append(('skip (already)', 'train.html', 'door'))
elif old in s and css_anchor in s and js_anchor in s:
    shutil.copy2(t, t + '.bak-stretch-' + TS)
    s = s.replace(old, new, 1).replace(css_anchor, css_anchor + css, 1).replace(js_anchor, js + js_anchor, 1)
    # icon sprite once
    s = s.replace('<div class="toast" id="toast"></div>', "{% include 'stretch/_icon.html' %}\n<div class=\"toast\" id=\"toast\"></div>", 1)
    open(t, 'w', encoding='utf-8').write(s); report.append(('ok', 'train.html', 'door + css + js + icon'))
else:
    report.append(('ANCHOR MISSING', 'train.html', 'door (%s/%s/%s)' % (old in s, css_anchor in s, js_anchor in s)))

# train route: stretch_door_meta (today's stretch label). Find the train() render.
s = open(p, encoding='utf-8').read()
if 'stretch_door_meta' in s:
    report.append(('skip (already)', 'app.py', 'train meta'))
else:
    s2 = s.replace("""@app.context_processor
def _inject_stretch_admin():""", """def _stretch_door_meta():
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
def _inject_stretch_admin():""", 1)
    s2 = s2.replace("""        return {'has_stretch': 'stretch' in _caps, 'has_admin': 'admin' in _caps,
                'client_settings': _st.client_settings(_pid_)}""", """        _scheme = get_workout_engine(_pid_) == 'scheme'
        return {'has_stretch': 'stretch' in _caps and _scheme,  # S11: Train door only for scheme
                'has_stretch_any': 'stretch' in _caps, 'has_admin': 'admin' in _caps,
                'stretch_door_meta': _stretch_door_meta() if ('stretch' in _caps and _scheme
                                                              and request.path.startswith('/train')) else '',
                'client_settings': _st.client_settings(_pid_)}""", 1)
    if s2 != s:
        open(p, 'w', encoding='utf-8').write(s2); report.append(('ok', 'app.py', 'train meta + S11 gating'))
    else:
        report.append(('ANCHOR MISSING', 'app.py', 'train meta'))

# ── home.html: icon sprite + home chip + admin cog ─────────────────────
h = os.path.join(R, 'templates/home.html'); s = open(h, encoding='utf-8').read()
old = """<div class="hv-grid">
{# ── Today radials: calories + protein (shared) ───────────────────────── #}"""
new = """<div class="hv-grid">
{# STRETCH-MODULE: icon sprite + Stretch chip (S11) #}
{% include 'stretch/_icon.html' %}
{% if has_stretch_any and stretch_today %}{% include 'stretch/_home_chip.html' %}{% endif %}
{# ── Today radials: calories + protein (shared) ───────────────────────── #}"""
if 'STRETCH-MODULE: icon sprite' in s:
    report.append(('skip (already)', 'home.html', 'chip'))
elif old in s:
    shutil.copy2(h, h + '.bak-stretch-' + TS); s = s.replace(old, new, 1); open(h, 'w', encoding='utf-8').write(s); report.append(('ok', 'home.html', 'chip + sprite'))
else:
    report.append(('ANCHOR MISSING', 'home.html', 'hv-grid open'))
s = open(h, encoding='utf-8').read()
old = """<a href="/profiles" class="sw"""
if 'STRETCH-MODULE admin cog' in s:
    report.append(('skip (already)', 'home.html', 'cog'))
elif old in s:
    s = s.replace(old, """{% if has_admin %}<a href="/admin/settings" class="sw" title="Admin" aria-label="Admin" style="margin-left:6px">{# STRETCH-MODULE admin cog #}<span class="msym" style="font-size:15px;vertical-align:-3px">settings</span></a>{% endif %}""" + old, 1)
    open(h, 'w', encoding='utf-8').write(s); report.append(('ok', 'home.html', 'admin cog'))
else:
    report.append(('ANCHOR MISSING', 'home.html', 'profile switch link'))

# ── _this_week.html: stretch icon row under Training ───────────────────
w = os.path.join(R, 'templates/_this_week.html'); s = open(w, encoding='utf-8').read()
old = """      {% endif %}
    {% endfor %}
  </div>
  {% if last_session %}"""
new = """      {% endif %}
    {% endfor %}
    {# STRETCH-MODULE row (§ 14): icon only, never gold; S20 both shown. #}
    {% if has_stretch_any and g | selectattr('stretch') | list %}
      <span class="tw-rl" title="Stretch"><svg width="16" height="16" style="color:#cdd6e0"><use href="#ico-stretch"/></svg></span>
      {% for d in g %}<div class="tw-cell{% if d.is_today %} today{% endif %}" title="{{ ('Stretch · ' ~ d.stretch.name ~ ' ' ~ d.stretch.minutes ~ ' min') if d.stretch else 'Stretch · ' ~ d.day_short }}">
        {% if d.stretch %}<a href="/stretch/session/{{ d.stretch.session_id }}" class="tw-st" style="color:#cdd6e0;box-shadow:inset 0 0 0 1.5px rgba(205,214,224,.4);background:rgba(205,214,224,.08)"><svg width="12" height="12"><use href="#ico-stretch"/></svg></a>
        {% else %}<span class="tw-st up"></span>{% endif %}</div>{% endfor %}
    {% endif %}
  </div>
  {% if last_session %}"""
if 'STRETCH-MODULE row' in s:
    report.append(('skip (already)', '_this_week.html', 'row'))
elif old in s:
    shutil.copy2(w, w + '.bak-stretch-' + TS); s = s.replace(old, new, 1); open(w, 'w', encoding='utf-8').write(s); report.append(('ok', '_this_week.html', 'stretch row'))
else:
    report.append(('ANCHOR MISSING', '_this_week.html', 'grid end'))

# ── _week_strip.html: icon next to the dot (both home screens, if used) ─
ws = os.path.join(R, 'templates/_week_strip.html'); s = open(ws, encoding='utf-8').read()
old = """            <span class="week-dot"{% if not day.active %} style="visibility:hidden"{% endif %}></span>"""
new = """            <span style="display:flex;gap:3px;align-items:center;height:9px">{# STRETCH-MODULE strip #}
              <span class="week-dot"{% if not day.active %} style="{{ 'display:none' if day.stretch else 'visibility:hidden' }}"{% endif %}></span>
              {% if day.stretch %}<svg width="9" height="9" style="color:#cdd6e0" aria-label="Stretch {{ day.stretch.minutes }} min"><use href="#ico-stretch"/></svg>{% endif %}
            </span>"""
if 'STRETCH-MODULE strip' in s:
    report.append(('skip (already)', '_week_strip.html', 'icon'))
elif old in s:
    shutil.copy2(ws, ws + '.bak-stretch-' + TS); s = s.replace(old, new, 1); open(ws, 'w', encoding='utf-8').write(s); report.append(('ok', '_week_strip.html', 'icon'))
else:
    report.append(('ANCHOR MISSING', '_week_strip.html', 'dot'))

# ── _week_board.html: stretch badge on day tiles (cycle board) ─────────
wb = os.path.join(R, 'templates/_week_board.html'); s = open(wb, encoding='utf-8').read()
old = """                <span class="wb-day-num{% if not d.is_today and not cyc and not other %} muted{% endif %}">{{ d.day_num }}</span>"""
new = old + """
                {% if d.stretch %}<svg width="10" height="10" style="color:#cdd6e0;position:absolute;right:2px;top:2px" aria-label="Stretch"><use href="#ico-stretch"/></svg>{% endif %}{# STRETCH-MODULE board #}"""
if 'STRETCH-MODULE board' in s:
    report.append(('skip (already)', '_week_board.html', 'badge'))
elif old in s:
    shutil.copy2(wb, wb + '.bak-stretch-' + TS); s = s.replace(old, new, 1).replace('.wbc-d{', '.wbc-d{position:relative;', 1); open(wb, 'w', encoding='utf-8').write(s); report.append(('ok', '_week_board.html', 'badge'))
else:
    report.append(('ANCHOR MISSING', '_week_board.html', 'day num'))

# ── base.html: window.CFG (server-fed JS settings, § 8.3 rule 3) ────────
b = os.path.join(R, 'templates/base.html'); s = open(b, encoding='utf-8').read()
old = '{% block extra_js %}{% endblock %}'
new = '<script>window.CFG = {{ (client_settings or {}) | tojson }};</script>{# STRETCH-MODULE CFG #}\n    ' + old
if 'STRETCH-MODULE CFG' in s:
    report.append(('skip (already)', 'base.html', 'CFG'))
elif old in s:
    shutil.copy2(b, b + '.bak-stretch-' + TS); s = s.replace(old, new, 1); open(b, 'w', encoding='utf-8').write(s); report.append(('ok', 'base.html', 'window.CFG'))
else:
    report.append(('ANCHOR MISSING', 'base.html', 'extra_js'))

# ── sw.js: precache stretch assets if a list exists ────────────────────
sw = os.path.join(R, 'static/js/sw.js'); s = open(sw, encoding='utf-8').read()
if '/static/stretch/' in s:
    report.append(('skip (already)', 'sw.js', 'assets'))
elif "'/static/mt/mannequin.js'" in s:
    shutil.copy2(sw, sw + '.bak-stretch-' + TS)
    s = s.replace("'/static/mt/mannequin.js'", "'/static/mt/mannequin.js', '/static/stretch/stretch.css', '/static/stretch/poses.js', '/static/stretch/pose_svg.js', '/static/stretch/rig3d.js', '/static/stretch/player.js'", 1)
    open(sw, 'w', encoding='utf-8').write(s); report.append(('ok', 'sw.js', 'precache'))
else:
    report.append(('note', 'sw.js', 'no precache list with mannequin.js — left untouched (network fallback)'))

for r_ in report:
    print('%-16s %-20s %s' % r_)
