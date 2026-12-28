"""
apply_stretch_stageB2.py — make the moved settings live (PLAN § 8.3, Stage B2).

settings.apply_live() pushes each global setting's effective value onto the module global it
replaces (gym_bank.ROLLOVER_HOUR, cycle.CYCLE_HOURS, …) at the start of every request, then
recomputes the derived values (gym_bank.TODAY_SQL, cycle.LABEL). Code that reads the global at
call time (including in-function `from x import CONST`) sees the live value. Extra rewrites:
  * def-time default args (cycle_streak max_gap, gym_pace weeks) → resolved at call
  * JS mirrors (train_cycle.js MIN_RUNGS / SUPPORT_SETS) → window.CFG
  * Muay Thai quick-drill defaults → window.CFG (localStorage keeps the last pick)
  * window.CFG moved into <head>
Backups: <file>.bak-stretchB2-<ts>. Idempotent (marker 'STRETCH-B2').
"""
import os, shutil
from datetime import datetime

R = globals().get('REPO_OVERRIDE') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TS = datetime.now().strftime('%Y%m%d-%H%M%S')
out = []


def _bak(p):
    b = p + '.bak-stretchB2-' + TS
    if not os.path.exists(b):
        shutil.copyfile(p, b)


def patch(rel, old, new, label):
    p = os.path.join(R, rel)
    s = open(p, encoding='utf-8').read()
    if new in s:
        out.append(('skip', rel, label)); return
    if old not in s:
        out.append(('ANCHOR MISSING', rel, label)); return
    _bak(p)
    open(p, 'w', encoding='utf-8').write(s.replace(old, new, 1))
    out.append(('ok', rel, label))


LIVE = '''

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
'''
p = os.path.join(R, 'gymtracker/settings.py'); s = open(p, encoding='utf-8').read()
if 'STRETCH-B2' in s:
    out.append(('skip', 'settings.py', 'apply_live'))
else:
    _bak(p); open(p, 'w', encoding='utf-8').write(s + LIVE); out.append(('ok', 'settings.py', 'apply_live'))

patch('gymtracker/app.py', '# STRETCH-MODULE: stretch + admin blueprints (docs/PLAN-stretch-module.md)\n',
      '''# STRETCH-MODULE: stretch + admin blueprints (docs/PLAN-stretch-module.md)
@app.before_request
def _apply_live_settings():
    # STRETCH-B2: Admin global settings → module globals (one query)
    try:
        from . import settings as _st_live
        _st_live.apply_live()
    except Exception as _e:
        app.logger.warning('apply_live failed: %s', _e)
''', 'before_request apply_live')


def default_arg(sig_old, sig_new, line):
    """Swap a def-time default for None and resolve it after the docstring."""
    p = os.path.join(R, 'gymtracker/app.py'); s = open(p, encoding='utf-8').read()
    if sig_new in s:
        out.append(('skip', 'app.py', sig_new[:30])); return
    i = s.find(sig_old)
    if i < 0:
        out.append(('ANCHOR MISSING', 'app.py', sig_old[:30])); return
    _bak(p)
    j = s.find('\n', i) + 1
    body = s[j:]
    stripped = body.lstrip()
    if stripped.startswith('"""'):
        q0 = body.find('"""'); q1 = body.find('"""', q0 + 3) + 3
        k = body.find('\n', q1) + 1
    else:
        k = 0
    s = s[:i] + sig_new + '\n' + body[:k] + line + body[k:]
    open(p, 'w', encoding='utf-8').write(s); out.append(('ok', 'app.py', sig_new[:30]))


default_arg('def cycle_streak(days_desc, today, max_gap=STREAK_MAX_GAP):',
            'def cycle_streak(days_desc, today, max_gap=None):  # STRETCH-B2',
            '    max_gap = STREAK_MAX_GAP if max_gap is None else max_gap\n')
default_arg('def gym_pace(days_desc, monday, weeks=PACE_WEEKS):',
            'def gym_pace(days_desc, monday, weeks=None):  # STRETCH-B2',
            '    weeks = PACE_WEEKS if weeks is None else weeks\n')

patch('static/js/train_cycle.js', 'const MIN_RUNGS = 3;',
      "const MIN_RUNGS = (window.CFG && window.CFG['ladder.min_rungs']) || 3;  // STRETCH-B2", 'MIN_RUNGS')
patch('static/js/train_cycle.js', 'const SUPPORT_SETS = 3;     // D60, mirrors cycle.SUPPORT_SETS',
      "const SUPPORT_SETS = (window.CFG && window.CFG['cycle.support_sets']) || 3;     // D60, mirrors cycle.SUPPORT_SETS · STRETCH-B2", 'SUPPORT_SETS')

patch('templates/muay_thai.html',
      "const st = Object.assign({minutes: 20, mode: 'blocks', theme: 'any', roundS: 180, restS: 90}, LS('mt_qd_settings_v2', {}));",
      "const _C = window.CFG || {};  // STRETCH-B2: Admin defaults; localStorage keeps the last pick\n"
      "const st = Object.assign({minutes: _C['mt.quickdrill.minutes'] || 20, mode: _C['mt.quickdrill.mode'] || 'blocks', theme: 'any',\n"
      "                          roundS: _C['mt.quickdrill.round_s'] || 180, restS: (_C['mt.quickdrill.rest_s'] != null ? _C['mt.quickdrill.rest_s'] : 90)}, LS('mt_qd_settings_v2', {}));",
      'MT defaults')

p = os.path.join(R, 'templates/base.html'); s = open(p, encoding='utf-8').read()
old = '<script>window.CFG = {{ (client_settings or {}) | tojson }};</script>{# STRETCH-MODULE CFG #}\n    '
if 'STRETCH-B2 CFG' in s:
    out.append(('skip', 'base.html', 'CFG → head'))
elif old in s and '</head>' in s:
    _bak(p)
    s = s.replace(old, '', 1).replace('</head>', '<script>window.CFG = {{ (client_settings or {}) | tojson }};</script>{# STRETCH-B2 CFG #}\n</head>', 1)
    open(p, 'w', encoding='utf-8').write(s); out.append(('ok', 'base.html', 'CFG → head'))
else:
    out.append(('ANCHOR MISSING', 'base.html', 'CFG'))

for o in out:
    print('%-15s %-28s %s' % o)
