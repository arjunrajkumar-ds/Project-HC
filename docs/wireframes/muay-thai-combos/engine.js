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
    focus:    {k: 'focus',    label: 'Focus',    short: 'FOC', blurb: 'One combo, the whole round'},
    callout:  {k: 'callout',  label: 'Callout',  short: 'CALL', blurb: 'A new combo every 20 s'},
    ladder:   {k: 'ladder',   label: 'Ladder',   short: 'LAD', blurb: 'Built up strike by strike'},
    freeflow: {k: 'freeflow', label: 'Freeflow + calls', short: 'FREE', blurb: 'Your work, surprise calls'}
  };
  M.MODE_KEYS = ['focus', 'callout', 'ladder', 'freeflow'];
  M.byId = id => M.COMBOS.find(c => c.id === +id);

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
    if(r.mode === 'focus'){ for(let t = 0; t < roundS - 8; t += 30) calls.push({t, combo: c, prefix: c.codes.length}); }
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
    const n = roundCount(o.minutes, o.roundS, o.restS);
    const lineup = o.lineup || M.suggest({theme: o.theme, n: o.mode === 'callout' || o.mode === 'freeflow' ? Math.min(6, Math.max(3, n + 1)) : n}).map(s => s.combo);
    const rounds = [];
    for(let i = 0; i < n; i++){
      let mode = o.mode;
      if(o.mode === 'mixed') mode = i === 0 ? 'freeflow' : i === n - 1 && n > 2 ? 'callout' : (lineup[(i - 1) % lineup.length].level <= 1 ? 'ladder' : 'focus');
      if(o.mode === 'auto') mode = lineup[i % lineup.length].level <= 0 ? 'ladder' : lineup[i % lineup.length].level <= 2 ? 'focus' : 'callout';
      const combo = lineup[(o.mode === 'mixed' ? Math.max(0, i - 1) : i) % lineup.length];
      rounds.push({i, mode, combo});
    }
    const p = {minutes: o.minutes, mode: o.mode, theme: o.theme, roundS: o.roundS, restS: o.restS, rounds, lineup};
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
    if(!M.sound) return; const a = actx(); if(!a) return; const t0 = a.currentTime, g = a.createGain(); g.connect(a.destination);
    g.gain.setValueAtTime(0, t0); g.gain.linearRampToValueAtTime(gain || .2, t0 + .005); g.gain.exponentialRampToValueAtTime(.0008, t0 + dur);
    freqs.forEach(([f, amp]) => { const o = a.createOscillator(), og = a.createGain(); o.type = type || 'sine'; o.frequency.value = f; og.gain.value = amp; o.connect(og); og.connect(g); o.start(t0); o.stop(t0 + dur); });
  }
  M.bell = (n) => { for(let i = 0; i < (n || 1); i++) setTimeout(() => tone([[820, 1], [1320, .5], [2190, .28], [3050, .12]], 1.6, 'sine', .22), i * 300); };
  M.clack = () => { tone([[1900, 1], [2900, .5]], .09, 'square', .08); setTimeout(() => tone([[1900, 1], [2900, .5]], .09, 'square', .08), 140); };
  M.tick = () => tone([[1100, 1]], .06, 'sine', .07);
  M.say = (text, o) => {
    if(!M.voice || !window.speechSynthesis) return; o = o || {};
    try { speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(text); u.rate = o.rate || 1.12; u.pitch = o.pitch || .95; u.volume = 1; speechSynthesis.speak(u); } catch(e){}
  };

  // ── the live session clock ───────────────────────────────────────────────
  class Session {
    constructor(plan, o){ this.p = plan; this.o = Object.assign({readyS: 10}, o); this.h = {}; this.phase = 'idle'; this.ri = 0; this.t = 0; this.paused = false; this.ci = 0; this.call = null; this.worked = 0; }
    on(ev, fn){ (this.h[ev] = this.h[ev] || []).push(fn); return this; }
    emit(ev, ...a){ (this.h[ev] || []).forEach(f => f(...a)); }
    get round(){ return this.p.rounds[this.ri]; }
    get next(){ return this.p.rounds[this.ri + 1]; }
    get len(){ return this.phase === 'ready' ? this.o.readyS : this.phase === 'round' ? this.p.roundS : this.phase === 'rest' ? this.p.restS : 0; }
    get left(){ return Math.max(0, this.len - this.t); }
    start(){ this.go('ready', 0); this.loop(); return this; }
    go(phase, ri){
      this.phase = phase; this.ri = ri; this.t = 0; this.ci = 0; this.warned = false; this.lastSec = null;
      if(phase === 'round'){ this.call = null; M.bell(1); }
      if(phase === 'rest'){ M.bell(3); this.call = null; }
      if(phase === 'ready'){ const r = this.round; M.say('Round ' + (ri + 1) + '. ' + M.MODES[r.mode].label + '. ' + (r.mode === 'freeflow' ? 'Freeflow.' : r.mode === 'callout' ? 'Listen for the calls.' : r.combo.name.replace(/·/g, ',') + '.')); }
      this.emit('phase', phase, this.round, this);
    }
    loop(){
      cancelAnimationFrame(this.raf); let last = performance.now();
      const step = now => { const dt = Math.min(.25, (now - last) / 1000); last = now;
        if(!this.paused && this.phase !== 'done' && this.phase !== 'idle') this.advance(dt * M.speed);
        this.raf = requestAnimationFrame(step); };
      this.raf = requestAnimationFrame(step);
    }
    advance(dt){
      this.t += dt; if(this.phase === 'round') this.worked += dt;
      if(this.phase === 'round'){
        const calls = this.round.calls;
        while(this.ci < calls.length && calls[this.ci].t <= this.t){ this.call = calls[this.ci]; this.ci++; this.fire(this.call); }
      }
      const sec = Math.ceil(this.left);
      if(this.phase !== 'round' && sec <= 3 && sec >= 1 && sec !== this.lastSec){ this.lastSec = sec; M.tick(); }
      if(this.phase === 'round' && !this.warned && this.left <= 10){ this.warned = true; M.clack(); this.emit('warn', this); }
      this.emit('tick', this);
      if(this.t >= this.len) this.end();
    }
    fire(call){
      const n = call.combo.codes.length;
      if(call.build) M.say(call.prefix === 1 ? M.STRIKES[call.combo.codes[0]].call : 'add ' + M.STRIKES[call.combo.codes[call.prefix - 1]].call + '. ' + M.callOf(call.combo.codes, call.prefix));
      else M.say((call.surprise ? 'Now! ' : '') + M.callOf(call.combo.codes, n));
      this.emit('call', call, this);
    }
    end(){
      if(this.phase === 'ready') return this.go('round', this.ri);
      if(this.phase === 'round'){ if(this.next) return this.go('rest', this.ri); this.phase = 'done'; M.bell(3); M.say('Time. Good work.'); return this.emit('phase', 'done', null, this); }
      if(this.phase === 'rest') return this.go('round', this.ri + 1);
    }
    skip(){ this.t = this.len; this.end(); }
    pause(){ this.paused = !this.paused; this.emit('pause', this.paused, this); }
    stop(){ cancelAnimationFrame(this.raf); this.phase = 'idle'; try { speechSynthesis.cancel(); } catch(e){} }
    jump(phase, ri){ this.go(phase, ri == null ? this.ri : ri); if(phase === 'round' && this.round.calls[0]){ this.call = this.round.calls[0]; this.ci = 1; this.emit('call', this.call, this); } }
  }
  M.Session = Session;
})();
