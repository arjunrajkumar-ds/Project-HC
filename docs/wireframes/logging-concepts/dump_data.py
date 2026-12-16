import json, sys, datetime as dt
import os; sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))
from gymtracker import accumulation as acc
from gymtracker import gym_bank as gb
conn = gb._gym_db()
NOW = dt.datetime(2026, 12, 16, 18, 10)
COL = {'chest':'#e07a7a','back':'#6b93c9','legs':'#7fb069','shoulders':'#d4a574','arms':'#6bb0a8','core':'#a785c2'}
LBL = {'chest':'Chest','back':'Back','legs':'Legs','shoulders':'Shoulders','arms':'Arms','core':'Core'}
GROUPS = ['chest','back','legs','shoulders','arms','core']
fns = [dict(r) for r in conn.execute("select muscle_group g, key, label, sort_order from gym_functions where muscle_group in (%s) order by muscle_group, sort_order" % ','.join('?'*len(GROUPS)), GROUPS)]
rows = [dict(r) for r in conn.execute("select * from gym_exercises where is_enabled=1 and archived_at is null and muscle_group!='cardio' order by muscle_group, function, tier, sort_order")]
def tday(ts):
    t = dt.datetime.fromisoformat(ts)
    return (t - dt.timedelta(hours=4)).date().isoformat()
exs = []
for ex in rows:
    t = acc.exercise_track(ex)
    sets = [dict(r) for r in conn.execute("select weight_kg w, reps r, duration_s s, phase, recorded_at ts, session_id sid from gym_progression where exercise_id=? order by recorded_at, id", (ex['id'],))]
    byday = {}
    for s in sets: byday.setdefault(tday(s['ts']), []).append(s)
    hist = []
    for d in sorted(byday, reverse=True)[:8]:
        ss = byday[d]
        work = [x for x in ss if x['phase'] != 'warm']
        p = {}
        if t.get('kind') == 'ladder' and work:
            pb = acc.passes_by_weight(ex['tier'], ex['tracking_type'], [{'weight_kg':x['w'],'reps':x['r'],'duration_s':x['s']} for x in work])
            p = {str(k): [i for i,v in enumerate(vv) if v] for k,vv in pb.items()}
        hist.append({'d': d, 'sets': [[x['w'], x['r'] if ex['tracking_type']!='time' else x['s']] for x in ss], 'phase': ss[0]['phase'], 'passes': p})
    e = {'id': ex['id'], 'name': ex['name'], 'tier': ex['tier'], 'g': ex['muscle_group'], 'fn': ex['function'], 'tt': ex['tracking_type'], 'bw': not ex['is_weighted']}
    if t.get('kind') == 'ladder':
        e['track'] = {k: t[k] for k in ('rungs','weight','before','suggested','stretch','mastery','weights_known')}
    elif t.get('kind') == 'count':
        e['track'] = {'kind': 'count', 'target': 2}
    e['hist'] = hist
    exs.append(e)
# function last-trained (working sets)
fn_last = {}
for r in conn.execute("select e.muscle_group g, e.function f, max(p.recorded_at) ts from gym_progression p join gym_exercises e on e.id=p.exercise_id where (p.phase is null or p.phase!='warm') group by e.muscle_group, e.function"):
    if r['f']: fn_last[r['g']+'.'+r['f']] = r['ts']
for f in fns:
    ts = fn_last.get(f['g']+'.'+f['key'])
    f['last'] = ts
    f['days'] = None if not ts else round((NOW - dt.datetime.fromisoformat(ts)).total_seconds()/86400, 1)
# cycle clocks
clocks = {}
for g in ['chest','back','legs','shoulders']:
    r = conn.execute("select max(p.recorded_at) ts from gym_progression p join gym_exercises e on e.id=p.exercise_id where e.tier=1 and e.muscle_group=? and (p.phase is null or p.phase!='warm')", (g,)).fetchone()
    clocks[g] = round((NOW - dt.datetime.fromisoformat(r['ts'])).total_seconds()/3600, 1)
# sessions
sess = []
for s in conn.execute("select id, performed_at, ended_at, kind from gym_sessions order by performed_at desc limit 14"):
    ps = [dict(r) for r in conn.execute("select p.phase, p.recorded_at ts, e.name, e.muscle_group g, e.tier, p.weight_kg w, p.reps r from gym_progression p join gym_exercises e on e.id=p.exercise_id where p.session_id=? order by p.recorded_at, p.id", (s['id'],))]
    if not ps: continue
    t1 = []
    for ph in ('t1a','t1b'):
        x = [p for p in ps if p['phase']==ph]
        if x: t1.append({'g': x[0]['g'], 'name': x[0]['name'], 'n': len(x), 'top': max(p['w'] or 0 for p in x)})
    blocks = []
    for p in ps:
        if blocks and blocks[-1]['name']==p['name']: blocks[-1]['n'] += 1
        else: blocks.append({'name': p['name'], 'g': p['g'], 'phase': p['phase'], 'n': 1, 'ts': p['ts'][11:16]})
    first = dt.datetime.fromisoformat(ps[0]['ts']); last = dt.datetime.fromisoformat(ps[-1]['ts'])
    sess.append({'id': s['id'], 'day': tday(s['performed_at']), 'kind': s['kind'], 'sets': len(ps), 'mins': round((last-first).total_seconds()/60), 't1': t1, 'blocks': blocks,
                 'vol': round(sum((p['w'] or 0)*(p['r'] or 0) for p in ps if p['phase']!='warm'))})
out = {'now': NOW.isoformat(), 'groups': [{'key': g, 'label': LBL[g], 'color': COL[g]} for g in GROUPS], 'functions': fns, 'exercises': exs, 'clocks': clocks, 'cycleHours': 48, 'sessions': sess}
open(sys.argv[1], 'w').write('/* Generated from a copy of tracker.db on 2026-12-16 by dump_data.py. Real bank, real tracks. */\nwindow.GYM_DATA = ' + json.dumps(out, separators=(',', ':'), default=str) + ';\n')
print(len(exs), 'exercises;', len(sess), 'sessions; clocks', clocks)
for f in fns: print(f['g'], f['key'], f['days'])
