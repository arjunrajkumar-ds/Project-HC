/* GymSim — shared simulation engine for the /train logging concepts.
 *
 * Every concept page loads data.js (real bank + tracks from tracker.db) and this
 * file, then renders its own UI from `sim.state` and choreographs `events`.
 * The rules mirror logic/ (cycle program) closely enough to feel real:
 *   - classification by log order (D2, D59, D61 R4b)
 *   - rung passes on the D64 grid, T1 mastery 3 / others 5 (D40)
 *   - slots belong to the plan's groups (D60); day goal = T1 · T1 · 3×T2
 *   - standing goals SH/AR/CO at 3 sets, SH via a shoulders T1 (D14)
 *   - supersets (multiple logger tabs) unlock in phase 2 only: both T1s Finished
 *
 * API (all synchronous):
 *   const sim = GymSim.create();
 *   sim.subscribe((state, events, meta) => ...)   // meta.silent = true on jumps/reset
 *   sim.logSet(exId, {w, r})  or {w, s} for timed   → events[]
 *   sim.undo() · sim.finishStep(key) · sim.skipPrimer(i) · sim.setP2(key, exId)
 *   sim.open(exId)            // single logger (replaces tabs unless superset)
 *   sim.addTab(exId)          // → {ok, reason}; superset needs phase 2
 *   sim.closeTab(exId) · sim.focusTab(exId)
 *   sim.next()                // perform the next scripted demo action (animated)
 *   sim.jump('plan'|'t1'|'phase2'|'done') · sim.reset()
 *   sim.track(exId)           // live rung track (before/after/today/hi/suggested)
 *   sim.clinch(exId, w, r)    // rung indices this set WOULD newly pass today
 *   sim.prefill(exId)         // {w, r, sets, rung} suggested inputs
 *   sim.functions(group)      // movement patterns with recency + exercises
 *   sim.history(exId)         // past days (newest first) + today
 *   sim.timeline()            // today's sets, chronological, with phase tags
 *   GymSim.EX[id], GymSim.byName(name), GymSim.group(g), GymSim.fmtW(w), GymSim.PHASE
 */
