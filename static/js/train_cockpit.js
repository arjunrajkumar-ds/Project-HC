/* train_cockpit.js — the Cockpit layer on /train (docs/PLAN-cockpit-train.md).
 *
 * Loaded last, after train.html's script and train_cycle.js. It never takes
 * over the logging path: the shared core (_train_core.html) and the classic
 * card do the work, and this file lays them out as an instrument panel:
 *   header · W-01 cycle clocks · W-02 skeleton hero (the real Twin Pillars)
 *   + Up next · the deck, a drawer that carries the card · the Summit
 *   staircase inside the deck (D67) · W-03..W-05 widgets · superset channels.
 * Gold means earned. Motion is transform/opacity only and respects reduced
 * motion. Renderers are wrapped (renderAll, cyCardTrack, cyUpdateClinch) the
 * same way train.html's selection flow wraps its own.
 */
(function(){
'use strict';

const $ = id => document.getElementById(id);
const RM = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const GOLD = '#e9b35f', GOLD_HI = '#ffe3a6';
const E = v => esc(v);
const P = () => (LIVE && LIVE.program) || null;
const col = g => MG_COLORS[g] || '#d4a574';
const LBL = {chest:'Chest', back:'Back', legs:'Legs', shoulders:'Shoulders', arms:'Arms', core:'Core', cardio:'Cardio', muay_thai:'Muay Thai', stability:'Stability'};
const lbl = g => LBL[g] || (g ? g.charAt(0).toUpperCase() + g.slice(1) : '');
const CK = { deckOpen: false, deckFor: null, y: null, raf: 0, stairPrev: {}, sig: {}, prevClocks: null };
window.CK = CK;

const ptA = (cx, cy, r, a) => [cx + Math.cos(a * Math.PI / 180) * r, cy + Math.sin(a * Math.PI / 180) * r];
function arcP(cx, cy, r, a0, a1){
  const [x0, y0] = ptA(cx, cy, r, a0), [x1, y1] = ptA(cx, cy, r, a1);
  return 'M' + x0.toFixed(2) + ' ' + y0.toFixed(2) + ' A' + r + ' ' + r + ' 0 ' + ((a1 - a0) > 180 ? 1 : 0) + ' 1 ' + x1.toFixed(2) + ' ' + y1.toFixed(2);
}
const DOW = ['SUN','MON','TUE','WED','THU','FRI','SAT'], MON = ['JAN','FEB','MAR','APR','MAY','JUN','JUL','AUG','SEP','OCT','NOV','DEC'];
function dayCaps(iso){ const [y, m, d] = iso.split('-').map(Number), dt = new Date(Date.UTC(y, m - 1, d)); return DOW[dt.getUTCDay()] + ' ' + d + ' ' + MON[m - 1]; }

// ── Header ──────────────────────────────────────────────────────────────────
function renderHeader(){
  const p = P(), n = (LIVE.sets || []).length;
  const groups = p && p.groups && p.groups.length ? p.groups
    : [...new Set((LIVE.sets || []).map(s => s.muscle_group).filter(g => g && g !== 'cardio'))].slice(0, 3);
  $('ck-hd-k').textContent = dayCaps(curDayIso()) + (isBackdated() ? ' · PAST DAY' : (p ? ' · CYCLE ' + ((p.clock && p.clock.threshold_h) || 48) + ' H' : ''));
  $('ck-hd-h').innerHTML = groups.length ? groups.map(g => E(lbl(g))).join('<i>×</i>') : 'Train';
  const st = $('summary-cta'), t = $('ck-hd-stt');
  const fin = !!LIVE.finished, live = n > 0 && !fin;
  st.classList.toggle('fin', fin); st.classList.toggle('idle', !fin && !live);
  t.textContent = fin ? 'DONE' : live ? 'LIVE · ' + n : (p && p.has_plan ? 'READY' : 'PLAN');
}

// ── W-01 · load radar (D69): load per group as wedges, each group's 48 h
//    clock on the bezel, the whole-body load in the hub, and a look-ahead knob
//    that drains it all forward "if you rest". Tap anywhere else for the load
//    sheet. Load is one cyan ramp (dark → ice); groups are always named.
const RD_G = ['chest', 'back', 'legs', 'shoulders', 'arms', 'core'];
const RD_STOPS = [[0, [29, 52, 66]], [50, [79, 143, 179]], [80, [143, 208, 255]], [100, [214, 240, 255]]];
function rdRamp(l){ l = Math.max(0, Math.min(100, l));
  for(let i = 1; i < RD_STOPS.length; i++){ const [a, ca] = RD_STOPS[i - 1], [b, cb] = RD_STOPS[i];
    if(l <= b){ const t = (l - a) / (b - a); return 'rgb(' + ca.map((v, k) => Math.round(v + (cb[k] - v) * t)).join(',') + ')'; } }
  return 'rgb(214,240,255)'; }
// Load h hours from now if nothing more is done: linear drain, slower or faster
// inside a check-in's window (fatigue.Model, D69).
function rdLoad(f, h){ if(!f) return 0; if(!h) return f.load;
  const rec = f.recovery_h || 48, k = f.checkin_k || 1, left = f.checkin_left_h || 0;
  return Math.max(0, f.load - 100 / rec * (Math.min(h, left) / k + Math.max(0, h - left))); }
function rdSys(F, h){ return Math.max(0, (F.systemic || 0) - h / (F.sys_rec_h || 48) * 100); }
const RD = {cx: 170, cy: 170, R: 96, R0: 31};
const rdR = l => RD.R0 + (RD.R - RD.R0) * Math.max(0, Math.min(100, l)) / 100;
function rdWedge(r, a0, a1){ const [x0, y0] = ptA(RD.cx, RD.cy, r, a0), [x1, y1] = ptA(RD.cx, RD.cy, r, a1);
  return 'M' + RD.cx + ' ' + RD.cy + ' L' + x0.toFixed(1) + ' ' + y0.toFixed(1) + ' A' + r + ' ' + r + ' 0 0 1 ' + x1.toFixed(1) + ' ' + y1.toFixed(1) + ' Z'; }
function rdWhen(h){ const d = new Date(Date.now() + h * 36e5), t = d.toLocaleTimeString('en-AU', {hour: 'numeric', minute: '2-digit'}).replace(' ', '').toLowerCase();
  const days = Math.round((new Date(d.toDateString()) - new Date(new Date().toDateString())) / 864e5);
  return (days === 0 ? 'today' : days === 1 ? 'tmrw' : DOW[d.getDay()].charAt(0) + DOW[d.getDay()].slice(1).toLowerCase()) + ' ' + t; }
function rdSvg(p, h, prev){
  const F = p.fatigue, H = p.clock.threshold_h || 48, hrs = p.clock.hours || {}, cyc = p.clock.groups || ['chest', 'back', 'legs', 'shoulders'];
  const pair = p.groups || [], rec = p.has_plan ? [] : ((p.recommend && p.recommend.groups) || []), RL = F.ready_line || 35;
  const deg = i => -90 + i * 60, cx = RD.cx, cy = RD.cy, R = RD.R;
  let s = '';
  [25, 50, 75, 100].forEach(l => s += '<circle cx="' + cx + '" cy="' + cy + '" r="' + rdR(l) + '" fill="none" stroke="#14181d"/>');
  RD_G.forEach((g, i) => { const L = rdLoad(F.groups[g], h), a0 = deg(i) - 26, a1 = deg(i) + 26;
    s += '<path d="' + rdWedge(R, a0, a1) + '" fill="#0c0f13"/>';
    if(L > .5) s += '<path d="' + rdWedge(rdR(L), a0, a1) + '" fill="' + rdRamp(L) + '" fill-opacity=".85"/>'
      + '<path d="' + arcP(cx, cy, rdR(L), a0, a1) + '" stroke="' + rdRamp(Math.min(100, L + 20)) + '" stroke-width="2" fill="none"/>'; });
  s += '<circle cx="' + cx + '" cy="' + cy + '" r="' + rdR(RL) + '" fill="none" stroke="#48d17a" stroke-opacity=".7" stroke-dasharray="3 4"/>';
  // The look-ahead track goes under the labels (it passes close to the side ones); the knob goes on top.
  const kr = R + 31, ka = -90 + h / 48 * 360, [kx, ky] = ptA(cx, cy, kr, ka);
  s += '<circle cx="' + cx + '" cy="' + cy + '" r="' + kr + '" fill="none" stroke="#12151a" stroke-width="2"/>'
    + (h ? '<path d="' + arcP(cx, cy, kr, -90, Math.max(-89, ka)) + '" stroke="#e9edf2" stroke-opacity=".5" stroke-width="2" fill="none"/>' : '');
  RD_G.forEach((g, i) => { const a0 = deg(i) - 24, a1 = deg(i) + 24, rb = R + 16, c = col(g), clock = cyc.includes(g);
    s += '<path d="' + arcP(cx, cy, rb, a0, a1) + '" stroke="#15181d" stroke-width="6" fill="none" stroke-linecap="round"/>';
    if(clock){ const hv = hrs[g] == null ? 999 : hrs[g] + h, k = Math.min(1, hv / H), due = hv >= H;
      const reset = !h && !RM() && prev && prev[g] != null && prev[g] >= H && hv < H;
      if(reset) s += '<path pathLength="1" d="' + arcP(cx, cy, rb, a0, a1) + '" stroke="' + c + '" stroke-width="6" fill="none" stroke-linecap="round" class="ck-ud"/>';
      s += '<path pathLength="1" d="' + arcP(cx, cy, rb, a0, a0 + (a1 - a0) * Math.max(k, .02)) + '" stroke="' + c + '" stroke-opacity="' + (due ? 1 : .45) + '" stroke-width="6" fill="none" stroke-linecap="round"'
        + (due ? ' style="filter:drop-shadow(0 0 3px ' + c + ')"' : '') + (reset ? ' class="ck-dr" style="--dur:.4s;--dl:.45s"' : '') + '/>'; }
    const [lx, ly] = ptA(cx, cy, R + 54, deg(i)), L = rdLoad(F.groups[g], h), hv = hrs[g] == null ? 999 : hrs[g] + h;
    const due = clock && hv >= H, pi = pair.indexOf(g), ri = rec.indexOf(g);
    const nm = g === 'shoulders' ? 'SHLDR' : lbl(g).toUpperCase();
    // Side labels hang outward from just past the bezel, so a long status
    // ("ready · due") never runs back onto a group's arc; top and bottom centre.
    const side = i % 3 !== 0, right = i < 3, tx = side ? cx + (right ? 106 : -106) : lx, ta = side ? (right ? 'start' : 'end') : 'middle';
    s += '<text x="' + tx.toFixed(1) + '" y="' + (ly - 2).toFixed(1) + '" text-anchor="' + ta + '" class="ck-rd-nm" fill="' + c + '">' + nm + '</text>'
      + '<text x="' + tx.toFixed(1) + '" y="' + (ly + 10).toFixed(1) + '" text-anchor="' + ta + '" class="ck-rd-st" fill="' + (L <= RL ? '#48d17a' : '#8fd0ff') + '">'
      + (L <= RL ? 'ready' : 'load ' + Math.round(L)) + (due ? ' · due' : '') + '</text>';
    if(pi >= 0 || ri >= 0){ const t = pi >= 0 ? '#' + (pi + 1) : 'REC', w = t.length * 5.4 + 7, by = ly - 24;
      const bx = side ? (right ? tx : tx - w) : lx - w / 2, bm = bx + w / 2;
      s += pi >= 0 ? '<rect x="' + bx.toFixed(1) + '" y="' + by.toFixed(1) + '" width="' + w.toFixed(1) + '" height="11" rx="3" fill="' + c + '"/><text x="' + bm.toFixed(1) + '" y="' + (by + 8.2).toFixed(1) + '" text-anchor="middle" class="ck-rd-b" fill="#0a0b0d">' + t + '</text>'
        : '<rect x="' + bx.toFixed(1) + '" y="' + by.toFixed(1) + '" width="' + w.toFixed(1) + '" height="11" rx="3" fill="none" stroke="' + c + '"/><text x="' + bm.toFixed(1) + '" y="' + (by + 8.2).toFixed(1) + '" text-anchor="middle" class="ck-rd-b" fill="' + c + '">' + t + '</text>'; } });
  s += '<circle cx="' + cx + '" cy="' + cy + '" r="27" fill="#0a0c0f" stroke="#1f242b"/>'
    + '<text x="' + cx + '" y="' + (cy - 1) + '" text-anchor="middle" class="ck-rd-hub">' + Math.round(rdSys(F, h)) + '</text>'
    + '<text x="' + cx + '" y="' + (cy + 11) + '" text-anchor="middle" class="ck-rd-hk">BODY</text>';
  s += '<g class="ck-rd-knob" tabindex="0" role="slider" aria-label="Look ahead, hours if you rest" aria-valuemin="0" aria-valuemax="48" aria-valuenow="' + h + '" aria-valuetext="' + (h ? '+' + h + ' hours' : 'now') + '">'
    + '<circle cx="' + kx.toFixed(1) + '" cy="' + ky.toFixed(1) + '" r="22" fill="transparent"/>'
    + '<circle cx="' + kx.toFixed(1) + '" cy="' + ky.toFixed(1) + '" r="11" fill="#e9edf2" stroke="#050608" stroke-width="3"/>'
    + '<text x="' + kx.toFixed(1) + '" y="' + (ky + 2.6).toFixed(1) + '" text-anchor="middle" class="ck-rd-kt">' + (h ? '+' + h : 'NOW') + '</text></g>';
  return s;
}
function rdFoot(p, h){
  const F = p.fatigue, H = p.clock.threshold_h || 48, hrs = p.clock.hours || {}, cyc = p.clock.groups || ['chest', 'back', 'legs', 'shoulders'], RL = F.ready_line || 35;
  const go = cyc.filter(g => (hrs[g] == null || hrs[g] + h >= H) && rdLoad(F.groups[g], h) <= RL);
  return '<span>due + ready <b>' + (go.length ? go.map(g => E(lbl(g))).join(' · ') : 'none') + '</b></span><span>' + (h ? 'if you rest · ' + E(rdWhen(h)) : 'live') + '</span>';
}
function renderClocks(){
  const p = P(), host = $('ck-clocks');
  if(!p || !p.clock || !p.clock.hours || !p.fatigue || isBackdated()){ host.hidden = true; CK.sig.clocks = null; return; }
  host.hidden = false;
  const G = p.clock.groups || ['chest', 'back', 'legs', 'shoulders'], F = p.fatigue;
  const sig = JSON.stringify([G.map(g => p.clock.hours[g] == null ? null : Math.round(p.clock.hours[g] * 10)),
    RD_G.map(g => F.groups[g] ? [Math.round(F.groups[g].load), F.groups[g].checkin_k] : null), Math.round(F.systemic || 0),
    p.groups, (p.recommend && p.recommend.groups) || [], p.has_plan]);
  if(sig === CK.sig.clocks && host.firstChild) return;
  const prev = CK.prevClocks; CK.sig.clocks = sig; CK.prevClocks = Object.assign({}, p.clock.hours);
  CK.ahead = CK.ahead || 0;
  if(!host.querySelector('svg')){
    host.innerHTML = '<div class="ck-w-h"><span class="dot"></span>Load radar<span class="id">W-01</span><span class="sp"></span><span id="ck-rd-when">NOW</span></div>'
      + '<svg viewBox="0 0 340 340" class="ck-rd" id="ck-rd" role="img"></svg>'
      + '<div class="ck-rd-ro" id="ck-rd-ro"></div>'
      + '<div class="ck-rd-leg"><span><i style="background:' + rdRamp(70) + '"></i>load</span><span><i class="r"></i>ready ≤ ' + (F.ready_line || 35) + '</span>'
      + '<span><i class="b"></i>' + (p.clock.threshold_h || 48) + ' h clock</span><span><i class="k"></i>drag to look ahead</span></div><i class="ck-screw a"></i>';
    rdBind(host.querySelector('svg'));
  }
  rdPaint(prev);
}
function rdPaint(prev){
  const p = P(), svg = $('ck-rd'); if(!p || !svg) return;
  const h = CK.ahead || 0;
  svg.innerHTML = rdSvg(p, h, prev);
  svg.setAttribute('aria-label', 'Load per muscle group' + (h ? ', ' + h + ' hours ahead if you rest' : '') + ': '
    + RD_G.map(g => lbl(g) + ' ' + Math.round(rdLoad(p.fatigue.groups[g], h))).join(', ') + '. Tap for the load sheet.');
  $('ck-rd-ro').innerHTML = rdFoot(p, h);
  $('ck-rd-when').textContent = h ? '+' + h + ' H' : 'NOW';
}
// The knob tracks the finger 1:1 around the ring (pointer capture, so it keeps
// tracking off the svg). A tap that is not on the knob opens the load sheet.
function rdBind(svg){
  let drag = null;
  const hoursAt = e => { const r = svg.getBoundingClientRect(), sc = 340 / r.width;
    const x = (e.clientX - r.left) * sc - RD.cx, y = (e.clientY - r.top) * sc - RD.cy;
    let a = Math.atan2(y, x) * 180 / Math.PI + 90; if(a < 0) a += 360; return Math.round(a / 360 * 48) % 48; };
  const set = h => { h = Math.max(0, Math.min(48, h)); if(h === CK.ahead) return; CK.ahead = h; rdPaint(null); if(h % 6 === 0 && window.buzz) buzz(4); };
  svg.addEventListener('pointerdown', e => {
    if(!e.target.closest('.ck-rd-knob')){ drag = {tap: true, x: e.clientX, y: e.clientY}; return; }
    e.preventDefault(); drag = {id: e.pointerId, last: CK.ahead || 0}; svg.setPointerCapture(e.pointerId); svg.classList.add('drag');
    const k = e.target.closest('.ck-rd-knob'); if(k) k.focus({preventScroll: true});    // preventDefault skips the press's own focus
  });
  svg.addEventListener('pointermove', e => {
    if(!drag || drag.tap || e.pointerId !== drag.id) return;
    let h = hoursAt(e);
    // No wrap past the top: dragging through 12 o'clock pins to the end it came from.
    if(drag.last >= 36 && h <= 12) h = 48; else if(drag.last <= 12 && h >= 36 && drag.last !== 48) h = 0;
    drag.last = h; set(h);
  });
  const end = e => { if(!drag) return;
    if(drag.tap){ if(Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 10 && window.cyOpenLoad) cyOpenLoad(); }
    else { svg.classList.remove('drag'); try { svg.releasePointerCapture(drag.id); } catch(_){}
      const k = svg.querySelector('.ck-rd-knob'); if(k) k.focus({preventScroll: true}); }   // each paint rebuilds the knob
    drag = null; };
  svg.addEventListener('pointerup', end); svg.addEventListener('pointercancel', () => { if(drag && !drag.tap) svg.classList.remove('drag'); drag = null; });
  // iOS: keep the page from scrolling under a knob drag (touch-action alone is not enough on svg).
  svg.addEventListener('touchstart', e => { if(e.target.closest('.ck-rd-knob')) e.preventDefault(); }, {passive: false});
  svg.addEventListener('keydown', e => { if(!e.target.closest('.ck-rd-knob')) return;
    const step = {ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 6, PageDown: -6}[e.key];
    if(e.key === 'Home' || e.key === 'End'){ e.preventDefault(); set(e.key === 'Home' ? 0 : 48); }
    else if(step){ e.preventDefault(); set((CK.ahead || 0) + step); }
    const k = svg.querySelector('.ck-rd-knob'); if(k) k.focus({preventScroll: true}); });
}

// ── W-02 · the skeleton hero (pillars come from train_cycle.js) + Up next ───
function upNextHTML(){
  const p = P(); if(!p || VIEW !== 'card' || isBackdated()) return '';
  const n = (LIVE.sets || []).length;
  if(LIVE.finished){ const v = volume();
    return '<button type="button" class="ck-upn gold" onclick="openSummary()"><span class="k">LOGGED</span><span class="v">' + n + ' sets · '
      + (v >= 1000 ? (v / 1000).toFixed(1) + 'k' : Math.round(v)) + ' kg<small>SESSION CLOSED · TAP FOR THE RECEIPT</small></span><span class="go">↗</span></button>'; }
  const offer = window.ckSupersetOffer ? ckSupersetOffer() : '';
  if(offer) return offer;
  const from = CURRENT && window.cyStepFor ? cyStepFor(CURRENT) : null;
  const nx = window.cyNextStep ? cyNextStep(from) : null;
  const e = nx && EX_BY_ID[nx.id];
  if(e && nx.id !== CURRENT)
    return '<button type="button" class="ck-upn" onclick="ckGo(' + nx.id + ')"><span class="k">UP NEXT ▸</span><span class="v">' + E(e.name)
      + '<small>' + E(String(nx.label).toUpperCase()) + (e.function_label ? ' · ' + E(String(e.function_label).toUpperCase()) : '') + '</small></span><span class="go">→</span></button>';
  if(p.gate && p.gate.ready)
    return '<button type="button" class="ck-upn gold" onclick="openSummary()"><span class="k">FINISH ▸</span><span class="v">Day goal met<small>T1 · T1 · T2 ✓ · TAP TO CLOSE THE SESSION</small></span><span class="go">✓</span></button>';
  if(window.cyPhase2Open && cyPhase2Open() && !e)
    return '<button type="button" class="ck-upn" onclick="ckHub()"><span class="k">PHASE 2 ▸</span><span class="v">Plan the support<small>PICK THE SUPPORTING T2 + STANDING GOALS</small></span><span class="go">→</span></button>';
  if(n) return '<button type="button" class="ck-upn" onclick="openSummary()"><span class="k">FINISH ▸</span><span class="v">Finish early<small>MISSING '
    + E(((p.gate && p.gate.missing) || []).join(' + ').toUpperCase()) + '</small></span><span class="go">→</span></button>';
  return '';
}
function renderHero(){
  const p = P(), pr = $('pillars-root'), hero = $('ck-hero');
  const up = upNextHTML(), show = !pr.classList.contains('hidden') || !!up;
  hero.hidden = !show; if(!show) return;
  const ready = !!(p && p.gate && p.gate.ready), dot = $('ck-hero-dot');
  dot.style.background = ready ? GOLD : '#48d17a'; dot.style.boxShadow = '0 0 6px ' + (ready ? GOLD : '#48d17a');
  $('ck-hero-ph').textContent = LIVE.finished ? 'SESSION CLOSED' : (window.cyPhase2Open && cyPhase2Open() ? 'PHASE 2 · SUPPORT' : 'PHASE 1 · T1s');
  const rp = $('ck-replan');
  if(rp) rp.hidden = !(p && VIEW === 'card' && !LIVE.finished && !isBackdated()
    && ((window.cyCanReplan && cyCanReplan()) || (window.cyPhase2Open && cyPhase2Open())));
  const u = $('ck-upnext'); if(u.innerHTML !== up) u.innerHTML = up;
}
// Opening another exercise resets the stopwatch (durReset) and forgets the
// saved one (R2), so every cockpit path that would leave a running timer asks
// first. Classic's own picker keeps its behaviour.
window.ckTimerBusy = () => { if(!durT0) return false; toast('Stop the timer first, or it is lost'); deckSet(true); return true; };
window.ckGo = id => { if(!EX_BY_ID[id] || (id !== CURRENT && ckTimerBusy())) return; openExercise(id); };
window.ckHub = () => {
  if(ckTimerBusy()) return;
  CURRENT = null; PREFILL = null; VIEW = 'card'; renderAll();
  const h = $('ck-hub-slot'); if(h && h.scrollIntoView) h.scrollIntoView({behavior: RM() ? 'auto' : 'smooth', block: 'start'});
};
// ↺ Plan: phase 1 goes back to the plan screen (a logged T1 is kept);
// in phase 2 it opens that phase's own planner on the hub.
window.ckReplan = () => {
  if(ckTimerBusy()) return;
  if(window.cyPhase2Open && cyPhase2Open()){ if(window.cyEditP2) cyEditP2(); ckHub(); return; }
  if(window.cyReplan) cyReplan();
};

// ── The deck: a drawer that carries #card-root (apple-design §3–6) ──────────
// Springs start from the live position, take the finger's velocity at
// release, and project momentum to choose open or tucked away.
const project = v => (v / 1000) * .998 / (1 - .998);
const rubber = (o, dim) => (o * dim * .55) / (dim + .55 * o);
function spring(from, to, v0, o, frame, done){
  const k = Math.pow(2 * Math.PI / o.response, 2), c = 4 * Math.PI * o.damping / o.response;
  let x = from - to, v = v0 || 0, last = performance.now();
  cancelAnimationFrame(CK.raf);
  const step = now => {
    const dt = Math.min(.034, (now - last) / 1000); last = now;
    for(let i = 0; i < 4; i++){ const h = dt / 4; v += (-k * x - c * v) * h; x += v * h; }
    if(Math.abs(x) < .4 && Math.abs(v) < 8){ CK.raf = 0; frame(to); if(done) done(); return; }
    frame(to + x); CK.raf = requestAnimationFrame(step);
  };
  CK.raf = requestAnimationFrame(step);
}
const deckH = () => $('ck-deck').getBoundingClientRect().height || 480;
function applyY(y){
  CK.y = y; const H = deckH();
  $('ck-deck').style.transform = 'translate3d(0,' + y.toFixed(1) + 'px,0)';
  const k = Math.max(0, Math.min(1, 1 - y / H)), sc = $('ck-scrim');
  sc.style.opacity = (k * .55).toFixed(3); sc.style.pointerEvents = k > .05 ? 'auto' : 'none';
}
function deckSet(open, v0, instant){
  const d = $('ck-deck'); CK.deckOpen = open;
  document.body.classList.toggle('ck-deck-on', open);
  if(open) d.hidden = false;
  const H = deckH() + 32, to = open ? 0 : H;
  if(CK.y == null) CK.y = H;
  if(instant || RM()){ cancelAnimationFrame(CK.raf); applyY(to); if(!open) d.hidden = true; pill(); return; }
  spring(CK.y, to, v0, open ? {response: .4, damping: v0 ? .86 : 1} : {response: .3, damping: 1}, applyY,
    () => { if(!CK.deckOpen) d.hidden = true; });
  pill();
}
window.ckDeck = open => { if(CURRENT) deckSet(open !== false); };
function initDeckGesture(){
  const d = $('ck-deck'); let drag = null;
  d.addEventListener('pointerdown', ev => {
    if(!CK.deckOpen || drag) return;                       // one finger at a time
    const t = ev.target, grab = t.closest('.ck-grab');
    if(!grab && (!t.closest('.ck-chs, .xb, .xname, .xmeta, .cy-rt-h') || t.closest('button, input, a, select, textarea'))) return;
    cancelAnimationFrame(CK.raf);
    drag = {id: ev.pointerId, y0: ev.clientY, base: CK.y || 0, hist: [[ev.clientY, performance.now()]], moved: false, grab: !!grab};
    try { d.setPointerCapture(ev.pointerId); } catch(_){}
  });
  d.addEventListener('pointermove', ev => {
    if(!drag || ev.pointerId !== drag.id) return;
    const dy = ev.clientY - drag.y0;
    if(!drag.moved && Math.abs(dy) < 8) return;            // hysteresis before committing to a drag
    drag.moved = true;
    let y = drag.base + dy; if(y < 0) y = -rubber(-y, deckH());
    applyY(y);
    drag.hist.push([ev.clientY, performance.now()]); if(drag.hist.length > 6) drag.hist.shift();
  });
  const end = ev => {
    if(!drag || ev.pointerId !== drag.id) return;
    const h = drag.hist, a = h[0], b = h[h.length - 1], dt = (b[1] - a[1]) / 1000, v = dt > 0 ? (b[0] - a[0]) / dt : 0;
    const was = drag; drag = null;
    if(!was.moved){ if(was.grab) deckSet(false); else if(CK.y) deckSet(true); return; }
    const proj = (CK.y || 0) + project(v);
    deckSet(!(proj > deckH() * .45 || v > 900), v);
  };
  d.addEventListener('pointerup', end); d.addEventListener('pointercancel', end);
  $('ck-scrim').addEventListener('click', () => deckSet(false));
}
function pill(){
  const el = $('ck-pill'), e = CURRENT && EX_BY_ID[CURRENT], show = !!e && !CK.deckOpen && VIEW === 'card';
  el.classList.toggle('on', show); document.body.classList.toggle('ck-pill-on', show); if(!show) return;
  const n = setsFor(e.id).length;
  $('ck-pill-go').innerHTML = '<span class="led" style="background:' + col(e.muscle_group) + ';box-shadow:0 0 6px ' + col(e.muscle_group) + '"></span><span class="v">' + E(e.name)
    + '<small>' + n + ' SET' + (n === 1 ? '' : 'S') + (durT0 ? ' · TIMER RUNNING' : ' · TAP TO LOG') + '</small></span><span class="up">▲</span>';
}
// #card-root lives in the deck while an exercise is open, and in the
// dashboard (the hub) otherwise. A newly opened exercise opens the deck.
function place(){
  const card = $('card-root'), body = $('ck-deck-body'), slot = $('ck-hub-slot');
  const inDeck = !!CURRENT && VIEW === 'card', want = inDeck ? body : slot;
  if(card.parentNode !== want) want.appendChild(card);
  if(inDeck && CK.deckFor !== CURRENT){ CK.deckFor = CURRENT; body.scrollTop = 0; deckSet(true); }
  else if(!inDeck && CK.deckFor !== null){ CK.deckFor = null; deckSet(false); }
  pill();
}

// ── The staircase in the deck (D67, from #5 Summit) ─────────────────────────
// The rungs as climbing steps. Banked strokes are ink, today's are gold, a
// mastered step floods gold; the flag marks the highest rung passed.
function stairHTML(e, d, clinch){
  const SW = 308, BASE = 80, n = d.rungs.length, stepW = SW / n, M = d.mastery || 5, gc = col(e.muscle_group);
  const key = e.id + '@' + d.weight, prev = CK.stairPrev[key], A = !!prev && !RM(), pa = prev ? prev.after : d.after;
  let hi = -1; d.after.forEach((v, i) => { if(v > 0) hi = i; });
  const top = i => BASE - 16 - (n > 1 ? i / (n - 1) : 0) * 46;
  let s = '<svg viewBox="0 0 ' + SW + ' 98" aria-hidden="true">', k = 0; const fresh = [], newM = [];
  for(let i = 0; i < n; i++){
    const x = i * stepW + 1.2, w = stepW - 2.4, y = top(i), h = BASE - y, cnt = d.after[i], bef = d.before[i] || 0, m = cnt >= M, wasM = pa[i] >= M;
    const dim = i > hi && !cnt, cx = x + w / 2;
    if(cnt > (pa[i] || 0)) fresh.push(i);
    s += '<rect data-step="' + i + '" x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + w.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="2.5" fill="' + (cnt && !m ? gc : '#0f1114') + '" fill-opacity="' + (cnt && !m ? .12 : 1)
      + '" stroke="' + (m ? GOLD : (cnt ? gc : (dim ? '#1a1e24' : '#2a3039'))) + '" stroke-opacity="' + (cnt && !m ? .5 : 1) + '" stroke-width="1"' + (!cnt && (i === d.suggested || i === d.stretch) ? ' stroke-dasharray="2 2"' : '') + '/>';
    if(m){ s += '<rect' + (A && !wasM ? ' class="ck-flood" style="--dl:' + (.3 + k * .12 + .25).toFixed(2) + 's"' : '') + ' x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + w.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="2.5" fill="url(#ck-gold)"/>';
      if(A && !wasM) newM.push(i); }
    const strokes = Math.min(cnt, M - 1), sp = Math.min(3.6, (w - 6) / Math.max(1, M - 1)), y1 = y + 4.5, y2 = y + 13.5;
    for(let j = 0; j < strokes; j++){ const sx = cx + (j - (strokes - 1) / 2) * sp, today = j >= bef, nw = A && j >= (pa[i] || 0);
      s += '<line' + (nw ? ' class="ck-drw" style="--dl:' + (.3 + (k++) * .12).toFixed(2) + 's"' : '') + ' pathLength="1" x1="' + sx.toFixed(1) + '" y1="' + y1.toFixed(1) + '" x2="' + sx.toFixed(1) + '" y2="' + y2.toFixed(1)
        + '" stroke="' + (m ? '#2a1c08' : (today ? GOLD : '#e9edf2')) + '" stroke-width="1.5" stroke-linecap="round"/>'; }
    if(m){ const nw = A && !wasM;
      s += '<line' + (nw ? ' class="ck-drw" style="--dl:' + (.3 + (k++) * .12).toFixed(2) + 's"' : '') + ' pathLength="1" x1="' + (cx - w / 2 + 3).toFixed(1) + '" y1="' + (y + 9).toFixed(1) + '" x2="' + (cx + w / 2 - 3).toFixed(1) + '" y2="' + (y + 9).toFixed(1) + '" stroke="#2a1c08" stroke-width="1.6" stroke-linecap="round"/>';
      if(cnt > M) s += '<text x="' + cx.toFixed(1) + '" y="' + (BASE - 3).toFixed(1) + '" text-anchor="middle" font-family="JetBrains Mono,ui-monospace,monospace" font-size="6" font-weight="700" fill="#2a1c08">' + cnt + '</text>'; }
    else if(cnt === M - 1) s += '<rect class="ck-oneaway" x="' + (x - 1.5).toFixed(1) + '" y="' + (y - 1.5).toFixed(1) + '" width="' + (w + 3).toFixed(1) + '" height="' + (h + 3).toFixed(1) + '" rx="3.5" fill="none" stroke="' + GOLD + '" stroke-opacity=".5" stroke-width="1"/>';
    s += '<rect class="ck-cl' + (clinch.includes(i) ? ' on' : '') + '" data-i="' + i + '" x="' + (x - 1.5).toFixed(1) + '" y="' + (y - 1.5).toFixed(1) + '" width="' + (w + 3).toFixed(1) + '" height="' + (h + 3).toFixed(1) + '" rx="3.5" fill="none" stroke="' + GOLD + '" stroke-width="1.6"/>';
    s += '<text x="' + cx.toFixed(1) + '" y="93" text-anchor="middle" font-family="JetBrains Mono,ui-monospace,monospace" font-size="' + (n > 10 ? 5.9 : 7) + '" font-weight="' + (i === hi ? 700 : 500) + '" fill="' + (i === hi ? '#e9edf2' : (i === d.suggested ? '#9aa3ae' : '#4a525d')) + '">' + E(d.rungs[i]) + '</text>';
    if(i === d.suggested || i === d.stretch)
      s += '<text x="' + cx.toFixed(1) + '" y="' + (y - (i === hi ? 16 : 4)).toFixed(1) + '" text-anchor="middle" font-family="JetBrains Mono,ui-monospace,monospace" font-size="5.4" font-weight="700" letter-spacing=".3" fill="' + (i === d.suggested ? '#c9d1da' : '#5d6672') + '">' + (i === d.suggested ? 'AIM' : 'STR') + '</text>';
  }
  if(hi >= 0){ const cx = hi * stepW + stepW / 2, y = top(hi);
    s += '<g' + (A && prev.hi !== hi ? ' class="ck-flag" style="animation-delay:' + (.3 + k * .12).toFixed(2) + 's"' : '') + '><line x1="' + (cx - 4).toFixed(1) + '" y1="' + (y - 1).toFixed(1) + '" x2="' + (cx - 4).toFixed(1) + '" y2="' + (y - 12).toFixed(1)
      + '" stroke="#e9edf2" stroke-width="1.2"/><path d="M' + (cx - 4).toFixed(1) + ' ' + (y - 12).toFixed(1) + ' l7 2.4 -7 2.4z" fill="#e9edf2"/></g>'; }
  s += '<defs><linearGradient id="ck-gold" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="' + GOLD_HI + '"/><stop offset=".55" stop-color="' + GOLD + '"/><stop offset="1" stop-color="#b88437"/></linearGradient></defs></svg>';
  CK.stairPrev[key] = {after: d.after.slice(), hi};
  if(A && fresh.length) setTimeout(() => {
    const root = $('ck-stair'), pts = document.querySelector('#cy-card-rt .cy-pts'); if(!root || !window.cyEmbers) return;
    fresh.forEach((i, j) => cyEmbers(root.querySelector('[data-step="' + i + '"]'), pts, 7, 300 + j * 60));
  }, 30);
  const band = newM.length ? '<div class="ck-mband" style="--dl:' + (.3 + k * .12 + .2).toFixed(2) + 's">MASTERED ' + newM.map(i => E(d.rungs[i])).join(' · ') + '</div>' : '';
  if(newM.length) setTimeout(() => { try { if(navigator.vibrate) navigator.vibrate([12, 40, 18]); } catch(_){} }, 900);
  return '<div class="ck-stair" id="ck-stair">' + s + band + '</div>';
}
const _cardTrack = window.cyCardTrack;
if(_cardTrack) window.cyCardTrack = function(e, tt){
  const html = _cardTrack(e, tt), d = window.cyTrackData ? cyTrackData(e) : null;
  if(!d || !d.rungs || !d.rungs.length) return html;
  const cl = window.cyClinchFor ? cyClinchFor(e, tt) : null, at = html.indexOf('<div class="cy-rt-row">');
  return at < 0 ? html : html.slice(0, at) + stairHTML(e, d, cl ? cl.idx : []) + html.slice(at);
};
const _updClinch = window.cyUpdateClinch;
if(_updClinch) window.cyUpdateClinch = function(){
  _updClinch();
  const e = curEx(); if(!e) return;
  const tt = (PREFILL && PREFILL.tracking_type) || e.tracking_type || 'weight_reps';
  const c = window.cyClinchFor ? cyClinchFor(e, tt) : null;
  document.querySelectorAll('#ck-stair .ck-cl').forEach(el => el.classList.toggle('on', !!c && c.idx.includes(+el.dataset.i)));
};

// ── Render ──────────────────────────────────────────────────────────────────
function ckRender(){
  renderHeader(); renderClocks(); renderHero(); place();
  if(window.ckWidgets) ckWidgets();
  if(window.ckChannels) ckChannels();
}
window.ckRender = ckRender;
const _renderAll = renderAll;
renderAll = function(){ _renderAll(); ckRender(); };
// The Log key turns gold the moment its numbers would bank a pass: classic only
// syncs that on typing, so sync it after every card render too.
const _renderCard = renderCard;
renderCard = function(){ _renderCard(); if(CURRENT && window.cyUpdateClinch) cyUpdateClinch(); };

// The fixed footer (rest bar + action bar) grows and shrinks; the deck and the
// pill sit on top of it.
const foot = document.querySelector('.tr-foot');
const setFoot = () => document.documentElement.style.setProperty('--ck-foot', Math.round(foot.getBoundingClientRect().height) + 'px');
if(foot){ setFoot(); if(window.ResizeObserver) new ResizeObserver(setFoot).observe(foot); }

initDeckGesture();
ckRender();
})();

