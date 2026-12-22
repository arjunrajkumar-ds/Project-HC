/* MT engine — suggestions, workout plans, the live session clock, sound, voice and spaced repetition.
 *   MT.suggest({theme, n})                    → [{combo, score, why}]
 *   MT.plan({minutes, mode, theme, roundS, restS, lineup?}) → {rounds:[{i, mode, combo, calls:[{t, combo, prefix}]}], lineup, ...}
 *   MT.setRoundMode(plan, i, mode) / MT.setRoundCombo(plan, i, combo)
 *   new MT.Session(plan).on('phase'|'tick'|'call'|'warn'|'bell'|'done', fn)  — phases: ready → round → rest → … → done
 *   MT.rate(combo, 'crisp'|'ok'|'sloppy')    → {before, after, dueBefore, dueAfter}
 *   MT.speed (sim-seconds per real second), MT.sound / MT.voice toggles
 */
(function(){
  const M = window.MT;
  M.TODAY = '2026-12-20';
  M.LEVELS = ['New', 'Learning', 'Shaky', 'Solid', 'Sharp', 'Owned'];
  M.THEMES = [
    {k: 'any', label: 'Anything'}, {k: 'new', label: 'Newest'}, {k: 'kicks', label: 'Kicks'},
    {k: 'boxing', label: 'Hands'}, {k: 'counter', label: 'Counters'}, {k: 'clinch', label: 'Knees & elbows'}
  ];
  M.MODES = {
    blocks:   {k: 'blocks',   label: '90 s blocks', short: 'BLK', blurb: 'Two combos a round, 90 s each'},
    focus:    {k: 'focus',    label: 'Focus',    short: 'FOC', blurb: 'One combo, the whole round'},
    callout:  {k: 'callout',  label: 'Callout',  short: 'CALL', blurb: 'A new combo every 20 s'},
    ladder:   {k: 'ladder',   label: 'Ladder',   short: 'LAD', blurb: 'Built up strike by strike'},
    freeflow: {k: 'freeflow', label: 'Freeflow + calls', short: 'FREE', blurb: 'Your work, surprise calls'}
  };
  M.MODE_KEYS = ['blocks', 'focus', 'callout', 'ladder', 'freeflow'];
  M.byId = id => M.COMBOS.find(c => c.id === +id);
  // halves in a blocks round: every half is blockS long except the last, which runs to the bell
  // (2:00 → one 120 s half · 3:00 → 90 + 90 · 5:00 → 90 + 90 + 120)
  M.halves = (roundS, blockS) => { const b = blockS || 90, k = Math.floor(roundS / b + 1e-9), rem = roundS - k * b; return Math.max(1, rem >= 60 ? k + 1 : k); };
  // where a blocks round is at time t: {j, k, start, end}
  M.halfAt = (r, roundS, t) => { const b = r.blockS || 90, k = M.halves(roundS, b), j = Math.min(k - 1, Math.floor(t / b)); return {j, k, start: j * b, end: j === k - 1 ? roundS : (j + 1) * b}; };

  // ── dates ────────────────────────────────────────────────────────────────
  const D = s => new Date(s + 'T12:00:00');
  const days = (a, b) => Math.round((D(b) - D(a)) / 864e5);
  const addDays = (s, n) => { const d = D(s); d.setDate(d.getDate() + Math.round(n)); return d.toISOString().slice(0, 10); };
  M.days = days; M.addDays = addDays;
  M.ago = s => { const n = days(s, M.TODAY); return n <= 0 ? 'today' : n === 1 ? 'yesterday' : n < 7 ? ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'][D(s).getDay()] : n + ' d ago'; };
  M.dueText = s => { const n = days(M.TODAY, s); return n < 0 ? (-n) + ' d overdue' : n === 0 ? 'due today' : n === 1 ? 'due tomorrow' : 'due in ' + n + ' d'; };
  M.fmt = s => { s = Math.max(0, Math.ceil(s)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };

  // ── suggestions (PLAN §3) ────────────────────────────────────────────────
  function themeMatch(c, theme){
    if(!theme || theme === 'any') return 0;
    if(theme === 'new') return days(c.learned, M.TODAY) <= 10 ? 1 : 0;
    if(theme === 'clinch') return c.tags.some(t => t === 'clinch' || t === 'knees' || t === 'elbows') ? 1 : 0;
    if(theme === 'kicks') return c.codes.some(k => M.STRIKES[k].limb === 'leg') ? 1 : 0;
    if(theme === 'boxing') return c.codes.every(k => M.STRIKES[k].limb === 'hand' || M.STRIKES[k].limb === 'defence') ? 1 : c.tags.includes('boxing') ? .5 : 0;
    return c.tags.includes(theme) ? 1 : 0;
  }
  function score(c, theme){
    const overdue = Math.max(0, days(c.due, M.TODAY)), age = days(c.learned, M.TODAY);
    const fresh = age <= 10 ? 6 * (1 - age / 10) + 1 : 0, shaky = (5 - c.level) * .6, tm = themeMatch(c, theme) * 4;
    const s = overdue + fresh + shaky + tm - (days(M.TODAY, c.due) > 0 ? Math.min(6, days(M.TODAY, c.due)) * .8 : 0);
    let why;
    if(fresh && age <= 7) why = {k: 'new', t: 'New · learned ' + M.ago(c.learned)};
    else if(overdue > 0) why = {k: 'due', t: 'Overdue ' + overdue + ' d'};
    else if(c.due === M.TODAY) why = {k: 'due', t: 'Due today'};
    else if(tm) why = {k: 'theme', t: (M.THEMES.find(x => x.k === theme) || {}).label + ' theme'};
    else if(c.level <= 2) why = {k: 'shaky', t: M.LEVELS[c.level] + ' · needs reps'};
    else why = {k: 'keep', t: 'Keep it sharp'};
    if(tm && why.k !== 'theme' && theme !== 'new') why.t += ' · ' + (M.THEMES.find(x => x.k === theme) || {}).label.toLowerCase();
    return {combo: c, score: s, why};
  }
  M.score = score; M.themeMatch = themeMatch;
  M.suggest = (o) => { o = o || {}; const arr = M.COMBOS.map(c => score(c, o.theme)).sort((a, b) => b.score - a.score);
    return o.n ? arr.slice(0, o.n) : arr; };

  // ── plan (PLAN §5) ───────────────────────────────────────────────────────
  function roundCount(minutes, roundS, restS){ return Math.max(1, Math.floor((minutes * 60 + restS) / (roundS + restS))); }
  function callsFor(r, roundS, lineup, seed){
    const calls = [], c = r.combo;
    if(r.mode === 'blocks'){
      const b = r.blockS || 90, k = M.halves(roundS, b); r.combos = r.combos && r.combos.length === k ? r.combos : Array.from({length: k}, (_, j) => (r.combos || [])[j] || c);
      r.blockModes = [];
      for(let j = 0; j < k; j++){
        const cj = r.combos[j] || c, t0 = j * b, t1 = j === k - 1 ? roundS : (j + 1) * b, n = cj.codes.length;
        const built = r.guide && cj.level === 0 && n > 1 && (j === 0 || r.combos[j - 1] !== cj); r.blockModes[j] = built ? 'ladder' : 'focus';
        if(built){ const step = Math.max(10, Math.floor((t1 - t0) * .55 / n));
          for(let q = 1; q <= n; q++) calls.push({t: t0 + (q - 1) * step, combo: cj, prefix: q, build: true, block: j, fresh: q === 1});
          for(let t = t0 + n * step; t < t1 - 8; t += 20) calls.push({t, combo: cj, prefix: n, block: j});
        } else for(let t = t0; t < t1 - 8; t += 30) calls.push({t, combo: cj, prefix: n, block: j, fresh: t === t0});
      }
    } else if(r.mode === 'focus'){ for(let t = 0; t < roundS - 8; t += 30) calls.push({t, combo: c, prefix: c.codes.length}); }
    else if(r.mode === 'ladder'){
      const n = c.codes.length, step = Math.max(12, Math.floor(roundS * .62 / n));
      for(let k = 1; k <= n; k++) calls.push({t: (k - 1) * step, combo: c, prefix: k, build: true});
      for(let t = n * step; t < roundS - 8; t += 20) calls.push({t, combo: c, prefix: n});
    } else if(r.mode === 'callout'){
      const pool = lineup.length ? lineup : [c]; let k = pool.indexOf(c); if(k < 0) k = 0;
      for(let t = 0; t < roundS - 6; t += 20){ calls.push({t, combo: pool[k % pool.length], prefix: pool[k % pool.length].codes.length}); k++; }
    } else { // freeflow + surprise calls
      let rnd = seed || 7; const rand = () => (rnd = (rnd * 9301 + 49297) % 233280) / 233280;
      const pool = lineup.length ? lineup : [c]; let t = 22 + Math.floor(rand() * 14);
      while(t < roundS - 10){ const pick = pool[Math.floor(rand() * pool.length)]; calls.push({t, combo: pick, prefix: pick.codes.length, surprise: true}); t += 25 + Math.floor(rand() * 35); }
    }
    return calls;
  }
  M.plan = function(o){
    o = Object.assign({minutes: 20, mode: 'focus', theme: 'any', roundS: 180, restS: 60}, o);
    const n = roundCount(o.minutes, o.roundS, o.restS), per = o.mode === 'blocks' ? M.halves(o.roundS, o.blockS || 90) : 1;
    const lineup = o.lineup || M.suggest({theme: o.theme, n: o.mode === 'callout' || o.mode === 'freeflow' ? Math.min(6, Math.max(3, n + 1)) : n * per}).map(s => s.combo);
    const rounds = [];
    for(let i = 0; i < n; i++){
      let mode = o.mode;
      if(o.mode === 'mixed') mode = i === 0 ? 'freeflow' : i === n - 1 && n > 2 ? 'callout' : (lineup[(i - 1) % lineup.length].level <= 1 ? 'ladder' : 'focus');
      if(o.mode === 'auto') mode = lineup[i % lineup.length].level <= 0 ? 'ladder' : lineup[i % lineup.length].level <= 2 ? 'focus' : 'callout';
      const combo = lineup[(o.mode === 'mixed' ? Math.max(0, i - 1) : i) % lineup.length];
      const r = {i, mode, combo, blockS: o.blockS || 90, guide: !!o.guide};
      if(mode === 'blocks') r.combos = Array.from({length: per}, (_, j) => lineup[(i * per + j) % lineup.length]);
      r.combo = r.combos ? r.combos[0] : combo;
      rounds.push(r);
    }
    const p = {guide: !!o.guide, blockS: o.blockS || 90, minutes: o.minutes, mode: o.mode, theme: o.theme, roundS: o.roundS, restS: o.restS, rounds, lineup};
    rounds.forEach(r => r.calls = callsFor(r, o.roundS, lineup, r.i * 31 + 7));
    p.totalS = n * o.roundS + (n - 1) * o.restS;
    return p;
  };
  M.setRoundMode = (p, i, mode) => { const r = p.rounds[i]; r.mode = mode; r.calls = callsFor(r, p.roundS, p.lineup, i * 31 + 7); };
  M.setRoundCombo = (p, i, c) => { const r = p.rounds[i]; r.combo = c; if(!p.lineup.includes(c)) p.lineup.push(c); r.calls = callsFor(r, p.roundS, p.lineup, i * 31 + 7); };
  M.replan = p => p.rounds.forEach(r => r.calls = callsFor(r, p.roundS, p.lineup, r.i * 31 + 7));
  M.drilledIn = p => { const set = new Set(); p.rounds.forEach(r => { if(r.mode !== 'freeflow') set.add(r.combo); r.calls.forEach(c => set.add(c.combo)); }); return [...set]; };

  // ── spaced repetition (PLAN §4) ──────────────────────────────────────────
  M.rate = function(c, rating){
    const before = c.level, dueBefore = c.due;
    if(rating === 'crisp'){ c.level = Math.min(5, c.level + 1); c.interval = c.interval ? c.interval * 2.2 : 3; }
    else if(rating === 'ok'){ c.interval = Math.max(2, (c.interval || 1) * 1.3); }
    else { c.level = Math.max(1, c.level - 1); c.interval = 1; }
    if(before === 0 && rating !== 'sloppy') c.level = Math.max(1, c.level);
    c.due = addDays(M.TODAY, c.interval); c.history.push({date: M.TODAY, rating});
    return {before, after: c.level, dueBefore, dueAfter: c.due, interval: c.interval};
  };
  M.preview = (c, rating) => { const snap = {level: c.level, interval: c.interval, due: c.due, history: c.history.slice()};
    const r = M.rate(c, rating); Object.assign(c, snap); return r; };

  // ── sound + voice ────────────────────────────────────────────────────────
  M.speed = 1; M.sound = true; M.voice = true;
  let ac; const actx = () => { try { ac = ac || new (window.AudioContext || window.webkitAudioContext)(); if(ac.state === 'suspended') ac.resume(); } catch(e){} return ac; };
  function tone(freqs, dur, type, gain){
    if(!M.sound || M._quiet) return; const a = actx(); if(!a) return; const t0 = a.currentTime, g = a.createGain(); g.connect(a.destination);
    g.gain.setValueAtTime(0, t0); g.gain.linearRampToValueAtTime(gain || .2, t0 + .005); g.gain.exponentialRampToValueAtTime(.0008, t0 + dur);
    freqs.forEach(([f, amp]) => { const o = a.createOscillator(), og = a.createGain(); o.type = type || 'sine'; o.frequency.value = f; og.gain.value = amp; o.connect(og); og.connect(g); o.start(t0); o.stop(t0 + dur); });
  }
  M.bell = (n) => { for(let i = 0; i < (n || 1); i++) setTimeout(() => tone([[820, 1], [1320, .5], [2190, .28], [3050, .12]], 1.6, 'sine', .22), i * 300); };
  M.clack = () => { tone([[1900, 1], [2900, .5]], .09, 'square', .08); setTimeout(() => tone([[1900, 1], [2900, .5]], .09, 'square', .08), 140); };
  M.tick = () => tone([[1100, 1]], .06, 'sine', .07);
  // Call synchronously inside a tap: Safari keeps an AudioContext created outside a gesture suspended (B87).
  M.unlock = () => {
    try { if(navigator.audioSession) navigator.audioSession.type = 'playback'; } catch(e){}
    const a = actx(); if(!a) return false;
    try { const buf = a.createBuffer(1, 1, 22050), src = a.createBufferSource(); src.buffer = buf; src.connect(a.destination); src.start(0); } catch(e){}
    try { if(window.speechSynthesis){ const u = new SpeechSynthesisUtterance(' '); u.volume = 0; speechSynthesis.speak(u); } } catch(e){}
    M.audioUnlocked = true; return true;
  };
  M.say = (text, o) => {
    if(!M.voice || M._quiet || !window.speechSynthesis) return; o = o || {};
    try { speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(text); u.rate = o.rate || 1.12; u.pitch = o.pitch || .95; u.volume = 1; speechSynthesis.speak(u); } catch(e){}
  };

  // ── the live session clock ───────────────────────────────────────────────
  class Session {
    constructor(plan, o){ this.p = plan; this.o = Object.assign({readyS: 10}, o); this.h = {}; this.phase = 'idle'; this.ri = 0; this.t = 0; this.paused = false; this.ci = 0; this.call = null; this.worked = 0; }
    on(ev, fn){ (this.h[ev] = this.h[ev] || []).push(fn); return this; }
    // each handler is isolated: one that throws can't abort a phase change mid catch-up (B93)
    emit(ev, ...a){ (this.h[ev] || []).forEach(f => { try { f(...a); } catch(e){ console.error('[mt] ' + ev + ' handler', e); } }); }
    get round(){ return this.p.rounds[this.ri]; }
    get next(){ return this.p.rounds[this.ri + 1]; }
    get len(){ return this.phase === 'ready' ? this.o.readyS : this.phase === 'round' ? this.p.roundS : this.phase === 'rest' ? this.p.restS : 0; }
    get left(){ return Math.max(0, this.len - this.t); }
    start(){ this.go('ready', 0); this.loop(); return this; }
    go(phase, ri){
      this.phase = phase; this.ri = ri; this.t = 0; this.ci = 0; this.warned = false; this.lastSec = null;
      if(phase === 'round'){ this.call = null; M.bell(1); }
      if(phase === 'rest'){ M.bell(3); this.call = null; }
      if(phase === 'ready'){ const r = this.round; M.say('Round ' + (ri + 1) + '. ' + (r.mode === 'freeflow' ? 'Freeflow.' : r.mode === 'callout' ? 'Listen for the calls.' : r.combo.name.replace(/·/g, ',') + '.')); }
      this.emit('phase', phase, this.round, this);
    }
    // Wall-clock timing: the round time comes from real elapsed time, so a sleeping screen or a
    // throttled tab can never stretch a round. On wake the clock catches up through any phase
    // changes silently (logging each round as it ends), then resumes speaking from where it is.
    loop(){
      cancelAnimationFrame(this.raf); clearInterval(this.iv); this.last = Date.now();
      const step = () => { const now = Date.now(), dt = Math.max(0, (now - this.last) / 1000); this.last = now;
        if(this.paused || this.phase === 'done' || this.phase === 'idle') return;
        try { this.advance(dt * M.speed); } catch(e){ console.error('[mt] session step', e); } };
      const raf = () => { step(); this.raf = requestAnimationFrame(raf); };
      this.raf = requestAnimationFrame(raf);
      this.iv = setInterval(step, 250);   // keeps time moving when rAF is throttled
      this._vis = () => { if(document.visibilityState === 'visible') step(); };
      document.addEventListener('visibilitychange', this._vis);
    }
    advance(dt){
      const catchUp = dt > 2.5; if(catchUp){ M._quiet = true; this.emit('catchup', dt, this); }
      try { this._advance(dt, catchUp); } finally { if(catchUp) M._quiet = false; }
      if(catchUp && this.phase === 'round' && this.call) this.fire(this.call, true);
      this.emit('tick', this);
    }
    _advance(dt, catchUp){
      let guard = 0;
      while(dt > 0 && this.phase !== 'done' && this.phase !== 'idle' && guard++ < 200){
        const take = Math.min(dt, Math.max(0, this.len - this.t)); dt -= take;
        this.t += take; if(this.phase === 'round') this.worked += take;
        if(this.phase === 'round'){
          const calls = this.round.calls;
          while(this.ci < calls.length && calls[this.ci].t <= this.t){ this.call = calls[this.ci]; this.ci++; this.fire(this.call); }
        }
        if(!catchUp){
          const sec = Math.ceil(this.left);
          if(this.phase !== 'round' && sec <= 3 && sec >= 1 && sec !== this.lastSec){ this.lastSec = sec; M.tick(); }
        }
        if(this.phase === 'round' && !this.warned && this.left <= 10){ this.warned = true; if(!catchUp) M.clack(); this.emit('warn', this); }
        if(this.t >= this.len - 1e-6) this.end(); else break;
      }
    }
    fire(call, again){
      const n = call.combo.codes.length; if(again){ M.say(M.callOf(call.combo.codes, call.prefix)); return this.emit('call', call, this); }
      if(call.build) M.say((call.fresh && call.block ? 'Switch! ' : '') + (call.prefix === 1 ? 'New one. ' : '') + (call.prefix === 1 ? M.STRIKES[call.combo.codes[0]].call : 'add ' + M.STRIKES[call.combo.codes[call.prefix - 1]].call + '. ' + M.callOf(call.combo.codes, call.prefix)));
      else M.say((call.surprise ? 'Now! ' : call.fresh && call.block ? 'Switch! ' : '') + M.callOf(call.combo.codes, n));
      this.emit('call', call, this);
    }
    end(){
      if(this.phase === 'ready') return this.go('round', this.ri);
      if(this.phase === 'round'){ this.emit('roundEnd', this.round, this.t, this); if(this.next) return this.go('rest', this.ri); this.phase = 'done'; M.bell(3); M.say('Time. Good work.'); return this.emit('phase', 'done', null, this); }
      if(this.phase === 'rest') return this.go('round', this.ri + 1);
    }
    skip(){ this.end(); }
    // In a blocks round, jump to the start of the next half (same round). False when in the last half.
    skipBlock(){
      if(this.phase !== 'round' || this.round.mode !== 'blocks') return false;
      const h = M.halfAt(this.round, this.len, this.t); if(h.j >= h.k - 1) return false;
      this.emit('halfSkip', h, this.t, this);
      this.t = h.end - 1e-6; this._advance(1e-6, false); this.emit('tick', this); return true;
    }   // roundEnd reports the seconds actually worked, not the full round
    pause(){ this.paused = !this.paused; this.emit('pause', this.paused, this); }
    stop(){ cancelAnimationFrame(this.raf); clearInterval(this.iv); if(this._vis) document.removeEventListener('visibilitychange', this._vis); this.phase = 'idle'; try { speechSynthesis.cancel(); } catch(e){} }
    jump(phase, ri){ this.go(phase, ri == null ? this.ri : ri); if(phase === 'round' && this.round.calls[0]){ this.call = this.round.calls[0]; this.ci = 1; this.emit('call', this.call, this); } }
  }
  M.Session = Session;
})();