(function(){
  const D = window.GYM_DATA;
  const EX = {}; D.exercises.forEach(e => { EX[e.id] = e; });
  const byName = n => D.exercises.find(e => e.name === n);
  const GROUPS = {}; D.groups.forEach(g => { GROUPS[g.key] = g; });
  const STAND = {shoulders: 'sh', arms: 'ar', core: 'co'};
  const STAND_G = {sh: 'shoulders', ar: 'arms', co: 'core'};
  const REST = {1: 180, 2: 120, 3: 90, 4: 90};
  const SUPPORT_SETS = 3;
  const PHASE = {
    warm: {label: 'Warm-up', short: 'WU'}, fj1: {label: 'Primer 1', short: 'P1'}, fj2: {label: 'Primer 2', short: 'P2'},
    pr1: {label: 'Primer 1', short: 'P1'}, pr2: {label: 'Primer 2', short: 'P2'},
    t1a: {label: 'T1 #1', short: 'T1'}, t1b: {label: 'T1 #2', short: 'T1'}, t2: {label: 'Supporting T2', short: 'T2'},
    'goal:sh': {label: 'Shoulders goal', short: 'SH'}, 'goal:ar': {label: 'Arms goal', short: 'AR'}, 'goal:co': {label: 'Core goal', short: 'CO'},
  };

  // ── accumulation (mirrors gymtracker/accumulation.py, D64) ──────────────────
  const timed = tt => tt === 'time' || tt === 'weight_time';
  const pairsOf = e => (e.track && e.track.rungs || []).map(l => { const m = l.match(/(\d+)×(\d+)/); return [+m[1], +m[2]]; });
  function twoSetCredit(e, pairs, vals){
    if(e.tier !== 1 || timed(e.tt) || vals.length !== 2 || !pairs.length) return null;
    const low = Math.min(...vals), top = Math.max(...pairs.map(p => p[1]));
    if(low < top) return null;
    const vol = vals[0] + vals[1]; let best = null;
    pairs.forEach(([n, t], i) => { if(t <= low && n * t <= vol){ const k = [n * t, -n, i];
      if(!best || k[0] > best[0] || (k[0] === best[0] && k[1] > best[1])) best = k; } });
    return best ? best[2] : null;
  }
  function dayPasses(e, vals){
    const pairs = pairsOf(e);
    const out = pairs.map(([need, tgt]) => vals.filter(v => v >= tgt).length >= need ? 1 : 0);
    const c = twoSetCredit(e, pairs, vals); if(c != null) out[c] = 1;
    return out;
  }
  const wkey = w => Math.round((+w || 0) * 4) / 4;
  const valOf = (e, s) => timed(e.tt) ? (s.s || 0) : (s.r || 0);
  function bestForDay(e, sets){
    if(!e.track || !e.track.rungs || !sets.length) return null;
    const by = {}; sets.forEach(s => { (by[wkey(s.w)] = by[wkey(s.w)] || []).push(valOf(e, s)); });
    const floor = pairsOf(e)[0][1]; let bk = null, best = null;
    Object.keys(by).forEach(w => { const p = dayPasses(e, by[w]), hi = p.lastIndexOf(1), q = by[w].filter(v => v >= floor).length, k = [hi, q, +w];
      if(!bk || k[0] > bk[0] || (k[0] === bk[0] && (k[1] > bk[1] || (k[1] === bk[1] && k[2] > bk[2])))){ bk = k; best = {weight: +w, passes: p, q, hi}; } });
    return best;
  }

  // ── the scenario: Wed 16 Dec, Legs + Shoulders (most overdue on the clocks) ──
  const id = n => byName(n).id;
  const BASE_PLAN = () => ({
    groups: ['legs', 'shoulders'],
    lifts: {legs: id('DB Bulgarian SS'), shoulders: id('BB Overhead Press')},
    primer: {legs: id('Leg Extensions'), shoulders: id('Fa Jin : Face Pulls')},
    p2: {t2: id('Calf Raises'), goals: {sh: null, ar: id('DB Skullcrusher'), co: id('Cable Crunch')}},
  });
  const S = (n, w, r) => ({do: 'set', id: id(n), w, r});
  const SCRIPT = [
    {do: 'open', id: id('Leg Extensions')},
    S('Leg Extensions', 25, 10), S('Leg Extensions', 25, 10), {do: 'finish', key: 'pr1'},
    {do: 'open', id: id('DB Bulgarian SS')},
    S('DB Bulgarian SS', 40, 6), S('DB Bulgarian SS', 40, 6), S('DB Bulgarian SS', 40, 6), S('DB Bulgarian SS', 40, 6), {do: 'finish', key: 't1a'},
    {do: 'open', id: id('Fa Jin : Face Pulls')},
    S('Fa Jin : Face Pulls', 15, 12), S('Fa Jin : Face Pulls', 15, 12), {do: 'finish', key: 'pr2'},
    {do: 'open', id: id('BB Overhead Press')},
    S('BB Overhead Press', 50, 6), S('BB Overhead Press', 50, 6), S('BB Overhead Press', 50, 5), S('BB Overhead Press', 50, 5), {do: 'finish', key: 't1b'},
    {do: 'superset', ids: [id('Calf Raises'), id('DB Skullcrusher'), id('Cable Crunch')]},
    S('Calf Raises', 30, 12), S('DB Skullcrusher', 30, 10), S('Cable Crunch', 72, 10),
    S('Calf Raises', 30, 12), S('DB Skullcrusher', 30, 10), S('Cable Crunch', 72, 10),
    S('Calf Raises', 30, 12), S('DB Skullcrusher', 30, 10), S('Cable Crunch', 72, 10),
    {do: 'finish', key: 't2'}, {do: 'finish', key: 'ar'}, {do: 'finish', key: 'co'},
    {do: 'end'},
  ];
  const STAGES = {plan: 0, t1: SCRIPT.findIndex(a => a.do === 'finish' && a.key === 't1a') + 1,
    phase2: SCRIPT.findIndex(a => a.do === 'superset'), done: SCRIPT.length - 1};
  const START_MIN = 17 * 60 + 42;      // 17:42 sim clock

  function create(){
    let st, subs = [], scriptPos = 0;
    function fresh(){
      st = {plan: BASE_PLAN(), sets: [], closed: [], skips: [], tabs: {ids: [], active: null, round: 1}, clock: START_MIN,
            rest: null, ended: false, nextId: 1};
      scriptPos = 0;
    }
    fresh();

    // classification by log order (cycle.classify, simplified)
    function classify(){
      const G = st.plan.groups, seenT1 = new Set(); let anyT1 = false;
      const prim = {}; Object.entries(st.plan.primer).forEach(([g, i]) => { if(i) prim[i] = g; });
      const slotSets = [0, 0];
      st.sets.forEach(s => { const e = EX[s.id];
        if(e.tier === 1){ let k = G.indexOf(e.g); if(k < 0) k = slotSets[0] === 0 ? 0 : (slotSets[1] === 0 ? 1 : 0);
          s.phase = k ? 't1b' : 't1a'; slotSets[k]++; seenT1.add(G[k]); anyT1 = true; }
        else if(e.tier === 4){ const k = G.indexOf(e.g); s.phase = k === 1 ? 'fj2' : k === 0 ? 'fj1' : 'warm'; }
        else if(!anyT1 || (prim[s.id] && !seenT1.has(prim[s.id]))) s.phase = 'warm';
        else if(['chest', 'back', 'legs'].includes(e.g) || G.includes(e.g)) s.phase = 't2';
        else s.phase = 'goal:' + STAND[e.g];
      });
    }
    const working = exId => st.sets.filter(s => s.id === exId && s.phase !== 'warm' && EX[s.id].tier !== 4);

    function track(exId){
      const e = EX[exId]; if(!e || !e.track || !e.track.rungs) return e && e.track ? Object.assign({kind: 'count'}, e.track) : null;
      const t = e.track, ws = working(exId), b = bestForDay(e, ws);
      const w = b ? b.weight : t.weight;
      const before = (w === t.weight || w == null) ? t.before.slice() : t.before.map(() => 0);
      const today = b ? b.passes : before.map(() => 0);
      const after = before.map((v, i) => v + today[i]);
      const M = t.mastery, newlyMastered = after.map((v, i) => v >= M && before[i] < M ? i : -1).filter(i => i >= 0);
      return {kind: 'ladder', rungs: t.rungs, pairs: pairsOf(e), weight: w, before, today, after, mastery: M,
        hi: after.reduce((h, v, i) => v > 0 ? i : h, -1), hiBefore: before.reduce((h, v, i) => v > 0 ? i : h, -1),
        suggested: t.suggested, stretch: t.stretch, newlyMastered,
        oneAway: after.map((v, i) => v === M - 1 ? i : -1).filter(i => i >= 0),
        mastered: after.every(v => v >= M), next: w != null ? [w + 5, w + 10] : []};
    }
    function clinch(exId, w, r){
      const e = EX[exId]; if(!e || !e.track || !e.track.rungs) return [];
      classify(); const ws = working(exId).filter(s => wkey(s.w) === wkey(w));
      const now = ws.length ? dayPasses(e, ws.map(s => valOf(e, s))) : pairsOf(e).map(() => 0);
      const nxt = dayPasses(e, ws.map(s => valOf(e, s)).concat([r]));
      return nxt.map((v, i) => v && !now[i] ? i : -1).filter(i => i >= 0);
    }
    function prefill(exId){
      const e = EX[exId], t = e && e.track; const last = st.sets.filter(s => s.id === exId).slice(-1)[0];
      if(last) return {w: last.w, r: timed(e.tt) ? last.s : last.r, sets: null, rung: null};
      if(!t || !t.rungs){ const h = e.hist[0]; return {w: h ? h.sets[0][0] : 0, r: h ? h.sets[0][1] : 10, sets: 2, rung: null}; }
      const [n, r] = pairsOf(e)[t.suggested];
      return {w: t.weight || 0, r, sets: n, rung: t.rungs[t.suggested]};
    }

    // skeleton: pillars + triangle (ui-components § Twin Pillars, D60/D61)
    function skeleton(){
      const G = st.plan.groups;
      const slots = G.map((g, i) => { const key = i ? 't1b' : 't1a', ss = st.sets.filter(s => s.phase === key);
        const exId = ss.length ? ss[0].id : st.plan.lifts[g], t = exId ? track(exId) : null, e = EX[exId];
        const passN = t && t.kind === 'ladder' ? t.today.reduce((a, v) => a + v, 0) : 0;
        return {key, i, group: g, color: GROUPS[g].color, label: GROUPS[g].label, exId, name: e ? e.name : null, planned: !ss.length,
          sets: ss.length, passN, best: passN ? t.rungs[t.today.lastIndexOf(1)] : null, done: ss.length > 0, closed: st.closed.includes(key),
          weight: t ? t.weight : null};
      });
      const primers = G.map((g, i) => { const key = i ? 'pr2' : 'pr1', exId = st.plan.primer[g], e = EX[exId];
        const n = st.sets.filter(s => (EX[s.id].tier === 4 && EX[s.id].g === g) || (s.id === exId && s.phase === 'warm')).length;
        const t1started = slots[i].sets > 0;
        return {key, i, group: g, exId, name: e ? e.name : null, kind: e && e.tier === 4 ? 'fajin' : 'warmup', sets: n, target: 2,
          done: n >= 2, skipped: st.skips.includes(key) || (t1started && n === 0), na: !e, closed: st.closed.includes(key)};
      });
      const pick = (pred, planned) => { const by = {}; st.sets.forEach(s => { if(pred(s)) (by[s.id] = by[s.id] || []).push(s); });
        const ids = Object.keys(by).map(Number); if(!ids.length) return {exId: planned || null, n: 0};
        const chosen = ids.includes(planned) ? planned : ids.sort((a, b) => by[b].length - by[a].length)[0];
        return {exId: chosen, n: by[chosen].length}; };
      const t2p = pick(s => s.phase === 't2', st.plan.p2.t2), t2t = t2p.exId ? track(t2p.exId) : null;
      const t2 = Object.assign(t2p, {name: t2p.exId ? EX[t2p.exId].name : null, ok: t2p.n >= SUPPORT_SETS, target: SUPPORT_SETS,
        passN: t2t && t2t.kind === 'ladder' ? t2t.today.reduce((a, v) => a + v, 0) : 0, closed: st.closed.includes('t2')});
      const goals = {};
      ['sh', 'ar', 'co'].forEach(k => { const viaI = G.indexOf(STAND_G[k]);
        if(viaI >= 0){ goals[k] = {k, group: STAND_G[k], via: 'T1 #' + (viaI + 1), exId: slots[viaI].exId, name: slots[viaI].name, n: slots[viaI].sets, ok: slots[viaI].sets > 0, target: 1, closed: true}; return; }
        const g = pick(s => s.phase === 'goal:' + k, st.plan.p2.goals[k]);
        goals[k] = Object.assign(g, {k, group: STAND_G[k], via: null, name: g.exId ? EX[g.exId].name : null, ok: g.n >= SUPPORT_SETS, target: SUPPORT_SETS, closed: st.closed.includes(k)}); });
      const warmUnplanned = st.sets.filter(s => s.phase === 'warm' && !Object.values(st.plan.primer).includes(s.id)).length;
      const unlocked = slots[0].sets > 0 && slots[1].sets > 0;
      const ready = unlocked && t2.ok;
      const phase2 = st.closed.includes('t1a') && st.closed.includes('t1b');
      const missing = [['T1 #1', slots[0].done], ['T1 #2', slots[1].done], ['T2', t2.ok]].filter(x => !x[1]).map(x => x[0]);
      return {slots, primers, t2, goals, warm: warmUnplanned, unlocked, ready, phase2, missing,
        allGoals: ['sh', 'ar', 'co'].every(k => goals[k].ok)};
    }

    // the guided flow (D61): next unclosed step
    function nextStep(sk){
      const order = [['pr1', sk.primers[0]], ['t1a', sk.slots[0]], ['pr2', sk.primers[1]], ['t1b', sk.slots[1]], ['t2', sk.t2],
        ['sh', sk.goals.sh], ['ar', sk.goals.ar], ['co', sk.goals.co]];
      for(const [k, v] of order){
        if(st.closed.includes(k)) continue;
        if((k === 'pr1' || k === 'pr2') && (v.skipped || v.na || v.done)) continue;
        if(['sh', 'ar', 'co'].includes(k) && (v.via || !v.exId)) continue;
        return {key: k, exId: v.exId, name: v.name, label: PHASE[k] ? PHASE[k].label : k};
      }
      return null;
    }

    function stats(){
      const ws = st.sets.filter(s => s.phase !== 'warm' && EX[s.id].tier !== 4);
      const vol = ws.reduce((a, s) => a + (s.w || 0) * (s.r || 0), 0);
      const ids = [...new Set(st.sets.map(s => s.id))];
      const passes = ids.reduce((a, i) => { const t = track(i); return a + (t && t.kind === 'ladder' ? t.today.reduce((x, v) => x + v, 0) : 0); }, 0);
      const mastered = ids.reduce((a, i) => { const t = track(i); return a.concat(t && t.kind === 'ladder' ? t.newlyMastered.map(k => ({id: i, rung: t.rungs[k]})) : []); }, []);
      const first = st.sets[0], last = st.sets[st.sets.length - 1];
      return {sets: st.sets.length, working: ws.length, volume: Math.round(vol), passes, mastered,
        start: first ? first.t : null, end: last ? last.t : null, mins: first ? last.t - first.t : 0};
    }

    function state(){
      classify();
      const sk = skeleton();
      return {plan: st.plan, sets: st.sets.slice(), closed: st.closed.slice(), tabs: JSON.parse(JSON.stringify(st.tabs)),
        skeleton: sk, next: nextStep(sk), canSuperset: sk.phase2, rest: st.rest, clock: st.clock, ended: st.ended,
        stats: stats(), scriptPos, scriptLen: SCRIPT.length, nextAction: describe(SCRIPT[scriptPos])};
    }
    function describe(a){
      if(!a) return null;
      if(a.do === 'set') return 'Log ' + EX[a.id].name + ' ' + fmtW(a.w, EX[a.id]) + ' × ' + a.r;
      if(a.do === 'open') return 'Open ' + EX[a.id].name;
      if(a.do === 'finish') return 'Finished · ' + (PHASE[a.key] ? PHASE[a.key].label : a.key);
      if(a.do === 'superset') return 'Superset: ' + a.ids.map(i => EX[i].name).join(' + ');
      if(a.do === 'end') return 'Finish session';
    }

    // diff two states → ordered events for choreography (motion § 4)
    function diff(a, b, set){
      const ev = [], A = a.skeleton, B = b.skeleton;
      if(set){ const e = EX[set.id]; ev.push({type: 'set', set, ex: e, phase: set.phase, group: e.g});
        const ta = a.tracks[set.id], tb = track(set.id);
        if(tb && tb.kind === 'ladder'){ const gained = tb.today.map((v, i) => v && !(ta && ta.today[i]) ? i : -1).filter(i => i >= 0);
          if(gained.length) ev.push({type: 'pass', exId: set.id, rungs: gained, labels: gained.map(i => tb.rungs[i])});
          const nm = tb.newlyMastered.filter(i => !(ta && ta.newlyMastered.includes(i)));
          if(nm.length) ev.push({type: 'mastered', exId: set.id, rungs: nm, labels: nm.map(i => tb.rungs[i])});
          if(tb.mastered && !(ta && ta.mastered)) ev.push({type: 'weightMastered', exId: set.id, next: tb.next}); }
      }
      B.primers.forEach((p, i) => { if(p.done && !A.primers[i].done) ev.push({type: 'primerDone', slot: i}); });
      B.slots.forEach((s, i) => { if(s.sets > A.slots[i].sets) ev.push({type: 'slotSet', slot: i, n: s.sets});
        if(s.passN && !A.slots[i].passN) ev.push({type: 'slotPass', slot: i, best: s.best}); });
      if(B.t2.n > A.t2.n) ev.push({type: 't2Set', n: B.t2.n});
      ['sh', 'ar', 'co'].forEach(k => { if(B.goals[k].ok && !A.goals[k].ok) ev.push({type: 'goal', k}); });
      if(B.unlocked && !A.unlocked) ev.push({type: 'unlock'});
      if(B.ready && !A.ready) ev.push({type: 'ready'});
      if(B.allGoals && !A.allGoals) ev.push({type: 'allGoals'});
      if(B.phase2 && !A.phase2) ev.push({type: 'phase2'});
      return ev;
    }
    function snapshotTracks(){ const o = {}; new Set(st.sets.map(s => s.id)).forEach(i => { o[i] = track(i); }); return o; }
    function emit(events, meta){ const s = state(); subs.forEach(f => f(s, events || [], meta || {})); return events || []; }

    function logSet(exId, v, silent){
      classify(); const before = Object.assign(state(), {tracks: snapshotTracks()}), e = EX[exId];
      const set = {uid: st.nextId++, id: exId, w: v.w != null ? +v.w : 0, r: timed(e.tt) ? null : +v.r, s: timed(e.tt) ? +(v.s || v.r) : null, t: st.clock};
      st.sets.push(set); classify();
      if(!st.tabs.ids.includes(exId)){ st.tabs = {ids: [exId], active: exId, round: 1}; }
      let rest = REST[e.tier] || 90, roundDone = true;
      if(st.tabs.ids.length > 1){ const i = st.tabs.ids.indexOf(exId), nx = (i + 1) % st.tabs.ids.length;
        st.tabs.active = st.tabs.ids[nx]; roundDone = nx === 0; if(roundDone) st.tabs.round++;
        rest = roundDone ? Math.max(...st.tabs.ids.map(i => REST[EX[i].tier] || 90)) : 15; }
      st.rest = {from: st.clock, dur: rest, roundDone, after: exId};
      st.clock += Math.max(1, Math.round((rest + 50) / 60));
      const ev = diff(before, state(), set); ev.push({type: 'rest', dur: rest, roundDone, superset: st.tabs.ids.length > 1});
      return silent ? ev : emit(ev);
    }
    function undo(){ const s = st.sets.pop(); if(!s) return []; st.clock = s.t; st.rest = null; return emit([{type: 'undo', set: s}]); }
    function finishStep(key, silent){
      classify(); const before = Object.assign(state(), {tracks: {}});
      if(!st.closed.includes(key)) st.closed.push(key);
      const ev = diff(before, state(), null); ev.unshift({type: 'closed', key});
      if(['t1a', 't1b', 't2', 'pr1', 'pr2'].includes(key) && st.tabs.ids.length === 1) st.tabs = {ids: [], active: null, round: 1};
      return silent ? ev : emit(ev);
    }
    function skipPrimer(i){ const k = i ? 'pr2' : 'pr1'; if(!st.skips.includes(k)) st.skips.push(k); return emit([{type: 'primerSkipped', slot: i}]); }
    function setP2(k, exId){ if(k === 't2') st.plan.p2.t2 = exId; else st.plan.p2.goals[k] = exId; return emit([{type: 'plan'}]); }
    function open(exId, silent){ if(st.tabs.ids.length > 1 && st.tabs.ids.includes(exId)) st.tabs.active = exId;
      else st.tabs = {ids: [exId], active: exId, round: 1}; return silent ? [] : emit([{type: 'open', exId}]); }
    function addTab(exId, silent){
      if(st.tabs.ids.includes(exId)){ st.tabs.active = exId; if(!silent) emit([{type: 'focus', exId}]); return {ok: true}; }
      if(st.tabs.ids.length >= 1 && !skeleton().phase2) return {ok: false, reason: 'Supersets unlock in phase 2, once both T1s are Finished.'};
      if(st.tabs.ids.length >= 4) return {ok: false, reason: 'Four loggers at most.'};
      st.tabs.ids.push(exId); if(!st.tabs.active) st.tabs.active = exId;
      if(!silent) emit([{type: 'tabAdded', exId, n: st.tabs.ids.length}]);
      return {ok: true};
    }
    function closeTab(exId){ const i = st.tabs.ids.indexOf(exId); if(i < 0) return [];
      st.tabs.ids.splice(i, 1); if(st.tabs.active === exId) st.tabs.active = st.tabs.ids[Math.min(i, st.tabs.ids.length - 1)] || null;
      return emit([{type: 'tabClosed', exId}]); }
    function focusTab(exId){ if(st.tabs.ids.includes(exId)) st.tabs.active = exId; return emit([{type: 'focus', exId}]); }
    function superset(ids, silent){ st.tabs = {ids: [], active: null, round: 1}; ids.forEach(i => addTab(i, true)); st.tabs.active = ids[0];
      return silent ? [] : emit([{type: 'superset', ids}]); }
    function end(silent){ st.ended = true; st.tabs = {ids: [], active: null, round: 1}; return silent ? [] : emit([{type: 'sessionEnd', stats: stats()}]); }

    function run(a, silent){
      if(!a) return [];
      if(a.do === 'set') return logSet(a.id, a, silent);
      if(a.do === 'open') return open(a.id, silent);
      if(a.do === 'finish') return finishStep(a.key, silent);
      if(a.do === 'superset') return superset(a.ids, silent);
      if(a.do === 'end') return end(silent);
    }
    function next(){ const a = SCRIPT[scriptPos]; if(!a) return []; scriptPos++; return run(a, false); }
    function jump(stage){ fresh(); const n = STAGES[stage] || 0; for(let i = 0; i < n; i++){ run(SCRIPT[i], true); scriptPos = i + 1; }
      st.rest = null; return emit([{type: 'jump', stage}], {silent: true}); }

    function functions(g){
      const today = new Set(st.sets.filter(s => s.phase !== 'warm').map(s => EX[s.id].g + '.' + EX[s.id].fn));
      return D.functions.filter(f => f.g === g).map(f => ({key: f.key, label: f.label, g, days: today.has(g + '.' + f.key) ? 0 : f.days,
        hitToday: today.has(g + '.' + f.key), exercises: D.exercises.filter(e => e.g === g && e.fn === f.key).map(e => ({id: e.id, name: e.name, tier: e.tier}))}));
    }
    function history(exId){ const e = EX[exId]; const t = st.sets.filter(s => s.id === exId);
      const todayRow = t.length ? [{d: '2026-12-16', today: true, sets: t.map(s => [s.w, s.r != null ? s.r : s.s]), phase: t[0].phase}] : [];
      return todayRow.concat(e.hist); }
    function timeline(){ classify(); const G = st.plan.groups;
      return st.sets.map(s => { let ph = s.phase; const pi = G.findIndex(g => st.plan.primer[g] === s.id);
        if(ph === 'warm' && pi >= 0) ph = 'pr' + (pi + 1);
        return Object.assign({}, s, {ex: EX[s.id], tagKey: ph, tag: PHASE[ph] || {label: ph, short: '?'}}); }); }

    return {
      get state(){ return state(); },
      subscribe(f){ subs.push(f); f(state(), [], {silent: true}); return () => { subs = subs.filter(x => x !== f); }; },
      logSet: (i, v) => logSet(i, v, false), undo, finishStep: k => finishStep(k, false), skipPrimer, setP2,
      open: i => open(i, false), addTab: i => addTab(i, false), closeTab, focusTab, superset: ids => superset(ids, false), end: () => end(false),
      next, jump, reset: () => jump('plan'), track: i => { classify(); return track(i); }, clinch, prefill, functions, history, timeline,
      script: SCRIPT, stages: STAGES,
    };
  }

  function fmtW(w, e){ if(e && e.bw && !w) return 'BW'; if(w == null) return '—'; return (w % 1 ? w.toFixed(1) : String(w | 0)) + ' kg'; }
  function fmtClock(m){ const h = Math.floor(m / 60), mm = m % 60; return String(h).padStart(2, '0') + ':' + String(mm).padStart(2, '0'); }
  function fmtDay(d){ const x = new Date(d + 'T12:00:00'); return x.toLocaleDateString('en-AU', {weekday: 'short', day: 'numeric', month: 'short'}); }
  function daysAgo(d){ return Math.round((new Date('2026-12-16T12:00:00') - new Date(d + 'T12:00:00')) / 864e5); }

  window.GymSim = {create, EX, byName, group: g => GROUPS[g], GROUPS, DATA: D, PHASE, REST, SUPPORT_SETS, fmtW, fmtClock, fmtDay, daysAgo, timed};
})();