/* ── Dashboard widgets: W-03 accumulation sequencer · W-04 recorder tape ·
 *    W-05 movement-pattern bus (docs/PLAN-cockpit-train.md §2, §6). ───────── */
(function(){
'use strict';
const $ = id => document.getElementById(id);
const RM = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const GOLD = '#e9b35f';
const E = v => esc(v);
const P = () => (LIVE && LIVE.program) || null;
const col = g => MG_COLORS[g] || '#d4a574';
const LBL = {chest:'Chest', back:'Back', legs:'Legs', shoulders:'Shoulders', arms:'Arms', core:'Core'};
const short = n => String(n || '').replace(/^Fa Jin : /, 'FJ · ').replace(' (wide-grip)', ' WG').replace(' (heavy)', '');
const W = { tracks: {}, pending: false, failed: false, accPrev: {}, sig: {}, tapeSel: null, tapeScrolled: false };

// ── tracks for the sequencer rows: one batch request, kept on the phone ─────
const TK_KEY = 'ck_tracks_v1';
function tkLoad(){ try { const v = JSON.parse(localStorage.getItem(TK_KEY) || 'null'); return v && v.day === curDayIso() ? v : {day: curDayIso(), t: {}}; } catch(e){ return {day: curDayIso(), t: {}}; } }
function tkSave(m){ try { localStorage.setItem(TK_KEY, JSON.stringify(m)); } catch(e){} }
function trackFor(id){
  if(id === CURRENT && PREFILL && PREFILL.track) return PREFILL.track;
  const k = tkLoad().t[id]; if(k) return k.track;
  const pf = window.pfGet && pfGet(id); if(pf && pf.data && pf.data.track) return pf.data.track;
  return (window.CY && CY.trackCache && CY.trackCache[id]) || null;
}
// A row's track is refetched when its set count changes (a new weight moves
// the track); the passes in between are counted on the phone.
function fetchTracks(ids){
  if(W.pending || isBackdated()) return;
  const m = tkLoad(), want = ids.filter(id => { const k = m.t[id]; return !k || k.n !== setsFor(id).length; });
  if(!want.length) return;
  W.pending = true;
  apiGet('/api/gym/tracks?ids=' + want.join(','), {timeout: 8000}).then(r => {
    W.pending = false;
    if(!(r.ok && r.data && r.data.ok)){ W.failed = true; return; }
    W.failed = false; const m2 = tkLoad();
    want.forEach(id => { const t = r.data.tracks[id]; if(t) m2.t[id] = {track: t, n: setsFor(id).length}; });
    tkSave(m2); W.sig.acc = null; renderAcc();
  });
}

// ── W-03 · accumulation sequencer ───────────────────────────────────────────
function accRows(){
  const p = P(), rows = [], seen = new Set();
  const add = (id, role) => { const e = EX_BY_ID[id]; if(!e || seen.has(id) || e.muscle_group === 'cardio') return; seen.add(id); rows.push({id, e, role}); };
  if(p && window.cyFlowSteps) cyFlowSteps().forEach(st => add(st.id, st.key.indexOf('pr') === 0 ? (st.key === 'pr1' ? 'P1' : 'P2') : ({t1a: 'T1 #1', t1b: 'T1 #2', t2: 'T2', sh: 'SH', ar: 'AR', co: 'CO'})[st.key] || ''));
  (LIVE.sets || []).forEach(s => add(s.exercise_id, s.tier === 4 ? 'FJ' : 'T' + (s.tier || '?')));
  return rows.slice(0, 9);
}
function tallyCell(i, t, prevAfter, A, cl){
  const M = t.mastery || 5, n = t.after[i], bef = t.before[i] || 0, pv = prevAfter ? prevAfter[i] : n, m = n >= M, newM = A && m && pv < M;
  let s = '<svg viewBox="0 0 20 22" preserveAspectRatio="none">', k = 0;
  const up = Math.min(n, M - 1), x0 = 10 - (Math.min(M - 1, 4) - 1) * 2;
  for(let j = 0; j < up; j++){ const nw = A && j >= pv, today = j >= bef;
    s += '<line pathLength="1"' + (nw ? ' class="ck-dr" style="--dur:.3s;--dl:' + (.15 + (k++) * .1).toFixed(2) + 's"' : '') + ' x1="' + (x0 + j * 4) + '" y1="5" x2="' + (x0 + j * 4) + '" y2="17" stroke="' + (m ? '#3a2810' : (today ? GOLD : '#c9d1da')) + '" stroke-width="1.6" stroke-linecap="round"/>'; }
  if(m) s += '<line pathLength="1"' + (newM ? ' class="ck-dr" style="--dur:.3s;--dl:' + (.15 + k * .1).toFixed(2) + 's"' : '') + ' x1="' + (x0 - 2.5) + '" y1="11" x2="' + (x0 + (M - 2) * 4 + 2.5) + '" y2="11" stroke="#3a2810" stroke-width="1.8" stroke-linecap="round"/>';
  s += '</svg>';
  const sug = !n && (i === t.suggested), one = !m && n === M - 1;
  return '<i class="ck-cell' + (m ? ' m' : '') + (newM ? ' m-new' : '') + (sug ? ' sug' : '') + (one ? ' one' : '') + (cl ? ' cl' : '') + '" title="' + E(t.rungs[i]) + ' · ' + n + '/' + M + '"><b class="fl"></b>' + s + '</i>';
}
function renderAcc(){
  const host = $('ck-acc'), p = P();
  if(isBackdated() || (VIEW !== 'card')){ host.hidden = true; return; }
  const rows = accRows();
  if(!rows.length){ host.hidden = true; return; }
  const ladder = rows.filter(r => r.e.tier >= 1 && r.e.tier <= 3).map(r => r.id);
  fetchTracks(ladder);
  let gained = 0;
  const data = rows.map(r => {
    const raw = trackFor(r.id), t = raw && raw.kind === 'ladder' && window.cyTrackWith ? cyTrackWith(r.e, raw) : null;
    if(t) gained += t.today.reduce((a, v) => a + v, 0);
    return Object.assign({}, r, {t, count: raw && raw.kind === 'count' ? raw : null});
  });
  const sig = JSON.stringify(data.map(r => [r.id, r.role, r.t && r.t.after, r.t && r.t.weight, setsFor(r.id).length, r.id === CURRENT])) + W.failed;
  if(sig === W.sig.acc) return; W.sig.acc = sig;
  host.hidden = false;
  const html = data.map(r => {
    const e = r.e, c = col(e.muscle_group), n = setsFor(r.id).length, on = r.id === CURRENT;
    const nm = '<span class="nm"><b>' + E(short(e.name)) + '</b><span><i>' + E(r.role) + '</i>' + (r.t && r.t.weight != null ? ' · ' + (r.t.weight > 0 ? fmtW(r.t.weight) + 'KG' : 'BW') : '') + '</span></span>';
    if(r.t){
      const A = !RM() && !!W.accPrev[r.id + '@' + r.t.weight], pv = W.accPrev[r.id + '@' + r.t.weight];
      W.accPrev[r.id + '@' + r.t.weight] = r.t.after.slice();
      let hi = -1; r.t.after.forEach((v, i) => { if(v > 0) hi = i; });
      const mast = r.t.after.filter(v => v >= (r.t.mastery || 5)).length;
      return '<button type="button" class="ck-mr' + (on ? ' on' : '') + (n ? ' live' : '') + '" style="--c:' + c + '" onclick="ckGo(' + r.id + ')">' + nm
        + '<span class="cells">' + r.t.rungs.map((_, i) => tallyCell(i, r.t, A ? pv : null, A, false)).join('') + '</span>'
        + '<span class="hi"><b>' + (hi >= 0 ? E(r.t.rungs[hi]) : '—') + '</b>' + mast + '/' + r.t.rungs.length + '</span></button>';
    }
    if(e.tier === 4 || r.count){ const tg = (r.count && r.count.target) || 2;
      return '<button type="button" class="ck-mr' + (on ? ' on' : '') + (n ? ' live' : '') + '" style="--c:' + c + '" onclick="ckGo(' + r.id + ')">' + nm
        + '<span class="cnt">' + Array.from({length: tg}, (_, i) => '<i class="' + (i < n ? 'f' : '') + '"></i>').join('') + '<em>PRIMER · ' + Math.min(n, tg) + '/' + tg + '</em></span><span class="hi"></span></button>'; }
    return '<button type="button" class="ck-mr' + (on ? ' on' : '') + '" style="--c:' + c + '" onclick="ckGo(' + r.id + ')">' + nm
      + '<span class="cells wait">' + (W.failed ? 'offline · track appears once back online' : 'loading track…') + '</span><span class="hi"></span></button>';
  }).join('');
  host.innerHTML = '<div class="ck-w-h"><span class="dot"></span>Accumulation<span class="id">W-03</span><span class="sp"></span><span class="odo' + (gained ? ' lit' : '') + '">+' + gained + '</span>&nbsp;pass' + (gained === 1 ? '' : 'es') + ' today</div>'
    + '<div class="ck-mx">' + html + '</div>'
    + '<div class="ck-mx-leg"><span><i style="background:#c9d1da"></i>banked</span><span><i style="background:' + GOLD + '"></i>today</span><span><i style="background:linear-gradient(180deg,#ffe3a6,#e9b35f)"></i>mastered</span><span><i class="sg"></i>aim</span></div>'
    + '<i class="ck-screw a"></i>';
}

// ── W-04 · flight-data-recorder tape: past sessions → today's ticks ─────────
const PH_H = ph => ph === 't1a' || ph === 't1b' ? 46 : ph === 't2' ? 32 : (ph || '').indexOf('goal') === 0 ? 26 : ph === 'warm' ? 12 : 18;
const MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'], DOW = ['SUN','MON','TUE','WED','THU','FRI','SAT'];
function dd(iso){ const [y, m, d] = iso.split('-').map(Number), dt = new Date(Date.UTC(y, m - 1, d)); return {d: d + ' ' + MON[m - 1].toUpperCase(), w: DOW[dt.getUTCDay()]}; }
function utcMs(ts){ return Date.parse(String(ts).replace(' ', 'T') + 'Z'); }
function renderTape(){
  const host = $('ck-tape'), past = (typeof RECENT !== 'undefined' && RECENT) || [];
  if(isBackdated() || VIEW !== 'card' || (!past.length && !(LIVE.sets || []).length)){ host.hidden = true; return; }
  const sets = (LIVE.sets || []).filter(s => s.recorded_at), now = Date.now();
  const sig = JSON.stringify([past.length, sets.map(s => s.id), W.tapeSel, Math.floor(now / 60000)]);
  if(sig === W.sig.tape) return; const first = W.sig.tape == null; W.sig.tape = sig;
  host.hidden = false;
  const cards = past.slice().reverse().map(s => { const k = dd(s.day), maxN = Math.max(1, ...s.blocks.map(b => b.n));
    return '<button type="button" class="ck-ps' + (W.tapeSel === s.id ? ' sel' : '') + (s.kind === 'recovery' ? ' rec' : '') + '" onclick="ckTapeSel(' + s.id + ')">'
      + '<span class="d">' + k.d + '<small>' + k.w + '</small></span>'
      + '<span class="t1d">' + s.t1.map(t => '<i style="background:' + col(t.g) + '"></i>').join('') + '</span>'
      + '<span class="bars">' + s.blocks.slice(0, 9).map(b => '<i style="background:' + col(b.g) + ';width:' + Math.round(30 + 70 * b.n / maxN) + '%"></i>').join('') + '</span>'
      + '<span class="n">' + s.sets + ' SETS</span></button>'; }).join('');
  // today: one tick per set on a time axis (at least 90 min wide), NOW marker
  let today = '';
  if(sets.length){
    const t0 = utcMs(sets[0].recorded_at), span = Math.max(90 * 60e3, now - t0 + 6 * 60e3), Wd = 190, x = t => 8 + (Wd - 16) * Math.min(1, (t - t0) / span);
    let lastPh = null, lastLab = -99;
    const ticks = sets.map((s, i) => { const t = utcMs(s.recorded_at), px = x(t), lab = s.phase !== lastPh && s.phase && s.phase !== 'warm' && px - lastLab >= 16; lastPh = s.phase; if(lab) lastLab = px;
      return '<i class="tk' + (i === sets.length - 1 && !first && !RM() ? ' new' : '') + '" style="left:' + px.toFixed(1) + 'px;height:' + PH_H(s.phase) + 'px;background:' + col(s.muscle_group) + (s.pending ? ';opacity:.5' : '') + '" title="' + E(s.exercise_name) + ' · ' + E(setLabel(s)) + '"></i>'
        + (lab ? '<span class="tg" style="left:' + px.toFixed(1) + 'px;bottom:' + (PH_H(s.phase) + 17) + 'px;color:' + col(s.muscle_group) + '">' + E(String(s.phase).replace('goal:', '').toUpperCase()) + '</span>' : ''); }).join('');
    const hhmm = t => new Date(t).toTimeString().slice(0, 5);
    today = '<div class="ck-today" style="width:' + Wd + 'px"><span class="lab">TODAY · ' + sets.length + '</span><span class="ax"></span>' + ticks
      + (LIVE.finished ? '' : '<span class="now" style="left:' + x(now).toFixed(1) + 'px"></span>')
      + '<span class="tm" style="left:8px">' + hhmm(t0) + '</span><span class="tm" style="left:' + (Wd - 8) + 'px">' + hhmm(t0 + span) + '</span></div>';
  }
  const sel = past.find(s => s.id === W.tapeSel);
  const ro = sel ? '<b>' + dd(sel.day).w + ' ' + dd(sel.day).d + '</b> · ' + sel.sets + ' sets · ' + sel.mins + ' min · ' + (sel.vol >= 1000 ? (sel.vol / 1000).toFixed(1) + 'k' : sel.vol) + ' kg'
      + (sel.t1.length ? ' · ' + sel.t1.map(t => '<span class="tag">T1</span> ' + E(short(t.name)) + ' ' + t.n + '×' + fmtW(t.top)).join(' ') : '')
    : sets.length ? '<b>Today</b> · ' + sets.length + ' sets so far · tap a past session to compare' : 'Tap a session to read it back';
  host.innerHTML = '<div class="ck-w-h"><span class="dot"></span>Recorder<span class="id">W-04</span><span class="sp"></span>' + past.length + ' sessions → now</div>'
    + '<div class="ck-tape-sc" id="ck-tape-sc"><div class="ck-tape-in">' + cards + today + '</div></div><div class="ck-ro">' + ro + '</div>';
  if(!W.tapeScrolled){ W.tapeScrolled = true; const sc = $('ck-tape-sc'); if(sc) sc.scrollLeft = sc.scrollWidth; }
}
window.ckTapeSel = id => { W.tapeSel = W.tapeSel === id ? null : id; renderTape(); };

// ── W-05 · movement-pattern bus: one segment per gym_functions pattern ──────
function renderBus(){
  const host = $('ck-bus'); if(isBackdated() || VIEW !== 'card'){ host.hidden = true; return; }
  const p = P(), e = curEx(), lifting = COVERAGE.filter(g => g.functions && g.functions.length);
  if(!lifting.length){ host.hidden = true; return; }
  const focus = (p && p.groups) || [];
  const order = lifting.slice().sort((a, b) => (focus.indexOf(a.key) < 0 ? 9 : focus.indexOf(a.key)) - (focus.indexOf(b.key) < 0 ? 9 : focus.indexOf(b.key)));
  const sig = JSON.stringify([order.map(g => g.key), (LIVE.sets || []).length, e && e.id]);
  if(sig === W.sig.bus) return; const prevHot = W.busHot || {}; W.sig.bus = sig; const hotNow = {};
  host.hidden = false;
  const rows = order.map(g => { const big = focus.indexOf(g.key) >= 0 || !focus.length, c = col(g.key);
    const segs = g.functions.map(f => { const n = fnSetCount(g.key, f.key), d = n ? 0 : f.days_since, key = g.key + '.' + f.key;
      if(n) hotNow[key] = 1;
      const lv = n ? 1 : d == null ? .12 : d <= 2 ? .75 : d <= 5 ? .5 : d <= 9 ? .3 : .15;
      const cur = e && e.muscle_group === g.key && e.function === f.key;
      return '<button type="button" class="ck-seg' + (n ? ' hot' : '') + (d == null && !n ? ' empty' : '') + (cur ? ' foc' : '') + (n && !prevHot[key] && W.busHot && !RM() ? ' rise' : '')
        + '" style="--c:' + c + ';--lv:' + lv + '" onclick="tfOpenStanding(\'' + g.key + '\')" title="' + E(f.label) + '"><span class="l">' + E(f.label) + '</span><span class="dd">'
        + (n ? n + ' TODAY' : d == null ? 'NEVER' : d + 'D') + '</span><span class="bar"></span></button>'; }).join('');
    return '<div class="ck-bus-r' + (big ? '' : ' sm') + '"><span class="g" style="color:' + c + '"><i style="background:' + c + '"></i>' + E(g.key === 'shoulders' ? 'SHLDR' : (LBL[g.key] || g.label).toUpperCase().slice(0, 5)) + '</span><span class="segs">' + segs + '</span></div>'; }).join('');
  W.busHot = hotNow;
  host.innerHTML = '<div class="ck-w-h"><span class="dot"></span>Pattern bus<span class="id">W-05</span><span class="sp"></span>lit by recency · today glows</div>' + rows + '<i class="ck-screw c"></i>';
}

window.ckWidgets = function(){ renderAcc(); renderTape(); renderBus(); };
// The tape's NOW marker moves; a quiet minute tick keeps it honest.
setInterval(() => { if(!document.hidden && $('ck-tape') && !$('ck-tape').hidden) renderTape(); }, 60e3);
window.ckWidgets();
})();

/* ── Supersets: channel strips in the deck (D65, D66) ──────────────────────
 * Phase 2 only (both T1s Finished). Up to 4 channels, each one exercise
 * logger. Logging on a channel moves to the next; a round ends when the last
 * channel logs, then rest runs (the longest among the channels), with a 15 s
 * switch cue between channels mid-round. Classification is untouched: sets
 * stay chronological and get their phase exactly as if logged one by one.
 * Finished on a channel closes its step and removes it. The channels are part
 * of the resume state (train_resume_v1, per training day). */
(function(){
'use strict';
const $ = id => document.getElementById(id);
const E = v => esc(v);
const P = () => (LIVE && LIVE.program) || null;
const col = g => MG_COLORS[g] || '#d4a574';
const short = n => String(n || '').replace(/^Fa Jin : /, 'FJ · ').replace(' (wide-grip)', ' WG').replace(' (heavy)', '');
const MAX = 4, SWITCH_S = 15;
const RM = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const ROLE = {t2: 'T2', sh: 'SH', ar: 'AR', co: 'CO', t1a: 'T1', t1b: 'T1', pr1: 'P1', pr2: 'P2'};
let CH = {ids: [], active: 0, round: 1, logged: []}, adding = false, prevLocked = null;

const allowed = () => !isBackdated() && (!P() || (window.cyPhase2Open && cyPhase2Open()));
function save(){ rsPut({ch: CH.ids.length ? CH : null}); }
function restore(){
  const c = rsLoad().ch;
  if(c && Array.isArray(c.ids)){ const ids = c.ids.filter(id => EX_BY_ID[id]).slice(0, MAX);
    if(ids.length) CH = {ids, active: Math.min(c.active || 0, ids.length - 1), round: c.round || 1, logged: (c.logged || []).filter(id => ids.includes(id))}; }
}
function roleOf(id){ const st = window.cyStepFor ? cyStepFor(id) : null; return st ? (ROLE[st.key] || '') : ('T' + ((EX_BY_ID[id] || {}).tier || '')); }
function open(i){
  if(CURRENT !== CH.ids[i] && window.ckTimerBusy && ckTimerBusy()) return;
  CH.active = i; save(); if(CURRENT !== CH.ids[i]) openExercise(CH.ids[i]); else window.ckRender && ckRender();
}

window.ckSuperset = ids => {
  if(!allowed()){ toast('Supersets open in phase 2: tap ✓ Finished on both T1s first'); return; }
  ids = [...new Set(ids)].filter(id => EX_BY_ID[id]).slice(0, MAX); if(!ids.length) return;
  CH = {ids, active: 0, round: 1, logged: []}; save(); open(0);
};
window.ckAddChannel = () => {
  if(!allowed()){ toast('Supersets open in phase 2: tap ✓ Finished on both T1s first'); return; }
  if(CH.ids.length >= MAX){ toast('Four channels at most'); return; }
  if(window.ckTimerBusy && ckTimerBusy()) return;
  adding = true; openPicker();  // renderPicker (wrapped below) titles it
};
window.ckDropChannel = (id, ev) => {
  if(ev) ev.stopPropagation();
  const i = CH.ids.indexOf(id); if(i < 0) return;
  if(id === CURRENT && window.ckTimerBusy && ckTimerBusy()) return;
  CH.ids.splice(i, 1); CH.logged = CH.logged.filter(x => x !== id);
  if(CH.ids.length < 2){ CH = {ids: [], active: 0, round: 1, logged: []}; save(); window.ckRender && ckRender(); return; }
  if(CH.active >= CH.ids.length) CH.active = 0;
  save(); if(id === CURRENT) open(CH.active); else window.ckRender && ckRender();
};
window.ckChannel = i => open(i);
// Up next offers the phase-2 plan as one superset once it has 2+ open steps.
window.ckSupersetOffer = () => {
  if(!P() || !allowed() || CH.ids.length >= 2 || !window.cyFlowSteps) return '';
  const ids = [...new Set(cyFlowSteps().filter(st => st.tri && !(window.cyStepClosed && cyStepClosed(st.id))).map(st => st.id))].filter(id => EX_BY_ID[id]).slice(0, MAX);
  if(ids.length < 2) return '';
  return '<button type="button" class="ck-upn ss" onclick="ckSuperset([' + ids.join(',') + '])"><span class="k">SUPERSET ▸</span><span class="v">' + ids.map(id => E(short(EX_BY_ID[id].name))).join(' + ')
    + '<small>PHASE 2 · ' + ids.length + ' CHANNELS · ROUND-ROBIN</small></span><span class="go">⇉</span></button>';
};

// Picking in "add a channel" mode adds instead of replacing.
const _open = openExercise;
let redirect = null;   // set by Finished on a channel: where the flow goes next
openExercise = function(id){
  if(redirect && EX_BY_ID[redirect]){ id = redirect; redirect = null; const rb = $('cy-next'); if(rb) rb.remove(); }
  const pickOpen = $('pick-sheet') && $('pick-sheet').classList.contains('on');
  if(adding && pickOpen && EX_BY_ID[id]){
    adding = false;
    if(!CH.ids.length && CURRENT && CURRENT !== id) CH.ids.push(CURRENT);
    if(!CH.ids.includes(id)) CH.ids.push(id);
    CH.ids = CH.ids.slice(0, MAX); CH.active = CH.ids.indexOf(id); save();
  } else if(CH.ids.includes(id)) { CH.active = CH.ids.indexOf(id); save(); }
  adding = false;
  return _open(id);
};
const _renderPicker = renderPicker;
renderPicker = function(){
  _renderPicker();
  if(!adding) return;
  const t = document.querySelector('#pick-panel .sheet-title'); if(!t) return;
  const n = Math.max(CH.ids.length, CURRENT ? 1 : 0) + 1;
  t.innerHTML = 'Add channel <span class="ck-pick-ch">CH' + n + '</span>';
  const h = t.closest('.sheet-h');
  if(h && !h.nextElementSibling.classList.contains('ck-pick-sub')) h.insertAdjacentHTML('afterend', '<div class="sheet-sub ck-pick-sub">Superset · logging moves through the channels in order</div>');
};
const _closePicker = closePicker;
closePicker = function(){ adding = false; return _closePicker(); };

// Logging on a channel: next channel, or end the round with the long rest.
const _logSet = logSet;
logSet = function(id, tt, extra){
  const inCh = CH.ids.length >= 2 && CH.ids.includes(id) && !(extra && extra.inline) && !isBackdated() && allowed();
  const before = setsFor(id).length;
  const p = _logSet(id, tt, extra);
  if(inCh && setsFor(id).length > before){          // the set exists (optimistic): it counts for the round
    const r0 = CH.round;
    // The outbox drops a set the server refuses (4xx) from LIVE.sets. If that
    // happens, the channel hasn't really logged: give it back to the round.
    Promise.resolve(p).then(() => {
      if(setsFor(id).length > before || !CH.ids.includes(id)) return;
      if(CH.round === r0 + 1 && !CH.logged.length){ CH.round = r0; CH.logged = CH.ids.filter(x => x !== id); }
      else CH.logged = CH.logged.filter(x => x !== id);
      CH.active = CH.ids.indexOf(id); save(); window.ckChannels();
    });
    if(!CH.logged.includes(id)) CH.logged.push(id);
    const left = CH.ids.filter(x => !CH.logged.includes(x));
    if(left.length){
      startRest(SWITCH_S);
      const nx = CH.ids.indexOf(left[0]); CH.active = nx; save();
      const nm = EX_BY_ID[left[0]].name;
      setTimeout(() => { if(CURRENT === id) { open(nx); toast('Switch → CH' + (nx + 1) + ' · ' + nm); } }, 650);
    } else {
      const rest = Math.max(...CH.ids.map(x => (EX_BY_ID[x] || {}).rest_s || 90));
      startRest(rest); CH.round++; CH.logged = []; CH.active = 0; save();
      try { if(navigator.vibrate) navigator.vibrate([10, 40, 10]); } catch(_){}
      setTimeout(() => { if(CURRENT === id) { open(0); toast('Round ' + (CH.round - 1) + ' done · rest ' + fmtDur(rest)); } }, 650);
    }
  }
  return p;
};
// Finished on a channel closes its step (train_cycle.js) and removes it; the
// flow then carries on in the superset (the next channel), not the plan order.
// With one channel left it stays open on its own.
const _fin = window.cyFinished;
if(_fin) window.cyFinished = function(){
  const id = CURRENT, i = CH.ids.indexOf(id);
  if(i < 0) return _fin.apply(this, arguments);
  CH.ids.splice(i, 1); CH.logged = CH.logged.filter(x => x !== id);
  const left = CH.ids.slice();
  if(CH.ids.length < 2) CH = {ids: [], active: 0, round: 1, logged: []};
  else { const nxt = CH.ids.findIndex((x, k) => k >= i && !CH.logged.includes(x)); CH.active = nxt >= 0 ? nxt : 0; }
  save();
  const target = left.length ? (CH.ids.length ? CH.ids[CH.active] : left[0]) : null;
  redirect = target;
  const r = _fin.apply(this, arguments);
  // fallback: open the channel once the fold has landed, whatever happened
  setTimeout(() => { if(redirect){ const t = redirect; redirect = null; if(CURRENT !== t && EX_BY_ID[t]) openExercise(t); } }, RM() ? 60 : 800);
  if(target) setTimeout(() => toast('→ ' + (CH.ids.length ? 'CH' + (CH.active + 1) + ' · ' : '') + EX_BY_ID[target].name), RM() ? 80 : 820);
  return r;
};

// The plan had nothing next, so the fold lands on the hub (CURRENT = null,
// renderAll): open the next channel right there, so the deck swaps
// exercises in place instead of dropping and rising again.
const _ra = renderAll;
renderAll = function(){
  if(redirect && CURRENT === null && EX_BY_ID[redirect]){ const t = redirect; redirect = null; return openExercise(t); }
  return _ra.apply(this, arguments);
};

window.ckChannels = function(){
  const host = $('ck-chs'); if(!host) return;
  const p = P(), show = !!CURRENT && VIEW === 'card' && !isBackdated() && (!!p || CH.ids.length);
  if(!show){ host.innerHTML = ''; return; }
  const ok = allowed(), unlockNow = prevLocked === true && ok; prevLocked = !ok;
  if(CH.ids.length && !ok){ CH = {ids: [], active: 0, round: 1, logged: []}; save(); }   // D65: phase 2 closed again
  if(CH.ids.length < 2){
    host.innerHTML = '<div class="ck-chs-row solo"><button type="button" class="ck-addch wide' + (ok ? '' : ' lock') + (unlockNow ? ' unl' : '') + '" onclick="ckAddChannel()">'
      + (ok ? '<b>+</b><span>SUPERSET · ADD A CHANNEL</span>' : '<b>🔒</b><span>SUPERSETS OPEN IN PHASE 2 · FINISH BOTH T1s</span>') + '</button></div>';
    return;
  }
  const tabs = CH.ids.map((id, i) => { const e = EX_BY_ID[id], c = col(e.muscle_group), n = setsFor(id).length, done = CH.logged.includes(id);
    return '<div class="ck-ch' + (id === CURRENT ? ' on' : '') + '" style="--c:' + c + '">'
      + '<button type="button" class="sel" onclick="ckChannel(' + i + ')" aria-pressed="' + (id === CURRENT) + '">'
      + '<span class="cn"><b>CH' + (i + 1) + '</b>' + E(roleOf(id)) + '</span><span class="nmx">' + E(short(e.name)) + '</span>'
      + '<span class="dots">' + Array.from({length: Math.max(3, Math.min(n, 6))}, (_, k) => '<i class="' + (k < n ? 'f' : '') + '"></i>').join('') + '<em' + (done ? ' class="g"' : '') + '>' + (done ? '✓ R' + CH.round : n + '') + '</em></span></button>'
      + '<button type="button" class="cx" aria-label="Remove channel ' + (i + 1) + ', ' + E(e.name) + '" onclick="ckDropChannel(' + id + ',event)">✕</button></div>'; }).join('');
  host.innerHTML = '<div class="ck-chs-row">' + tabs
    + (CH.ids.length < MAX ? '<button type="button" class="ck-addch" onclick="ckAddChannel()" aria-label="Add a channel"><b>+</b>CH</button>' : '')
    + '<span class="ck-rnd">RND<b>' + CH.round + '</b></span></div>';
};

restore();
window.ckChannels();
})();
