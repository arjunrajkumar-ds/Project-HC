/* train_cycle.js — the 48-hour-cycle UI on /train.
 *
 * Specs: logic/programs/cycle/session-flow.md (screens), logic/shared/
 * ui-components.md (components), logic/shared/motion-and-aesthetics.md (motion).
 * Reference rendering: docs/wireframes/train-phase-bar.html (v3).
 *
 * Loaded BEFORE train.html's inline script. Everything here is cy-prefixed and
 * only *reads* the page's globals (LIVE, EX_BY_ID, BANK, PREFILL, CURRENT, VIEW,
 * apiPost, ...) at call time. Server output lives in LIVE.program (see
 * gymtracker/programs/cycle.py::evaluate). Animations are diff-driven:
 * only what changed since the last render animates; first paint, resync and
 * day switches are silent (STAGE_SILENT / CY.prev = null).
 */
(function(){
'use strict';

const CY = { prev: null, dayKey: null, pick: null, lift: {}, trackCache: {}, cardPrev: {}, rcPrev: {}, pending: {}, failed: {} };
window.CY = CY;
const RM = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const GROUPS = ['chest', 'back', 'legs', 'shoulders'];
const LBL = {chest:'Chest', back:'Back', legs:'Legs', shoulders:'Shoulders', arms:'Arms', core:'Core'};
const PART = {sh:'shoulders', ar:'arms', co:'core'};
const PLBL = {sh:'SH', ar:'AR', co:'CO'};
const GOLD = '#e6b877', GOLD_HI = '#fff1cf';
const col = g => ((typeof MG_COLORS !== 'undefined') && MG_COLORS[g]) || '#d4a574';
const P = () => ((typeof LIVE !== 'undefined') && LIVE && LIVE.program) || null;
const E = v => (window.esc ? esc(v) : String(v == null ? '' : v));
const fmtH = h => h == null ? 'never' : (h < 48 ? Math.round(h) + 'h' : Math.round(h / 24) + 'd');

// ── Shared accumulation (client mirror of gymtracker/accumulation.py) ───────
// GRID is one ladder for the whole app (which rep targets exist at each set
// count); SCHEMES gives each tier a {sets, reps} slice of it, and the grid's
// gaps prune the slice. Keep both in step with gymtracker/accumulation.py.
const GRID = {2: [10,12], 3: [4,5,6,7,8,10,12], 4: [4,5,6,7,8,10,12], 5: [3,4,5]};
const SCHEMES = {1: {sets: [3,4,5], reps: [3,4,5,6,7,8]},
                 2: {sets: [2,3,4], reps: [6,7,8,10,12]},
                 3: {sets: [2,3,4], reps: [8,10,12]}};
// D64: lowest two-set rung of a tier's slice, or null (T1 has none). An
// exercise's own ladder (sc, D70) decides for itself.
function shortBar(tier, sc){ const t = rungs(tier, 'weight_reps', sc).filter(p => p[0] === 2).map(p => p[1]); return t.length ? Math.min(...t) : null; }
const timed = tt => tt === 'time' || tt === 'weight_time';
const MIN_RUNGS = (window.CFG && window.CFG['ladder.min_rungs']) || 3;  // STRETCH-B2
function cellOk(tt, s, v){ return timed(tt) ? (s >= 3 && s <= 6 && [30,45,60].includes(v)) : (GRID[s] || []).includes(v); }
// sc: the exercise's own [[sets, target], ...] (EX_BY_ID[id].schemes or a
// track's rung_pairs), else the tier's slice. Mirrors accumulation.rungs.
function rungs(tier, tt, sc){
  let pairs = [];
  if(!SCHEMES[tier]) return [];
  if(sc && sc.length){ const seen = new Set();
    sc.forEach(p => { const k = p[0] + 'x' + p[1]; if(cellOk(tt, +p[0], +p[1]) && !seen.has(k)){ seen.add(k); pairs.push([+p[0], +p[1]]); } });
    if(pairs.length < MIN_RUNGS) pairs = []; }
  if(!pairs.length){
    if(timed(tt)){ for(let s=3;s<=6;s++) [30,45,60].forEach(v=>pairs.push([s,v])); }
    else { const sl = SCHEMES[tier]; sl.sets.forEach(s => sl.reps.forEach(r => { if((GRID[s]||[]).includes(r)) pairs.push([s,r]); })); } }
  return pairs.sort((a,b)=>(a[0]*a[1]-b[0]*b[1]) || (a[0]-b[0]));
}
const exSc = id => (EX_BY_ID[id] || {}).schemes || null;
const rlab = (p, tt) => p[0] + '×' + p[1] + (timed(tt) ? 's' : '');
const wk = w => Math.round((+w || 0) * 4) / 4;
const val = (s, tt) => timed(tt) ? (+s.duration_s || 0) : (+s.reps || 0);
// D64: a qualifying TWO-SET day banks one rung by volume, for tiers with no
// two-set rung of their own (T1). Mirrors accumulation.two_set_credit.
function twoSetCredit(tier, tt, vals, sc){
  if(timed(tt) || shortBar(tier, sc) !== null || vals.length !== 2) return null;
  const rs = rungs(tier, tt, sc); if(!rs.length) return null;
  const low = Math.min(...vals);
  if(low < Math.max(...rs.map(p => p[1]))) return null;
  const vol = vals[0] + vals[1];
  let best = null;
  rs.forEach(([n, t], i) => {
    if(t > low || n * t > vol) return;
    if(best === null || n * t > best[0] || (n * t === best[0] && n < best[1])) best = [n * t, n, i];
  });
  return best === null ? null : best[2];
}
function dayPasses(tier, tt, vals, sc){
  const out = rungs(tier, tt, sc).map(([n, t]) => vals.filter(v => v >= t).length >= n ? 1 : 0);
  const c = twoSetCredit(tier, tt, vals, sc);
  if(c !== null) out[c] = 1;
  return out;
}
function byWeight(sets, tt){ const o = {}; sets.forEach(s => { (o[wk(s.weight_kg)] = o[wk(s.weight_kg)] || []).push(val(s, tt)); }); return o; }
function bestDay(tier, tt, sets, sc){
  const rs = rungs(tier, tt, sc); if(!rs.length || !sets.length) return null;
  const by = byWeight(sets, tt); let best = null;
  Object.keys(by).forEach(w => { const p = dayPasses(tier, tt, by[w], sc), hi = p.lastIndexOf(1), q = by[w].filter(v => v >= rs[0][1]).length;
    const k = [hi, q, +w]; if(!best || k[0] > best.k[0] || (k[0] === best.k[0] && (k[1] > best.k[1] || (k[1] === best.k[1] && k[2] > best.k[2])))) best = {k, w: +w, p, hi, q}; });
  return best;
}
const working = s => s.phase && s.phase !== 'warm';
window.cyRungs = rungs;

// ── Haptics + effects layer (embers) ────────────────────────────────────────
function buzz(p){ try { if(navigator.vibrate) navigator.vibrate(p); } catch(_){} }
let FX = null;
function fx(){
  if(FX) return FX;
  const c = document.createElement('canvas'); c.className = 'cy-fx'; document.body.appendChild(c);
  const ctx = c.getContext('2d'); const parts = [];
  const size = () => { const d = window.devicePixelRatio || 1; c.width = innerWidth * d; c.height = innerHeight * d; ctx.setTransform(d,0,0,d,0,0); };
  size(); addEventListener('resize', size);
  let raf = null;
  function tick(){
    ctx.clearRect(0, 0, innerWidth, innerHeight);
    for(let i = parts.length - 1; i >= 0; i--){
      const p = parts[i]; p.t += 16;
      const k = Math.min(p.t / p.d, 1), e = p.mode === 'fly' ? k * k : 1 - Math.pow(1 - k, 3);
      let x, y;
      if(p.mode === 'fly'){ const mx = (p.x0 + p.x1) / 2 + p.bend, my = Math.min(p.y0, p.y1) - 40 - Math.random() * 2;
        x = (1-e)*(1-e)*p.x0 + 2*(1-e)*e*mx + e*e*p.x1; y = (1-e)*(1-e)*p.y0 + 2*(1-e)*e*my + e*e*p.y1; }
      else { x = p.x0 + Math.cos(p.a) * p.r * e; y = p.y0 + Math.sin(p.a) * p.r * e + 12 * k * k; }
      const a = p.mode === 'fly' ? (k < .85 ? 1 : (1 - k) / .15) : 1 - k;
      ctx.globalAlpha = Math.max(0, a); ctx.fillStyle = p.c;
      ctx.beginPath(); ctx.arc(x, y, p.s * (p.mode === 'fly' ? 1 : (1 - k * .6)), 0, 6.283); ctx.fill();
      ctx.globalAlpha = Math.max(0, a * .35); ctx.beginPath(); ctx.arc(x, y, p.s * 2.6, 0, 6.283); ctx.fill();
      if(k >= 1) parts.splice(i, 1);
    }
    ctx.globalAlpha = 1;
    raf = parts.length ? requestAnimationFrame(tick) : null;
  }
  FX = { add(p){ if(parts.length < 120) parts.push(p); if(!raf) raf = requestAnimationFrame(tick); } };
  return FX;
}
function center(el){ const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }
function embers(fromEl, toEl, n, delay){
  if(RM() || !fromEl) return;
  setTimeout(() => {
    const vis = el => { const r = el.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight && r.width > 0; };
    if(!vis(fromEl)) return;
    const [x0, y0] = center(fromEl), t = (toEl && vis(toEl)) ? center(toEl) : null;
    for(let i = 0; i < n; i++) fx().add(t
      ? {mode:'fly', x0: x0 + (Math.random()-.5)*10, y0, x1: t[0], y1: t[1], bend: (Math.random()-.5)*80, t: -i*35, d: 620 + Math.random()*180, s: 1.6 + Math.random()*1.4, c: i % 3 ? GOLD : GOLD_HI}
      : {mode:'burst', x0, y0, a: Math.random()*6.283, r: 18 + Math.random()*34, t: -i*8, d: 700 + Math.random()*300, s: 1.4 + Math.random()*1.6, c: i % 2 ? GOLD : GOLD_HI});
  }, delay || 0);
}
window.cyEmbers = embers;

// ── Four clock (component: group clock) ─────────────────────────────────────
const AX = [{g:'chest',a:-90,L:'CHEST'},{g:'shoulders',a:0,L:'SHLDR'},{g:'legs',a:90,L:'LEGS'},{g:'back',a:180,L:'BACK'}];
function arc(cx, cy, r, a0, a1){ const p = a => [cx + Math.cos(a*Math.PI/180)*r, cy + Math.sin(a*Math.PI/180)*r]; const [x0,y0] = p(a0), [x1,y1] = p(a1);
  return 'M'+x0.toFixed(2)+' '+y0.toFixed(2)+' A'+r+' '+r+' 0 '+((a1-a0)>180?1:0)+' 1 '+x1.toFixed(2)+' '+y1.toFixed(2); }
function clock(hours, o){
  o = o || {}; const T = o.threshold || 48, mini = !!o.mini, cx = 150, cy = 150, r = mini ? 96 : 82, sw = mini ? 30 : 17;
  const H = {}; GROUPS.forEach(g => H[g] = hours[g] == null ? 999 : hours[g]);
  const rank = o.rank || [], sel = o.sel;
  const FG = (!mini && o.fz && o.fz.groups) || null, R0 = 26, R1 = r - sw / 2 - 9, rr = l => R0 + (R1 - R0) * Math.min(100, l) / 100;
  let s = '<svg class="cy-clock" viewBox="0 0 300 300" width="'+(o.w||300)+'" height="'+(o.w||300)+'">' + (mini ? '' : '<defs><filter id="cyglow" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="3.5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
    + '<pattern id="cyhatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="5" stroke="#fff" stroke-opacity=".16" stroke-width="1.6"/></pattern></defs>');
  AX.forEach(x => { const a0 = x.a - 40, a1 = x.a + 40, k = H[x.g] / T, c = col(x.g), rk = rank.indexOf(x.g);
    s += '<g'+(o.click ? ' class="cy-qd" onclick="'+o.click+'(\''+x.g+'\')"' : '')+'>';
    if(FG && FG[x.g] && FG[x.g].load > .5){ const L = FG[x.g].load, R = rr(L), w = wedge(cx, cy, R, a0 + 3, a1 - 3);   // load: wedge from the centre
      s += '<path class="cy-fzw" d="'+w+'" fill="'+c+'" fill-opacity="'+(L > o.fz.loaded_line ? .36 : .2)+'"/><path d="'+w+'" fill="url(#cyhatch)"/>'
        + '<path d="'+arc(cx,cy,R,a0+3,a1-3)+'" stroke="'+c+'" stroke-width="2" fill="none" opacity=".9"/>'; }
    s += '<path d="'+arc(cx,cy,r,a0,a1)+'" stroke="#1a1d21" stroke-width="'+sw+'" fill="none"/>';
    if(k > 0) s += '<path d="'+arc(cx,cy,r,a0,a0+(a1-a0)*Math.min(k,1)+.01)+'" stroke="'+c+'" stroke-width="'+sw+'" fill="none" opacity="'+(k>=1?1:.5)+'"'+(k>=1&&rk>=0&&!mini?' filter="url(#cyglow)"':'')+'/>';
    const n = k > 1 ? Math.floor(k - 1) : 0;
    for(let i = 0; i < Math.min(n, 9); i++){ const a = a0+4+i*((a1-a0-8)/8), r1 = r+sw/2+(mini?8:5), r2 = r1+(mini?18:9);
      s += '<line x1="'+(cx+Math.cos(a*Math.PI/180)*r1)+'" y1="'+(cy+Math.sin(a*Math.PI/180)*r1)+'" x2="'+(cx+Math.cos(a*Math.PI/180)*r2)+'" y2="'+(cy+Math.sin(a*Math.PI/180)*r2)+'" stroke="'+c+'" stroke-width="'+(mini?6:2.2)+'" stroke-linecap="round"/>'; }
    if(n > 9 && !mini){ const a = a1-2, rr = r+sw/2+20; s += '<text x="'+(cx+Math.cos(a*Math.PI/180)*rr)+'" y="'+(cy+Math.sin(a*Math.PI/180)*rr+3)+'" text-anchor="middle" class="cy-svgm" font-size="10" fill="'+c+'">+</text>'; }
    if(sel && sel.includes(x.g)) s += '<path d="'+arc(cx,cy,r-sw/2-(mini?10:6),a0,a1)+'" stroke="#edf0f3" stroke-width="'+(mini?5:2)+'" fill="none"/>';
    if(!mini){ const p = [cx+Math.cos(x.a*Math.PI/180)*(r+48), cy+Math.sin(x.a*Math.PI/180)*(r+48)], yo = x.a===-90?-10:(x.a===90?6:-4);
      s += '<text x="'+p[0]+'" y="'+(p[1]+yo)+'" text-anchor="middle" class="cy-svgm" font-size="9" letter-spacing="1.2" fill="'+c+'">'+x.L+'</text>'
        + '<text x="'+p[0]+'" y="'+(p[1]+yo+12)+'" text-anchor="middle" class="cy-svgm" font-size="9" fill="'+(k>=1?'#edf0f3':'#6b7480')+'">'+(k>=1?fmtH(hours[x.g]):'due in '+fmtH(T-H[x.g]))+(rk>=0?' · #'+(rk+1):'')+'</text>'
        + (FG && FG[x.g] ? '<text x="'+p[0]+'" y="'+(p[1]+yo+23)+'" text-anchor="middle" class="cy-svgm" font-size="8" fill="'+(FG[x.g].ready?'#7fb069':'#f0b45f')+'">load '+Math.round(FG[x.g].load)+'</text>' : ''); }
    s += '</g>'; });
  if(FG){                                              // ready ring, systemic arc, centre = due AND ready
    const n = AX.filter(x => H[x.g] >= T && FG[x.g] && FG[x.g].ready).length, sy = Math.min(100, o.fz.systemic || 0);
    s += '<circle cx="'+cx+'" cy="'+cy+'" r="'+rr(o.fz.ready_line)+'" fill="none" stroke="#6b7480" stroke-width="1" stroke-dasharray="2 3"/>'
      + '<g'+(o.center ? ' class="cy-qd" onclick="'+o.center+'"' : '')+'><circle cx="'+cx+'" cy="'+cy+'" r="'+(R0-2)+'" fill="#0a0b0d" stroke="#1f242b"/>'
      + (sy > .5 ? '<path d="'+arc(cx,cy,R0-2,-90,-90+Math.max(sy*3.6,1)-.01)+'" stroke="#b9a3d6" stroke-width="2.4" fill="none" opacity=".85"/>' : '')
      + '<text x="150" y="154" text-anchor="middle" class="cy-svgs" font-size="17" font-weight="700" fill="'+(n?'#edf0f3':'#6b7480')+'">'+n+'</text>'
      + '<text x="150" y="164" text-anchor="middle" class="cy-svgm" font-size="5.5" letter-spacing="1" fill="#6b7480">DUE+READY</text></g>';
    return s + '</svg>';
  }
  if(!mini){ const due = AX.filter(x => H[x.g] >= T).length;
    s += '<text x="150" y="148" text-anchor="middle" class="cy-svgs" font-size="26" font-weight="700" fill="'+(due?'#edf0f3':'#7fb069')+'">'+due+'<tspan font-size="13" fill="#6b7480" font-weight="500"> / 4</tspan></text>'
      + '<text x="150" y="165" text-anchor="middle" class="cy-svgm" font-size="8" letter-spacing="1.4" fill="#6b7480">'+(due?'GROUPS DUE':'ALL CLEAR')+'</text>'; }
  return s + '</svg>';
}
window.cyClock = clock;
function wedge(cx, cy, R, a0, a1){ const p = a => [cx + Math.cos(a*Math.PI/180)*R, cy + Math.sin(a*Math.PI/180)*R], [x0,y0] = p(a0), [x1,y1] = p(a1);
  return 'M'+cx+' '+cy+' L'+x0.toFixed(2)+' '+y0.toFixed(2)+' A'+R+' '+R+' 0 0 1 '+x1.toFixed(2)+' '+y1.toFixed(2)+' Z'; }

// ── Fatigue (logic/shared/fatigue.md) ───────────────────────────────────────
const FZ_WD = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
function fzWhen(s){ if(!s) return 'now'; const m = String(s).match(/(\d+)-(\d+)-(\d+) (\d+):(\d+)/); if(!m) return s;
  const d = new Date(+m[1], +m[2]-1, +m[3], +m[4], +m[5]), today = new Date(); today.setHours(0,0,0,0);
  const days = Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - today) / 864e5);
  return (days === 0 ? 'today' : days === 1 ? 'tmrw' : FZ_WD[d.getDay()]) + ' ' + m[4] + ':' + m[5]; }
function fzLine(f){ if(!f) return ''; const l = Math.round(f.load);
  return 'LOAD <b>'+l+'</b> · '+(f.ready ? '<span class="ok">READY</span>' : '<span class="hv">READY '+E(fzWhen(f.ready_at)).toUpperCase()+'</span>')
    + (f.spike ? ' · <span class="sp" title="This week\'s direct work vs your 4-week average">↑ '+(f.ratio ? f.ratio.toFixed(1)+'×' : 'NEW')+' WEEK</span>' : ''); }
function fzBar(f, line){ return '<div class="cy-fzb"><i style="width:'+Math.min(100, f ? f.load : 0).toFixed(1)+'%"></i><s style="left:'+line+'%"></s></div>'; }
// D69: one tap per group per day, fresh / normal / sore; the same tap again clears it.
// Sore / fresh stretch or shorten that group's recovery 15% for up to 3 days
// (or until its next T1); normal tells the model it was right.
const FEELS = ['fresh', 'normal', 'sore'];
window.cyFeel = (g, feel, ev) => { if(ev) ev.stopPropagation(); const p = P(), cur = p && p.fatigue && p.fatigue.groups[g] ? p.fatigue.groups[g].checkin : null;
  const next = cur === feel ? null : feel;
  obQueue('checkin', '/api/gym/fatigue/checkin', {group: g, feel: next}, 'checkin|' + g);
  buzz(8); renderAll(); skSheetRefresh();
  toast(!next ? LBL[g]+' check-in cleared' : LBL[g]+' · '+next+(next === 'sore' ? ' · recovers 15% slower for up to 3 days' : next === 'fresh' ? ' · recovers 15% faster for up to 3 days' : ' · the model keeps its pace')); };
function feelChips(g, f){ const cur = f && f.checkin;
  return '<div class="cy-feel3" role="group" aria-label="How '+(['legs','shoulders','arms'].includes(g) ? 'do' : 'does')+' your '+LBL[g].toLowerCase()+' feel today?">' + FEELS.map(v => '<button type="button" class="'+v+(cur === v ? ' on' : '')+'" aria-pressed="'+(cur === v)+'" onclick="cyFeel(\''+g+'\',\''+v+'\',event)">'+v.toUpperCase()+'</button>').join('') + '</div>'; }
function fzWhy(p){
  const fg = p.fatigue && p.fatigue.groups, rk = p.recommend.ranked || [], st = p.recommend.strict || [];
  if(!fg || !rk.length) return '';
  const top = rk.slice(0, 2), s2 = st.slice(0, 2), same = s2.every(g => top.includes(g));
  const loaded = g => '<b>'+LBL[g]+'</b> is still loaded ('+Math.round(fg[g].load)+'), ready '+E(fzWhen(fg[g].ready_at));
  if(same){ const hv = top.filter(g => !fg[g].ready);
    return '<div class="cy-fzwhy"><span class="k">CLOCK AND LOAD AGREE</span><b>'+top.map(g => LBL[g]).join(' + ')+'</b>: '
      + (hv.length ? 'the best of what\'s due. ' + hv.map(loaded).join('; ') + '.' : 'the most overdue, and recovered.') + '</div>'; }
  const out = s2.filter(g => !top.includes(g)), inn = top.filter(g => !s2.includes(g));
  return '<div class="cy-fzwhy diff"><span class="k">LOAD CHANGED THE PICK</span>The clock alone says <b>'+s2.map(g => LBL[g]).join(' + ')+'</b>. '
    + out.map(g => fg[g].ready ? '<b>'+LBL[g]+'</b> scores lower once freshness counts' : loaded(g)).join('; ') + '. '
    + inn.map(g => '<b>'+LBL[g]+'</b>').join(', ') + ' is overdue and fresher, so it moves up.</div>'; }

// The load sheet: 4 days back, 2 ahead, per group; the ranking maths underneath.
window.cyOpenLoad = async () => {
  const p = P(); if(!p || !p.fatigue) return;
  let ov = document.getElementById('cy-fzs'); if(ov) ov.remove();
  ov = document.createElement('div'); ov.id = 'cy-fzs'; ov.className = 'cy-fzs';
  ov.innerHTML = '<div class="cy-fzs-bg" onclick="cyCloseLoad()"></div><div class="cy-fzs-p"><div class="cy-fzs-grab"></div><div class="cy-fzs-h"><b>Load</b><button type="button" onclick="cyCloseLoad()" aria-label="Close">✕</button></div>'
    + '<div class="cy-fzs-s">Solid = what you did. Dashed = the drain if you rest. <span style="color:var(--gilt)">Gold</span> = due <i>and</i> ready: the window for that group.</div><div id="cy-fzs-c" class="cy-fzs-c">loading…</div></div>';
  document.body.appendChild(ov); requestAnimationFrame(() => ov.classList.add('on')); buzz(8);
  const r = await apiGet('/api/gym/fatigue/series');
  const host = document.getElementById('cy-fzs-c'); if(!host) return;
  host.innerHTML = r.ok && r.data.ok ? fzSheet(p, r.data) : 'Could not load the series.';
};
window.cyCloseLoad = () => { const ov = document.getElementById('cy-fzs'); if(!ov) return; ov.classList.remove('on'); setTimeout(() => ov.remove(), 260); };
function fzSheet(p, d){
  const F = p.fatigue, G = ['chest','back','legs','shoulders','arms','core','systemic'], W = 343, X0 = 56, X1 = 340, LH = 40, GAP = 7, Y0 = 16;
  const n = d.groups.chest.length, xs = i => X0 + i / (n - 1) * (X1 - X0), nowI = Math.round(-d.start_h / d.step_h);
  const yl = (y0, l) => y0 + LH - Math.min(100, l) / 100 * (LH - 4);
  let s = '<svg viewBox="0 0 '+W+' '+(Y0 + G.length * (LH + GAP) + 16)+'" width="100%" class="cy-fzl">';
  const now = Date.now();
  for(let i = 0; i < n; i++){ const t = new Date(now + (d.start_h + i * d.step_h) * 36e5); if(t.getHours() < d.step_h){ const x = xs(i);
    s += '<line x1="'+x+'" y1="'+(Y0-4)+'" x2="'+x+'" y2="'+(Y0 + G.length*(LH+GAP) - GAP)+'" stroke="#1a1d21"/><text x="'+(x+3)+'" y="'+(Y0 + G.length*(LH+GAP) + 8)+'" class="cy-svgm" font-size="7.5" fill="#6b7480">'+FZ_WD[t.getDay()]+'</text>'; } }
  G.forEach((g, gi) => { const y0 = Y0 + gi * (LH + GAP), yb = y0 + LH, c = g === 'systemic' ? '#b9a3d6' : col(g), ser = d.groups[g], ck = d.clock[g];
    s += '<rect x="'+X0+'" y="'+y0+'" width="'+(X1-X0)+'" height="'+LH+'" fill="#0e1013" rx="3"/>';
    if(ck){ let run = null; const flush = (a, b, k) => { const x = xs(a), w = Math.max(0, xs(b) - xs(a));
        s += k === 'w' ? '<rect x="'+x+'" y="'+y0+'" width="'+w+'" height="'+LH+'" fill="rgba(230,184,119,.2)"/><rect x="'+x+'" y="'+(yb-2)+'" width="'+w+'" height="2" fill="#e6b877"/>'
                       : '<rect x="'+x+'" y="'+y0+'" width="'+w+'" height="'+LH+'" fill="rgba(201,112,100,.13)"/>'; };
      for(let i = 0; i < n; i++){ const k = ck.due[i] ? (ser[i] <= d.ready_line ? 'w' : 'd') : null;
        if(!run || run[1] !== k){ if(run && run[1]) flush(run[0], i, run[1]); run = [i, k]; } }
      if(run && run[1]) flush(run[0], n - 1, run[1]);
      ck.t1.forEach(h => { const x = X0 + (h - d.start_h) / (d.end_h - d.start_h) * (X1 - X0); s += '<path d="M'+(x-3)+' '+(y0-1)+' L'+(x+3)+' '+(y0-1)+' L'+x+' '+(y0+4)+' Z" fill="#e6b877"/>'; }); }
    if(g !== 'systemic') s += '<line x1="'+X0+'" y1="'+yl(y0, d.ready_line)+'" x2="'+X1+'" y2="'+yl(y0, d.ready_line)+'" stroke="#3f4651" stroke-dasharray="2 3"/>';
    let past = 'M'+X0+' '+yb, fut = 'M'+xs(nowI)+' '+yl(y0, ser[nowI]);
    for(let i = 0; i <= nowI; i++) past += ' L'+xs(i).toFixed(1)+' '+yl(y0, ser[i]).toFixed(1);
    past += ' L'+xs(nowI)+' '+yb+' Z';
    for(let i = nowI; i < n; i++) fut += ' L'+xs(i).toFixed(1)+' '+yl(y0, ser[i]).toFixed(1);
    s += '<path d="'+past+'" fill="'+c+'" fill-opacity=".32" stroke="'+c+'" stroke-width="1.3" stroke-linejoin="round"/><path d="'+fut+'" fill="none" stroke="'+c+'" stroke-width="1.3" stroke-dasharray="3 3" opacity=".8"/>';
    const cur = g === 'systemic' ? F.systemic : F.groups[g].load, ok = g === 'systemic' ? cur < 50 : F.groups[g].ready;
    s += '<text x="0" y="'+(y0+12)+'" class="cy-svgm" font-size="8" letter-spacing="1" fill="'+c+'">'+(g === 'shoulders' ? 'SHLDR' : g === 'systemic' ? 'BODY' : g.toUpperCase())+'</text>'
      + '<text x="0" y="'+(y0+26)+'" class="cy-svgs" font-size="12.5" font-weight="600" fill="'+(ok?'#7fb069':'#f0b45f')+'">'+Math.round(cur)+'</text>'
      + (ck ? '<text x="0" y="'+(y0+37)+'" class="cy-svgm" font-size="7.5" fill="#6b7480">'+fmtH(p.clock.hours[g])+'</text>' : ''); });
  const xn = xs(nowI); s += '<line x1="'+xn+'" y1="'+(Y0-8)+'" x2="'+xn+'" y2="'+(Y0 + G.length*(LH+GAP) - GAP)+'" stroke="#edf0f3"/><text x="'+xn+'" y="'+(Y0-10)+'" text-anchor="middle" class="cy-svgm" font-size="7.5" letter-spacing="1" fill="#edf0f3">NOW</text></svg>';
  const R = p.recommend, rows = (R.ranked || []).map((g, i) => '<tr class="'+(i < 2 ? 'top' : '')+'"><td><span style="color:'+col(g)+'">'+(i+1)+' '+LBL[g]+'</span></td><td>'+fmtH(p.clock.hours[g])+'</td><td>×'+(R.overdue[g] || 0).toFixed(2)+'</td><td>'+F.groups[g].fresh.toFixed(2)+'²</td><td>'+(R.score[g] || 0).toFixed(2)+'</td><td>'+((R.strict || []).indexOf(g) + 1)+'</td></tr>').join('');
  const learned = ['chest','back','legs','shoulders','arms','core'].filter(g => Math.abs(F.groups[g].factor - 1) > .001)
    .map(g => '<span style="color:'+col(g)+'">'+LBL[g]+'</span> '+Math.round(F.groups[g].recovery_h)+' h ('+(F.groups[g].factor > 1 ? '+' : '')+Math.round((F.groups[g].factor - 1) * 100)+'%)');
  const spikes = ['chest','back','legs','shoulders','arms','core'].filter(g => F.groups[g].spike)
    .map(g => '<span style="color:'+col(g)+'">'+LBL[g]+'</span> '+(F.groups[g].ratio ? F.groups[g].ratio.toFixed(1)+'×' : 'new')+' its usual week');
  return s + '<div class="cy-fzleg"><span><svg width="10" height="7"><path d="M0 0 L10 0 L5 7 Z" fill="#e6b877"/></svg>T1 set</span><span><svg width="18" height="6"><line x1="0" y1="3" x2="18" y2="3" stroke="#3f4651" stroke-dasharray="2 3"/></svg>ready · 35</span>'
    + '<span><svg width="16" height="8"><rect width="16" height="8" fill="rgba(201,112,100,.25)"/></svg>due, loaded</span><span><svg width="16" height="8"><rect width="16" height="8" fill="rgba(230,184,119,.3)"/></svg>due + ready</span><span><svg width="16" height="6"><line x1="0" y1="3" x2="16" y2="3" stroke="#b9a3d6" stroke-width="2"/></svg>body (heavy compounds)</span></div>'
    + '<table class="cy-fzt"><tr><th>RANK</th><th>SINCE T1</th><th>OVERDUE</th><th>FRESH²</th><th>SCORE</th><th>CLOCK #</th></tr>'+rows+'</table>'
    + '<div class="cy-fzn">Score = overdue (hours ÷ '+((p.clock && p.clock.threshold_h) || 48)+', capped at 3) × freshness². Freshness also drops a little with whole-body load ('+Math.round(F.systemic)+' now). Close scores go to whoever has waited longest.</div>'
    + (spikes.length ? '<div class="cy-fzn sp"><b>↑ Big week:</b> '+spikes.join(' · ')+'. Direct work in the last 7 days against your 4-week average. Worth easing in.</div>' : '')
    + (learned.length ? '<div class="cy-fzn"><b>Learned recovery:</b> '+learned.join(' · ')+'. From check-ins and how your T1s went.</div>' : '');
}
function fzSession(p){       // receipt strip: what this session added
  const F = p && p.fatigue; if(!F) return '';
  const gs = ['chest','back','legs','shoulders','arms','core'].filter(g => F.groups[g].session >= .5);
  if(!gs.length) return '';
  return '<div class="cy-fzr"><div class="cy-fzr-k">LOAD THIS SESSION</div>' + gs.map(g => { const f = F.groups[g], b0 = Math.max(0, f.load - f.session);
    return '<div class="cy-fzr-r" style="--g:'+col(g)+'"><span>'+LBL[g]+'</span><div class="cy-fzb big"><u style="width:'+Math.min(100,b0).toFixed(1)+'%"></u><i style="left:'+Math.min(100,b0).toFixed(1)+'%;width:'+Math.min(100-b0, f.session).toFixed(1)+'%"></i><s style="left:'+F.ready_line+'%"></s></div><em>+'+Math.round(f.session)+'</em></div>'; }).join('')
    + (F.systemic_session >= .5 ? '<div class="cy-fzr-r" style="--g:#b9a3d6"><span>Body</span><div class="cy-fzb big"><i style="width:'+Math.min(100, F.systemic).toFixed(1)+'%"></i></div><em>+'+Math.round(F.systemic_session)+'</em></div>' : '') + '</div>'; }
function fzReadyAgain(p){     // finish screen
  const F = p && p.fatigue; if(!F) return '';
  const gs = ['chest','back','legs','shoulders','arms','core'].filter(g => !F.groups[g].ready).sort((a, b) => F.groups[a].ready_in_h - F.groups[b].ready_in_h);
  if(!gs.length) return '';
  return '<div class="cy-dk-list cy-fzra"><div class="cy-dk-k">READY AGAIN</div>' + gs.map(g => '<div class="r" style="--g:'+col(g)+'"><i></i>'+LBL[g]+'<span>'+E(fzWhen(F.groups[g].ready_at))+'</span></div>').join('') + '</div>'; }

// ── Rung track (tally) ──────────────────────────────────────────────────────
function tally(n, from, idx, T){
  // T-1 upright strokes, then the strike that masters the rung (D40: T1 = 3, others 5).
  T = T || 5; const up = T - 1, x0 = 10 - (up - 1) * 2;
  let s = '<svg viewBox="0 0 20 14">';
  const d = k => (idx * 60 + (k - from) * 120) + 'ms';
  for(let k = 0; k < Math.min(n, up); k++){ const nw = k >= from;
    s += '<line pathLength="1" class="'+(nw?'cy-tk-new':'')+'" style="--d:'+(nw?d(k):'0ms')+'" x1="'+(x0+k*4)+'" y1="2.5" x2="'+(x0+k*4)+'" y2="11.5"/>'; }
  if(n >= T){ const nw = from < T; s += '<line pathLength="1" class="'+(nw?'cy-tk-new':'')+'" style="--d:'+(nw?d(up):'0ms')+'" x1="'+(x0-2.5)+'" y1="7" x2="'+(x0+(up-1)*4+2.5)+'" y2="7"/>'; }
  return s + '</svg>';
}
/* track: {rungs[], before[], after[], weight, mastery, next_weights[]}; o: {mini, animFrom, labels, clinch, head, id} */
function rungTrack(t, o){
  o = o || {}; const T = t.mastery || 5, after = t.after, from = o.animFrom || after;
  let hi = -1; after.forEach((v, i) => { if(v > 0) hi = i; });
  const cells = t.rungs.map((lab, i) => { const n = Math.min(after[i], T), f = Math.min(from[i], T), m = n >= T, newM = m && f < T;
    const one = !m && after[i] === T - 1 ? ' cy-one' : '', cl = o.clinch && o.clinch.includes(i) ? ' cy-clinch' : '';
    return '<div class="cy-rc'+(o.mini?' mini':'')+(i>hi&&!n?' out':'')+(m?' m':'')+(newM?' m-new':'')+one+cl+'" data-i="'+i+'" style="--d2:'+(i*60+(T-1-Math.max(f,0))*120+340)+'ms" title="'+lab+' · '+after[i]+' pass'+(after[i]===1?'':'es')+'">'+tally(n, f, i, T)+'</div>'; }).join('');
  const allM = after.every(v => v >= T), gained = after.reduce((a, v, i) => a + v - (t.before[i] || 0), 0);
  const wl = t.weight == null ? '—' : (t.weight > 0 ? (t.weight % 1 ? t.weight : t.weight | 0) + ' kg' : 'BW');
  const nx = (t.next_weights && t.next_weights[0] != null) ? '→ ' + t.next_weights[0] : '→';
  const lowM = after.findIndex(v => v < T);
  const cap = hi < 0 ? 'First pass at <em>'+t.rungs[0]+'</em> starts the track'
    : allM ? 'Weight <em>mastered</em>'
    : 'Here <em>'+t.rungs[hi]+'</em>'+(hi < t.rungs.length-1 && !o.mini ? ' · next <em>'+t.rungs[hi+1]+'</em>' : '')+(lowM>=0?' · master <em>'+t.rungs[lowM]+'</em> in '+(T-after[lowM]):'');
  const ghost = '<span class="cy-chip" style="visibility:hidden">'+wl+'</span>';
  return '<div class="cy-rt"'+(o.id?' id="'+o.id+'"':'')+'>'
    + (o.head ? '<div class="cy-rt-h"><span>'+o.head+'</span><span class="cy-pts">'+(gained>0?'+'+gained+' pass'+(gained>1?'es':''):'')+'</span></div>' : '')
    + '<div class="cy-rt-row"><span class="cy-chip">'+wl+'</span><div class="cy-cells">'+cells+'</div><span class="cy-chip nx'+(allM?' lit':'')+'">'+nx+'</span></div>'
    + '<div class="cy-rt-row cy-car-row">'+ghost+'<div class="cy-car">'+t.rungs.map((lab,i)=>'<span class="'+(i===hi?'h':'')+'">'+(i===hi?'▲':(o.labels?lab:''))+'</span>').join('')+'</div>'+ghost.replace(wl, nx)+'</div>'
    + (o.cap === false ? '' : '<div class="cy-rt-cap">'+cap+'</div>') + '</div>';
}
window.cyRungTrack = rungTrack;

// ── Twin Pillars (D60) ──────────────────────────────────────────────────────
// Three bands per pillar, each animating in its own direction; pillar 2 is the
// mirror image (logic/shared/ui-components.md § Twin Pillars):
//   inner   primer (a Fa Jin or a same-group T2/T3), 2 sections      ↺ (↻ on pillar 2)
//   middle  the T1's sets: hollow → outline (1) → filled (2) → n equal sections (3+)  ↻ (↺)
//   outer   gold pass halo, a tick per extra rung passed today        ↺ (↻)
const SUP = '#c9d1da';            // supporting-T2 tone: neutral, the groups own the colours
const ptA = (cx, cy, r, a) => [cx + Math.cos(a * Math.PI / 180) * r, cy + Math.sin(a * Math.PI / 180) * r];
function arcDir(cx, cy, r, a0, a1, ccw){           // drawn in the direction it animates
  const [x0, y0] = ptA(cx, cy, r, ccw ? a1 : a0), [x1, y1] = ptA(cx, cy, r, ccw ? a0 : a1), big = (a1 - a0) > 180 ? 1 : 0;
  return 'M'+x0.toFixed(2)+' '+y0.toFixed(2)+' A'+r+' '+r+' 0 '+big+' '+(ccw ? 0 : 1)+' '+x1.toFixed(2)+' '+y1.toFixed(2); }
function circDir(cx, cy, r, ccw){ const t = ptA(cx, cy, r, -90), b = ptA(cx, cy, r, 90), sw = ccw ? 0 : 1;
  return 'M'+t[0].toFixed(2)+' '+t[1].toFixed(2)+' A'+r+' '+r+' 0 1 '+sw+' '+b[0].toFixed(2)+' '+b[1].toFixed(2)+' A'+r+' '+r+' 0 1 '+sw+' '+t[0].toFixed(2)+' '+t[1].toFixed(2); }
// n equal sections from 12 o'clock, laid out in the band's direction
function sections(n, gap, ccw){ const span = 360 / n, out = [];
  for(let k = 0; k < n; k++){ let a0 = -90 + k * span + gap / 2, a1 = -90 + (k + 1) * span - gap / 2;
    if(ccw){ const m0 = -180 - a1, m1 = -180 - a0; a0 = m0; a1 = m1; } out.push([a0, a1]); }
  return out; }
// Rungs passed today on this slot's lift (the halo's ticks); 0 = no pass yet.
function passN(sl){
  if(!sl.passed) return 0;
  const t = sl.track; if(!t || !t.after) return 1;
  return Math.max(1, t.after.reduce((a, v, k) => a + Math.max(0, v - ((t.before || [])[k] || 0)), 0));
}
const DRAW = (dur, dl) => ' class="cy-draw" style="--dur:'+dur+'s'+(dl ? ';--dl:'+dl+'s' : '')+'"';
function ring(slot, fj, prev, anim, i){
  const flip = i === 1, dIn = !flip, dMid = flip, dOut = !flip;
  const c = col(slot.group), n = slot.sets || 0, pv = prev.n, R = 44, BW = 11, pn = passN(slot);
  let s = '<svg class="cy-ring'+(anim.on ? ' cy-breath' : '')+(anim.sync ? ' cy-sync' : '')+'" viewBox="0 0 128 128" onclick="cyOpenSlot('+i+')">';
  // inner: the primer
  if(fj.na) s += '<circle cx="64" cy="64" r="30" stroke="#2a313a" stroke-width="2" stroke-dasharray="2 3" fill="none"/>';
  else { const fs = Math.min(fj.sets, 2), pc = fj.kind === 'warmup' ? '#c99a6a' : '#d48a3a';
    s += '<g>'+sections(2, 14, dIn).map(([a0, a1], k) => { const f = k < fs, nw = f && k >= prev.fj;
      return '<path d="'+arcDir(64, 64, 30, a0, a1, dIn)+'" pathLength="1" fill="none" stroke="'+(f ? pc : (fj.skipped ? '#24272c' : '#2a221a'))+'" stroke-width="4" stroke-linecap="round"'+(nw ? DRAW(.55) : '')+'/>'; }).join('')+'</g>'; }
  // middle: the T1's sets
  const mid = [];
  if(n === 0){
    [R - BW / 2, R + BW / 2].forEach(r => mid.push('<circle cx="64" cy="64" r="'+r+'" fill="none" stroke="#3f4651" stroke-width="1.2" stroke-dasharray="3 3"/>'));
  } else if(n === 1){ const nw = pv < 1;
    mid.push('<circle cx="64" cy="64" r="'+R+'" fill="none" stroke="#1a1d21" stroke-width="'+BW+'"/>');
    [R - BW / 2, R + BW / 2].forEach((r, k) => mid.push('<path d="'+circDir(64, 64, r, dMid)+'" pathLength="1" fill="none" stroke="'+c+'" stroke-width="1.8"'+(nw ? DRAW(.9, k * .08) : '')+'/>'));
  } else if(n === 2){ const nw = pv < 2;
    if(nw && pv === 1) [R - BW / 2, R + BW / 2].forEach(r => mid.push('<circle cx="64" cy="64" r="'+r+'" fill="none" stroke="'+c+'" stroke-width="1.8" class="cy-fadeout"/>'));
    mid.push('<path d="'+circDir(64, 64, R, dMid)+'" pathLength="1" fill="none" stroke="'+c+'" stroke-width="'+BW+'"'+(nw ? DRAW(.8) : '')+'/>');
  } else { const nw = pv < n && pv > 0;
    if(nw) mid.push(pv === 1 ? '' : pv === 2 ? '<path d="'+circDir(64, 64, R, dMid)+'" fill="none" stroke="'+c+'" stroke-width="'+BW+'" class="cy-fadeout"/>'
      : sections(pv, 6, dMid).map(([a0, a1]) => '<path d="'+arcDir(64, 64, R, a0, a1, dMid)+'" fill="none" stroke="'+c+'" stroke-width="'+BW+'" class="cy-fadeout"/>').join(''));
    sections(n, 6, dMid).forEach(([a0, a1], k) => { const last = k === n - 1;
      mid.push('<path d="'+arcDir(64, 64, R, a0, a1, dMid)+'" pathLength="1" fill="none" stroke="'+c+'" stroke-width="'+BW+'"'
        + (pv < n ? (last ? DRAW(.5, nw ? .35 : 0) : (nw ? ' class="cy-fadein"' : '')) : '')+'/>'); });
  }
  s += '<g class="'+(n >= 3 && pv < n && pv > 0 ? 'cy-pulse' : '')+'">'+mid.join('')+'</g>';
  // outer: the pass halo (the bonus)
  if(pn > 0){ const nw = prev.pass < 1;
    s += '<path d="'+circDir(64, 64, 58, dOut)+'" pathLength="1" fill="none" stroke="'+GOLD+'" stroke-width="2.2" opacity=".9"'+(nw ? DRAW(1) : '')+'/>';
    for(let k = 1; k < pn; k++){ const a = -90 + (dOut ? -1 : 1) * k * 22, p0 = ptA(64, 64, 55, a), p1 = ptA(64, 64, 61.5, a), tn = k >= prev.pass;
      s += '<line x1="'+p0[0].toFixed(2)+'" y1="'+p0[1].toFixed(2)+'" x2="'+p1[0].toFixed(2)+'" y2="'+p1[1].toFixed(2)+'" stroke="'+GOLD_HI+'" stroke-width="2.2" stroke-linecap="round"'+(tn && !nw ? ' class="cy-fadein"' : '')+'/>'; }
  } else s += '<circle cx="64" cy="64" r="58" fill="none" stroke="#17191c" stroke-width="2"/>';
  if(anim.shock) s += '<circle class="cy-shock" cx="64" cy="64" r="44"/>';
  // centre
  s += '<text x="64" y="57" text-anchor="middle" class="cy-svgm" font-size="7.5" letter-spacing="1" fill="'+c+'">'+(LBL[slot.group] || 'T1').toUpperCase()+'</text>';
  s += n ? '<text x="64" y="72" text-anchor="middle" class="cy-svgs" font-size="15" font-weight="700" fill="#edf0f3">'+n+'<tspan font-size="8.5" font-weight="500" fill="#8b93a0"> set'+(n > 1 ? 's' : '')+'</tspan></text>'
         : '<text x="64" y="71" text-anchor="middle" class="cy-svgm" font-size="8" fill="#6b7480">T1 #'+(i + 1)+'</text>';
  const nm = String(slot.name || 'pick a lift');
  s += pn ? '<text x="64" y="83" text-anchor="middle" class="cy-svgm" font-size="7" fill="'+GOLD+'">★ '+E(slot.best || '')+'</text>'
          : '<text x="64" y="83" text-anchor="middle" class="cy-svgs" font-size="6.8" fill="'+(n ? '#8b93a0' : '#6b7480')+'" font-style="'+(n ? 'normal' : 'italic')+'">'+E(nm.length > 18 ? nm.slice(0, 17)+'…' : nm)+'</text>';
  return s + '</svg>';
}
const both = p => p.slots[0].sets > 0 && p.slots[1].sets > 0;
function snap(p){
  return { n: p.slots.map(s => s.sets || 0), pass: p.slots.map(passN), fj: p.fajin.map(f => Math.min(f.sets, 2)),
           t2: p.t2.n || 0, ready: p.gate.ready, unl: both(p),
           goals: Object.fromEntries(Object.keys(p.goals).map(k => [k, p.goals[k].ok])), warm: p.warm.sets };
}
function renderPillars(){
  const host = document.getElementById('pillars-root'); if(!host) return;
  const p = P();
  const show = p && (typeof VIEW === 'undefined' || VIEW === 'card') && (LIVE.sets.length || p.has_plan);
  host.classList.toggle('hidden', !show);
  if(!show){ CY.prev = p ? snap(p) : null; CY.pillSig = null; return; }
  const day = (window.curDayIso ? curDayIso() : '');
  if(CY.dayKey !== day){ CY.dayKey = day; CY.prev = null; CY.pillSig = null; }
  const now = snap(p), last = LIVE.sets[LIVE.sets.length - 1];
  // Same state as on screen → leave the DOM alone, so a re-render (a prefill
  // landing, a sync) never cuts an animation short or redraws differently.
  const sig = JSON.stringify([now, p.active, p.slots.map(s => [s.group, s.name, s.best]), p.fajin.map(f => [f.name, f.na, f.skipped, f.kind]),
    last && last.muscle_group, p.t2.planned, (p.flow || {}).phase2]);
  if(sig === CY.pillSig && host.innerHTML) return;
  CY.pillSig = sig;
  const silent = ((typeof STAGE_SILENT !== 'undefined') && STAGE_SILENT === true) || !CY.prev;
  const pv = silent ? now : CY.prev;
  const rings = [0, 1].map(i => {
    const sl = p.slots[i], fj = p.fajin[i];
    const on = p.active === (i ? 't1b' : 't1a') || p.active === (i ? 'fj2' : 'fj1');
    const anim = silent ? {on} : { on, shock: now.pass[i] > 0 && pv.pass[i] === 0, sync: now.ready && !pv.ready };
    const prev = {fj: pv.fj[i], n: pv.n[i], pass: pv.pass[i]};
    const L = fj.kind === 'warmup' ? 'WU' : 'FJ';
    const fjChip = fj.na ? '<span class="cy-fjc na">no primer</span>'
      : fj.done ? '<span class="cy-fjc ok" onclick="cyOpenFj('+i+')">'+L+' ✓</span>'
      : fj.skipped ? '<span class="cy-fjc sk" onclick="cySkipFj('+i+',false)">'+L+' skipped</span>'
      : '<span class="cy-fjc" onclick="cyOpenFj('+i+')">'+L+' '+fj.sets+'/2</span><span class="cy-fjc x" onclick="cySkipFj('+i+',true)">skip</span>';
    return '<div class="cy-pillar" data-i="'+i+'">'+ring(sl, fj, prev, anim, i)+'<div class="cy-fjrow">'+fjChip+'</div></div>';
  }).join('');
  const wn = Math.max(0, p.warm.sets - p.fajin.reduce((a, f) => a + (f.kind === 'warmup' ? f.sets : 0), 0));   // primer sets show on the inner ring
  const w = Object.assign({}, p.warm, {sets: wn, provisional: p.warm.provisional && wn > 0, done: p.warm.done && wn > 0});
  host.innerHTML = '<div class="cy-tw"><div class="cy-tw-row">'
    + '<div class="cy-side'+(p.active==='warm'?' on':'')+'" onclick="openPicker()">WARM<div class="cy-pp">'+[0,1].map(k=>'<i class="'+(k<w.sets?'f':'')+'"></i>').join('')+'</div>'+(w.done?'✓':(w.provisional?'?':''))+'</div>'
    + rings
    + '<div class="cy-side cy-triw">'+goalTriangle(p, now, pv, silent)+'</div></div></div>';
  // L2/L3 extras (motion § 2): embers, haptics
  if(!silent){
    [0,1].forEach(i => { const r = host.querySelector('.cy-pillar[data-i="'+i+'"] .cy-ring');
      if(now.n[i] > pv.n[i]) buzz(now.n[i] === 1 ? [10, 30, 14] : 12);
      if(now.pass[i] > pv.pass[i]){ embers(r, null, pv.pass[i] ? 10 : 18, 400); buzz([12,40,18]); } });
    if(now.ready && !pv.ready){ buzz([10,30,10,30,24]); embers(host.querySelector('.cy-tri-c'), null, 18, 650);
      host.querySelectorAll('.cy-ring').forEach(r => embers(r, host.querySelector('.cy-tri'), 6, 200)); }
    Object.keys(now.goals).forEach(k => { if(now.goals[k] && !pv.goals[k]) embers(host.querySelector('[data-goal="'+k+'"]'), null, 10, 200); });
    if(now.unl && !pv.unl){ buzz([8, 24, 8]); embers(host.querySelector('.cy-tri'), null, 10, 650); }
  }
  CY.prev = now;
}
window.cyRenderPillars = renderPillars;
// Standing goals as a triangle (D52, D60). Corners SH / AR / CO: dim until both
// T1 groups have a set, then they glow; met at 3 sets of one T2/T3 (SH through
// a shoulders T1). The centre is the supporting T2: nested triangles that fill
// from the light outer edge inward, the solid innermost one on the 3rd set;
// a 4th or 5th set re-splits it into 4 or 5 levels. The day's goal (a T1 set
// in both groups + the supporting T2) traces the outline gold.
function goalTriangle(p, now, pv, silent){
  const w = 58, h = w * 0.866, P0 = {t: [w/2, 2], l: [2, h], r: [w-2, h]}, m = (a, b) => [(a[0]+b[0])/2, (a[1]+b[1])/2];
  const mL = m(P0.t, P0.l), mR = m(P0.t, P0.r), mB = m(P0.l, P0.r), poly = pts => 'M'+pts.map(q => q[0].toFixed(1)+' '+q[1].toFixed(1)).join(' L')+' Z';
  const unlocked = now.unl, corner = {sh: [P0.t, mL, mR], ar: [mL, P0.l, mB], co: [mR, mB, P0.r]};
  let s = '<svg class="cy-tri" viewBox="-3 -4 '+(w+6)+' '+(h+18)+'" width="'+(w+6)+'" height="'+(h+18)+'">';
  Object.keys(corner).forEach(k => { const gl = p.goals[k], met = gl.ok, c = corner[k], cl = col(PART[k]), open = unlocked && !met;
    const cx = (c[0][0]+c[1][0]+c[2][0])/3, cy = (c[0][1]+c[1][1]+c[2][1])/3, just = !silent && met && !pv.goals[k];
    s += '<g class="cy-tri-k'+(open ? ' open' : '')+(just ? ' cy-pop' : '')+'" data-goal="'+k+'" onclick="cyGoalOpen(\''+k+'\')">'
      + '<path d="'+poly(c)+'" fill="'+(met ? cl : (open ? 'rgba(230,184,119,.08)' : '#111316'))+'" fill-opacity="'+(met ? .85 : 1)+'" stroke="'+(met ? cl : (open ? '#e6b877' : '#2a313a'))+'" stroke-width="'+(open ? 1.6 : 1)+'" stroke-linejoin="round"'+(open ? ' class="cy-tri-glow"' : '')+'/>'
      + '<text x="'+cx.toFixed(1)+'" y="'+(cy+2.8).toFixed(1)+'" text-anchor="middle" class="cy-svgm" font-size="7" font-weight="600" fill="'+(met ? '#0d0e10' : (open ? '#e6b877' : '#3f4651'))+'">'+(met ? '✓' : PLBL[k])+'</text></g>'; });
  // centre: the supporting T2
  const C = [mL, mR, mB], n = now.t2, Lv = Math.max(3, n), ready = now.ready, lit = !silent && ready && !pv.ready;
  const cen = [(C[0][0]+C[1][0]+C[2][0])/3, (C[0][1]+C[1][1]+C[2][1])/3], sc = (q, f) => [cen[0]+(q[0]-cen[0])*f, cen[1]+(q[1]-cen[1])*f];
  const grow = !silent && n > pv.t2, resplit = grow && n > 3;
  s += '<g class="cy-tri-c'+(unlocked ? ' open' : '')+'" onclick="cyTriCentre()"><path d="'+poly(C)+'" fill="#0a0b0d" stroke="'+(n ? SUP : '#2a313a')+'" stroke-linejoin="round"/>';
  for(let k = 0; k < Lv; k++){ const f = .9 * (Lv - k) / Lv, on = k < n, isNew = grow && k === n - 1, inner = k === Lv - 1;
    const op = ready ? .35 + .65 * (k + 1) / Lv : .2 + .8 * (k + 1) / Lv;
    if(on) s += '<path d="'+poly(C.map(x => sc(x, f)))+'" fill="'+(ready ? GOLD : SUP)+'" fill-opacity="'+(inner ? 1 : op).toFixed(2)+'" stroke="'+(ready ? GOLD_HI : SUP)+'" stroke-width=".6" stroke-linejoin="round"'
      + (isNew ? ' class="cy-tc-pop"' : (lit && inner ? ' class="cy-tc-lit"' : (resplit ? ' class="cy-fadein"' : '')))+'/>';
    else s += '<path d="'+poly(C.map(x => sc(x, f)))+'" fill="none" stroke="'+(unlocked ? '#4a4030' : '#2a313a')+'" stroke-width=".5" stroke-dasharray="1.5 1.5"/>'; }
  s += '</g>';
  if(ready) s += '<path pathLength="1" d="'+poly([P0.t, P0.l, P0.r])+'" fill="none" stroke="#e6b877" stroke-width="1.6" stroke-linejoin="round"'+(lit ? DRAW(1.1, .2) : '')+'/>';
  const lab = ready ? 'GOAL ✓' : unlocked ? 'T2 · '+Math.min(n, SUPPORT_SETS)+'/'+SUPPORT_SETS : 'T1 · T1 · T2';
  s += '<text x="'+(w/2)+'" y="'+(h+12)+'" text-anchor="middle" class="cy-svgm" font-size="6" letter-spacing="1" fill="'+(unlocked || ready ? '#e6b877' : '#6b7480')+'">'+lab+'</text>';
  return s + '</svg>';
}
const SUPPORT_SETS = (window.CFG && window.CFG['cycle.support_sets']) || 3;     // D60, mirrors cycle.SUPPORT_SETS · STRETCH-B2
// D64, mirrors cycle.enough: SUPPORT_SETS sets of it, or two that bank a rung.
function enoughFor(id, ss){
  if(ss.length >= SUPPORT_SETS) return true;
  if(ss.length !== 2) return false;
  const e = EX_BY_ID[id] || {}, bd = bestDay(e.tier || 2, e.tracking_type || 'weight_reps', ss, e.schemes);
  return !!(bd && bd.hi >= 0);
}
window.cyOpenSlot = i => { const p = P(); const id = p && p.slots[i].exercise_id; if(id && EX_BY_ID[id]) openExercise(id); else openPicker(); };
window.cyOpenFj = i => { const p = P(); const id = p && p.fajin[i].exercise_id; if(id && EX_BY_ID[id]) openExercise(id); };
// Queued like a set (offline-safe): applied here at once, synced in order.
window.cySkipFj = (i, skip) => { const key = i ? 'fj2' : 'fj1';
  obQueue('fajin', '/api/gym/fajin/skip', dateBody({key, skip}), 'fajin|' + curDayIso() + '|' + key); buzz(8); renderAll(); };

// Sets still in the outbox count on the pillars too (the server re-checks on sync).
// Same rules as cycle.classify for the pending ones: slots by group, a planned
// T2/T3 primer before its group's T1 is a warm-up, 3 sets for T2 and goals.
window.cyLocalPending = () => {
  const p = P(), sets = (typeof LIVE !== 'undefined' && LIVE.sets) || []; if(!p || !sets.some(s => s.pending)) return;
  const G = p.slots.map(s => s.group), prim = {}, STAND = {shoulders: 'sh', arms: 'ar', core: 'co'};
  Object.entries((p.plan && p.plan.fj) || {}).forEach(([g, id]) => { prim[id] = g; });
  const seenT1 = new Set();
  sets.forEach(s => { const g = s.muscle_group;
    if(s.pending && s.tier === 1) s.phase = G[1] === g ? 't1b' : G[0] === g ? 't1a' : (p.slots[0].sets && !p.slots[1].sets ? 't1b' : 't1a');
    else if(s.pending && (s.tier === 2 || s.tier === 3)){
      s.phase = !seenT1.size || (prim[s.exercise_id] === g && !seenT1.has(g)) ? 'warm'
        : (['chest', 'back', 'legs'].includes(g) || G.includes(g)) ? 't2' : STAND[g] ? 'goal:' + STAND[g] : null; }
    if(s.tier === 1 && s.phase !== 'warm') seenT1.add(g); });
  p.slots.forEach((sl, i) => { const key = i ? 't1b' : 't1a', mine = sets.filter(s => s.tier === 1 && s.phase === key);
    if(!mine.some(s => s.pending)) return;
    const sc = exSc(mine[0].exercise_id), bd = bestDay(1, 'weight_reps', mine, sc); sl.sets = mine.length; sl.planned = false; sl.done = true;
    if(bd){ sl.q = Math.min(bd.q, 3); if(bd.hi >= 0){ sl.passed = true; sl.best = rlab(rungs(1, 'weight_reps', sc)[bd.hi]); } } });
  p.fajin.forEach(f => { const n = sets.filter(s => (s.tier === 4 && s.muscle_group === f.group) || (s.exercise_id === f.exercise_id && s.phase === 'warm')).length;
    if(n > f.sets){ f.sets = n; f.done = n >= 2; f.na = false; } });
  const grp = pred => { const o = {}; sets.forEach(s => { if(pred(s)) (o[s.exercise_id] = o[s.exercise_id] || []).push(s); }); return o; };
  const t2g = grp(s => s.phase === 't2'), pl = (p.plan && p.plan.p2) || {};
  const pick = o => { const ids = Object.keys(o).map(Number); if(!ids.length) return null;
    return ids.find(id => id === pl.t2 && enoughFor(id, o[id])) || ids.sort((a, b) => o[b].length - o[a].length)[0]; };
  const t2id = pick(t2g);
  if(t2id && t2g[t2id].length >= (p.t2.n || 0)){ p.t2.n = t2g[t2id].length; p.t2.done = enoughFor(t2id, t2g[t2id]);
    p.t2.what = Object.assign({}, p.t2.what || {}, {exercise_id: t2id, name: (EX_BY_ID[t2id] || {}).name, sets: t2g[t2id].length}); }
  ['sh', 'ar', 'co'].forEach(k => { const g = p.goals[k];
    if(g.via){ const sl = p.slots[+g.via.slice(-1) - 1]; g.n = sl.sets; g.ok = sl.sets > 0; return; }
    const o = grp(s => s.phase === 'goal:' + k), id = pick(o);
    if(id && o[id].length >= (g.n || 0)){ g.n = o[id].length; g.ok = enoughFor(id, o[id]); } });
  p.gate.missing = [['T1 #1', p.slots[0].done], ['T1 #2', p.slots[1].done], ['T2', p.t2.done]].filter(x => !x[1]).map(x => x[0]);
  p.gate.ready = !p.gate.missing.length;
  if(both(p)) p.stage = 'post';
};

// What a queued plan / skip / check-in looks like before the server confirms it.
window.cyLocalApply = item => {
  const p = P(); if(!p) return; const b = item.body || {};
  if(item.kind === 'plan'){
    const groups = (b.groups || []).slice(0, 2), lifts = b.lifts || {};
    p.plan = Object.assign({}, p.plan || {}, {groups, lifts, fj: b.fj || {}}); p.has_plan = true;
    if(Array.isArray(b.closed)){ p.plan.closed = b.closed.slice();
      p.slots.forEach((sl, i) => { sl.closed = b.closed.includes(i ? 't1b' : 't1a'); }); p.t2.closed = b.closed.includes('t2'); }
    if(b.p2){ p.plan.p2 = b.p2; p.t2.planned = b.p2.t2 || null; }
    p.flow = {closed: (p.plan.closed || []).slice(), p2: p.plan.p2 || {}, phase2: (p.plan.closed || []).includes('t1a') && (p.plan.closed || []).includes('t1b')};
    // A slot that already has sets keeps its group and lift (back to planning
    // can change the other one); every unstarted slot takes the plan now.
    if(p.slots.some(s => s.planned) && p.slots.every((s, i) => s.planned || s.group === groups[i])){
      p.groups = groups;
      groups.forEach((g, i) => { const sl = p.slots[i], fj = p.fajin[i], id = lifts[g] || (p.recommend.lifts || {})[g], fx = (p.recommend.fajin || {})[g];
        if(sl && sl.planned){ sl.group = g; sl.exercise_id = id; sl.name = id && EX_BY_ID[id] ? EX_BY_ID[id].name : sl.name; sl.track = CY.trackCache[id] || sl.track; }
        const pick = (b.fj || {})[g], px = pick && EX_BY_ID[pick];
        if(fj && !fj.sets){ fj.group = g; fj.exercise_id = px ? px.id : (fx ? fx.id : null); fj.name = px ? px.name : (fx ? fx.name : null); fj.na = !px && !fx; fj.chosen = !!px;
          fj.kind = px && (px.tier === 2 || px.tier === 3) ? 'warmup' : 'fajin';
          if(Array.isArray(b.skips)) fj.skipped = b.skips.includes('fj'+(i+1)); } });
    }
  } else if(item.kind === 'fajin'){
    const i = b.key === 'fj2' ? 1 : 0, f = p.fajin[i];
    if(f) f.skipped = !!b.skip && !f.sets;
    const sk = new Set((p.plan && p.plan.skips) || []); b.skip ? sk.add(b.key) : sk.delete(b.key);
    p.plan = Object.assign({}, p.plan || {}, {skips: [...sk]});
  } else if(item.kind === 'checkin'){
    const f = p.fatigue && p.fatigue.groups && p.fatigue.groups[b.group]; if(f) f.checkin = b.feel || null;
  }
};

// ── Plan skeleton (D51 · Concept A, Twin spines) ───────────────────────────
// Hollow nodes filled in order: T1 group → T1 lift → Fa Jin, and nothing else.
// Nodes carry no suggestions; the lists they open show the clock, load and the
// focus labels. After Start the same skeleton is the session hub (cyHub).
function skState(){
  // Left the edit screen without Save or Cancel (Change exercise, Cardio…): its
  // unsaved edits must not be what a later hub tap queues.
  if(CY.replan && VIEW !== 'plan'){ CY.replan = false; CY.sk = null; }
  if(!CY.sk){ const p = P(), pl = (p && p.plan) || {};
    CY.sk = { g: (pl.groups && pl.groups.length === 2) ? pl.groups.slice() : [null, null],
              lift: Object.assign({}, pl.lifts || {}), fj: Object.assign({}, pl.fj || {}), skips: new Set(pl.skips || []),
              closed: new Set(pl.closed || []), short: new Set(pl.short || []),
              p2: JSON.parse(JSON.stringify(pl.p2 || {})) }; }
  return CY.sk;
}
function pickState(){ return skState().g.filter(Boolean); }
function chosenLift(g){ return skState().lift[g] || null; }
function fjList(g){ return Object.values(EX_BY_ID).filter(e => e.tier === 4 && e.muscle_group === g).sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0) || String(a.name).localeCompare(b.name)); }
function t23(g){ const out = []; (BANK.find(b => b.key === g) || {functions: []}).functions.forEach(f => f.exercises.forEach(e => { if(e.tier === 2 || e.tier === 3) out.push(e); }));
  return out.sort((a, b) => (b.days_since == null ? 1e9 : b.days_since) - (a.days_since == null ? 1e9 : a.days_since)); }
// D42: stay on a T1 until it masters a rung, then move on.
function roleLabel(l, j){
  if(l.role === 'focus') return 'FOCUS · ';
  if(l.role === 'next') return 'NEXT UP · ';
  if(l.role === 'done') return 'MASTERED '+E((l.mastered || []).join(' · '))+' · ';
  return j === 0 ? 'LEAST RECENT · ' : '';
}
const ddmm = d => d ? String(d).slice(5).split('-').reverse().join('/') : 'never';

// Tracks for the picked (or likely) groups' T1 lifts: the phone's copy first
// (instant, works offline), then a fresh one. A failed fetch says so.
function prefetchTracks(retry){
  const p = P(); if(!p) return;
  const groups = pickState().length ? pickState() : (p.recommend.groups || []), ids = [];
  groups.forEach(g => { const ch = chosenLift(g); if(ch) ids.push(ch); (p.recommend.rotation[g] || []).slice(0, 5).forEach(l => ids.push(l.id)); });
  [...new Set(ids)].forEach(id => {
    if(!CY.trackCache[id]){ const kept = window.pfGet && pfGet(id); if(kept && kept.data.track){ CY.trackCache[id] = kept.data.track; CY.trackCache[id]._cached = kept.day; } }
    const fresh = CY.trackCache[id] && !CY.trackCache[id]._cached;
    if(fresh || CY.pending[id] || (CY.failed[id] && !retry)) return;
    CY.pending[id] = 1;
    apiGet(withDate('/api/gym/exercise/'+id+'/prefill'), {timeout: 8000}).then(r => { delete CY.pending[id];
      if(r.ok && r.data.ok){ CY.trackCache[id] = r.data.track; delete CY.failed[id]; if(window.pfPut) pfPut(id, r.data); }
      else CY.failed[id] = true;
      skSheetRefresh(); });
  });
}
window.cyPrefetchTracks = prefetchTracks;
function trackNote(id, t){
  if(t && t._cached) return '<div class="cy-rt-cap cy-offl">phone copy from '+E(ddmm(t._cached))+(CY.failed[id] ? ' · offline' : ' · refreshing')+'</div>';
  if(t) return '';
  return '<div class="cy-rt-cap">'+(CY.failed[id] ? 'No connection · the track appears once you are back online' : 'loading track…')+'</div>'; }

// ── node model ─────────────────────────────────────────────────────────────
// One column per T1 slot: {g, lift:{id,name,sub,prog}, fj:{state,name,sets}}.
function skCols(session){
  const p = P(), s = skState();
  return [0, 1].map(i => {
    if(session && p){ const sl = p.slots[i], f = p.fajin[i], g = sl.group;
      return { g, locked: sl.sets > 0,
        lift: { id: sl.exercise_id, name: sl.name, sub: sl.sets ? sl.sets+' set'+(sl.sets > 1 ? 's' : '')+(sl.passed ? ' · ★ '+(sl.best || 'pass') : '')+(sl.closed ? ' · ✓' : '') : 'tap to log',
                prog: Math.min(sl.sets || 0, 3), done: sl.sets > 0 },
        fj: { state: f.na ? (t23(g).length && !sl.sets ? 'hollow' : 'na') : f.skipped ? 'skip' : (f.sets || f.chosen) ? 'set' : 'hollow', name: f.name, id: f.exercise_id, sets: f.sets } }; }
    const g = s.g[i], lid = g && s.lift[g], ex = lid && EX_BY_ID[lid], rot = (g && p && p.recommend.rotation[g]) || [], r = rot.find(x => x.id === lid);
    const list = g ? fjList(g).concat(t23(g)) : [], fid = g && s.fj[g];
    const lk = replanLocks(i), sl = p && p.slots[i];
    return { g, locked: lk.t1, lockF: lk.fj,
      lift: { id: lid, name: ex ? ex.name : null, sub: lk.t1 ? (sl.sets ? sl.sets+' set'+(sl.sets > 1 ? 's' : '')+' logged · kept' : 'finished · kept')
        : r ? (r.role === 'focus' ? 'FOCUS · until a rung masters' : r.role === 'next' ? 'NEXT UP' : 'last '+ddmm(r.last_day)) : '' },
      // a kept T1's empty primer reads as passed by (as on the hub), never as the next node to fill
      fj: { state: !g ? 'off' : !list.length ? 'na' : (s.skips.has('fj'+(i+1)) || (lk.fj && !fid)) ? 'skip' : fid ? 'set' : 'hollow', name: fid && EX_BY_ID[fid] ? EX_BY_ID[fid].name : null, id: fid, sets: 0 } };
  });
}
function skNext(cols, session){
  if(session) return null;
  for(const i of [0, 1]) if(!cols[i].g) return 'g'+i;
  for(const i of [0, 1]) if(!cols[i].lift.id) return 'l'+i;
  for(const i of [0, 1]) if(cols[i].fj.state === 'hollow') return 'f'+i;
  return null;
}
const skShort = (n, k) => { n = String(n || '').replace('Fa Jin : ', ''); k = k || 17; return n.length > k ? n.slice(0, k - 1)+'…' : n; };
function skT(x, y, t, o){ o = o || {}; return '<text x="'+x+'" y="'+y+'" text-anchor="'+(o.a||'middle')+'" class="'+(o.mono?'cy-svgm':'cy-svgs')+'" font-size="'+(o.fs||10)+'"'+(o.fw?' font-weight="'+o.fw+'"':'')+(o.ls?' letter-spacing="'+o.ls+'"':'')+' fill="'+(o.c||'#edf0f3')+'">'+E(t)+'</text>'; }

function skSpines(session){
  const cols = skCols(session), nx = skNext(cols, session), W = 343, xs = [78, 265], Y = {g: 62, l: 156, f: 246}, just = CY.skJust; CY.skJust = null;
  const hollow = next => 'fill="none" stroke="'+(next ? '#e6b877' : '#3f4651')+'" stroke-width="1.4" stroke-dasharray="3 3"'+(next ? ' class="cy-sk-next"' : '');
  let s = '<svg class="cy-sk" viewBox="0 0 '+W+' 292" width="100%">'
    + '<path d="M171 14 L'+xs[0]+' '+(Y.g-30)+' M171 14 L'+xs[1]+' '+(Y.g-30)+'" stroke="#2a313a" stroke-width="1.2" fill="none"/>'
    + '<path d="M171 4 l8 5 v9 l-8 5 l-8 -5 v-9z" fill="#0e1013" stroke="#3f4651"/>';
  [['① T1 GROUP', Y.g], ['② T1 LIFT', Y.l], ['③ PRIMER', Y.f]].forEach(([t, y]) => { s += skT(171, y + 3, t, {mono: 1, fs: 7, ls: 1.2, c: '#6b7480'}); });
  cols.forEach((c, i) => { const x = xs[i], g = c.g, cl = g ? col(g) : '#6b7480', L = c.lift, F = c.fj;
    const edge = (y0, y1, ok) => '<line x1="'+x+'" y1="'+y0+'" x2="'+x+'" y2="'+y1+'" stroke="'+(ok ? cl : '#2a313a')+'" stroke-width="'+(ok ? 2 : 1.2)+'"'+(ok ? '' : ' stroke-dasharray="3 3"')+'/>';
    s += edge(Y.g + 30, Y.l - 22, g && L.id) + edge(Y.l + 22, Y.f - 20, L.id && F.state === 'set');
    // ① group
    const gTap = !c.locked;
    s += '<g class="cy-sk-n'+(just === 'g'+i ? ' cy-sk-fill' : '')+(gTap ? '' : ' na')+'"'+(gTap ? ' onclick="cySkTap(\'g'+i+'\')"' : '')+'>'
      + '<circle cx="'+x+'" cy="'+Y.g+'" r="30" '+(g ? 'fill="'+cl+'" fill-opacity=".14" stroke="'+cl+'" stroke-width="2"' : hollow(nx === 'g'+i))+'/>'
      + (g ? skT(x, Y.g - 2, LBL[g].toUpperCase(), {mono: 1, fs: 8.5, ls: 1.2, c: cl}) + skT(x, Y.g + 11, fmtH((P().clock.hours || {})[g])+' · T1 #'+(i+1), {mono: 1, fs: 7, c: '#8b93a0'})
           : skT(x, Y.g + 3, 'T1 #'+(i+1), {mono: 1, fs: 8, c: '#3f4651'}))
      + '<circle class="cy-sk-hit" cx="'+x+'" cy="'+Y.g+'" r="36"/></g>';
    // ② lift
    const lw = 124, lx = x - lw / 2, lTap = !!g && (session || !c.locked);
    s += '<g class="cy-sk-n'+(just === 'l'+i ? ' cy-sk-fill' : '')+(lTap ? '' : ' na')+'"'+(lTap ? ' onclick="cySkTap(\'l'+i+'\')"' : '')+'>'
      + '<rect x="'+lx+'" y="'+(Y.l-22)+'" width="'+lw+'" height="44" rx="9" '+(L.id ? 'fill="'+cl+'" fill-opacity=".14" stroke="'+cl+'" stroke-width="2"' : hollow(nx === 'l'+i))+'/>';
    if(L.id){ s += skT(x, Y.l - 3, skShort(L.name), {fs: 10.5, fw: 600}) + skT(x, Y.l + 11, L.sub, {mono: 1, fs: 7, c: L.done ? cl : '#8b93a0'});
      if(session) for(let k = 0; k < 3; k++) s += '<rect x="'+(lx+8+k*12)+'" y="'+(Y.l+16)+'" width="9" height="2.5" rx="1" fill="'+(k < L.prog ? cl : '#1f242b')+'"/>'; }
    else s += skT(x, Y.l + 3, g ? 'T1 lift' : '', {mono: 1, fs: 8, c: '#3f4651'});
    s += '<rect class="cy-sk-hit" x="'+(lx-4)+'" y="'+(Y.l-26)+'" width="'+(lw+8)+'" height="52"/></g>';
    // ③ Fa Jin (diamond)
    const st = F.state, fTap = g && L.id && st !== 'na' && st !== 'off' && (session || !c.lockF), d = 'M'+x+' '+(Y.f-20)+' L'+(x+20)+' '+Y.f+' L'+x+' '+(Y.f+20)+' L'+(x-20)+' '+Y.f+' Z';
    s += '<g class="cy-sk-n'+(just === 'f'+i ? ' cy-sk-fill' : '')+(fTap ? '' : ' na')+'"'+(fTap ? ' onclick="cySkTap(\'f'+i+'\')"' : '')+'>'
      + '<path d="'+d+'" '+(st === 'set' ? 'fill="#d48a3a" fill-opacity=".28" stroke="#d48a3a" stroke-width="2"'
          : st === 'skip' || st === 'na' ? 'fill="none" stroke="#2a313a" stroke-width="1.2" stroke-dasharray="2 3"' : (st === 'off' ? 'fill="none" stroke="#2a313a" stroke-width="1.2" stroke-dasharray="3 3"' : hollow(nx === 'f'+i)))+'/>';
    if(session && st === 'set') s += skT(x, Y.f + 3.5, Math.min(F.sets, 2)+'/2', {mono: 1, fs: 8, c: F.sets >= 2 ? '#d48a3a' : '#edf0f3'});
    s += skT(x, Y.f + 34, st === 'na' ? 'none in bank' : st === 'skip' ? 'skipped' : st === 'set' ? skShort(F.name) : (g && L.id ? 'Fa Jin / warm-up' : ''), {fs: 9, c: st === 'set' ? '#d48a3a' : '#6b7480'})
      + '<rect class="cy-sk-hit" x="'+(x-30)+'" y="'+(Y.f-24)+'" width="60" height="66"/></g>';
  });
  return s + '</svg>';
}

// ── sheets ─────────────────────────────────────────────────────────────────
let SKS = null;    // {kind, i} of the open skeleton sheet, for refreshes
function skSheetOpen(kind, i){
  SKS = {kind, i};
  let ov = document.getElementById('cy-sks');
  if(!ov){ ov = document.createElement('div'); ov.id = 'cy-sks'; ov.className = 'cy-fzs'; document.body.appendChild(ov); requestAnimationFrame(() => ov.classList.add('on')); }
  ov.innerHTML = '<div class="cy-fzs-bg" onclick="cySkClose()"></div><div class="cy-fzs-p">'+skSheetBody(kind, i)+'</div>';
  buzz(8);
}
function skSheetRefresh(){ if(!SKS) return; const ov = document.getElementById('cy-sks'), pn = ov && ov.querySelector('.cy-fzs-p'); if(pn){ const st = pn.scrollTop; pn.innerHTML = skSheetBody(SKS.kind, SKS.i); pn.scrollTop = st; } }
window.cySkClose = () => { SKS = null; const ov = document.getElementById('cy-sks'); if(!ov) return; ov.classList.remove('on'); setTimeout(() => ov.remove(), 260); };
function skHead(t, sub){ return '<div class="cy-fzs-grab"></div><div class="cy-fzs-h"><b>'+t+'</b><small class="cy-sks-sub">'+sub+'</small><button type="button" onclick="cySkClose()" aria-label="Close">✕</button></div>'; }
function skSheetBody(kind, i){
  const p = P(), s = skState(), g = s.g[i] || (p && p.slots[i] && p.slots[i].group);
  if(kind === 'g'){
    const H = p.clock.hours, FG = p.fatigue && p.fatigue.groups, other = s.g[1 - i], rank = p.clock.rank || [];
    const rows = GROUPS.map(x => { const taken = other === x, f = FG && FG[x];
      return '<div class="cy-sks-row'+(s.g[i] === x ? ' on' : '')+(taken ? ' off' : '')+'" style="--g:'+col(x)+'"'+(taken ? '' : ' onclick="cySkPick(\'g\','+i+',\''+x+'\')"')+'>'
        + '<i></i><div class="t"><b>'+LBL[x]+'</b>'+(f ? '<div class="cy-fzm">'+fzLine(f)+'</div>'+feelChips(x, f) : '')+'</div>'
        + '<span class="m">'+(taken ? 'in T1 #'+(2 - i) : '<b>'+fmtH(H[x])+'</b> since T1'+(rank.includes(x) ? '<br><em>REC</em>' : ''))+'</span></div>'; }).join('');
    const T = (p.clock && p.clock.threshold_h) || 48;
    return skHead('T1 group #'+(i+1), T+' H CLOCK · LOAD')
      + '<div class="cy-clockwrap">'+clock(H, {w: 210, threshold: T, rank, fz: p.fatigue, center: 'cyOpenLoad()'})+'</div>' + rows
      + '<div class="cy-fzn">REC = overdue on the clock <i>and</i> recovered. Tap the clock centre for the load detail. How each group feels today: sore or fresh shifts its recovery 15% for up to 3 days, normal says the model is right.</div>';
  }
  if(kind === 'l'){
    const rot = p.recommend.rotation[g] || [];
    return skHead(LBL[g]+' · T1 lift', 'STAY ON THE FOCUS UNTIL IT MASTERS A RUNG')
      + rot.map((l, j) => { const t = CY.trackCache[l.id];
        return '<div class="cy-sks-row lift'+(s.lift[g] === l.id ? ' on' : '')+'" style="--g:'+col(g)+'" onclick="cySkPick(\'l\','+i+','+l.id+')"><i></i><div class="t"><b>'+E(l.name)+'</b>'
          + '<div class="cy-sks-tr">'+(t && t.kind === 'ladder' ? rungTrack(t, {mini: true, cap: true}) + trackNote(l.id, t) : trackNote(l.id, t))+'</div></div>'
          + '<span class="m">'+roleLabel(l, j).replace(' · ', '')+'<br>'+ddmm(l.last_day)+'</span></div>'; }).join('');
  }
  if(kind === 'f'){
    const list = fjList(g), cur = s.fj[g] || (p.fajin[i] && p.fajin[i].chosen ? p.fajin[i].exercise_id : null);
    const prow = (e, c) => '<div class="cy-sks-row'+(cur === e.id ? ' on' : '')+'" style="--g:'+c+'" onclick="cySkPick(\'f\','+i+','+e.id+')"><i></i><div class="t"><b>'+E(String(e.name).replace('Fa Jin : ', ''))+'</b></div><span class="m">'+(e.tier === 4 ? '' : 'T'+e.tier+' · ')+(window.dayLabel ? E(dayLabel(e.days_since)) : '')+'</span></div>';
    const wu = t23(g);
    return skHead(LBL[g]+' · primer', 'PRIMES T1 #'+(i+1)+' · 2 SETS')
      + (list.length ? '<div class="cy-sks-sec">Fa Jin</div>' + list.map(e => prow(e, '#d48a3a')).join('') : '')
      + (wu.length ? '<div class="cy-sks-sec">Warm-up · same-group T2/T3</div>' + wu.map(e => prow(e, '#c99a6a')).join('') : '')
      + '<div class="cy-sks-row skip" onclick="cySkPick(\'f\','+i+',0)">NO PRIMER TODAY</div>';
  }
  if(kind === 't2'){
    const cur = s.p2.t2, gs = p.groups.concat(['chest', 'back', 'legs'].filter(x => !p.groups.includes(x)));
    const row = (e, x) => '<div class="cy-sks-row'+(cur === e.id ? ' on' : '')+'" style="--g:'+col(x)+'" onclick="cySkPick(\'t2\',0,'+e.id+')"><i></i><div class="t"><b>'+E(e.name)+'</b></div><span class="m">'+(window.dayLabel ? E(dayLabel(e.days_since)) : '')+'</span></div>';
    return skHead('Supporting T2', 'REQUIRED · '+SUPPORT_SETS+' SETS · COLDEST FIRST')
      + gs.map((x, j) => { const l = t23(x).filter(e => e.tier === 2); return l.length ? '<div class="cy-sks-sec">'+LBL[x]+(j < 2 ? ' · today\'s group' : '')+'</div>' + l.map(e => row(e, x)).join('') : ''; }).join('');
  }
  if(kind === 'pg'){
    const k = i, gg = PART[k], cur = (s.p2.goals || {})[k];
    return skHead('Standing goal · '+LBL[gg], 'BONUS · '+SUPPORT_SETS+' SETS OF A T2/T3 · COLDEST FIRST')
      + t23(gg).map(e => '<div class="cy-sks-row'+(cur === e.id ? ' on' : '')+'" style="--g:'+col(gg)+'" onclick="cySkPick(\'pg\',\''+k+'\','+e.id+')"><i></i><div class="t"><b>'+E(e.name)+'</b></div><span class="m">T'+e.tier+' · '+(window.dayLabel ? E(dayLabel(e.days_since)) : '')+'</span></div>').join('')
      + '<div class="cy-sks-row skip" onclick="cySkPick(\'pg\',\''+k+'\',0)">NOT TODAY</div>';
  }
  if(kind === 'goal'){
    const k = i, gg = PART[k], list = t23(gg);
    return skHead('Standing goal · '+LBL[gg], SUPPORT_SETS+' SETS OF ANY T2/T3 · COLDEST FIRST')
      + list.map(e => '<div class="cy-sks-row" style="--g:'+col(gg)+'" onclick="cySkGoal(\''+k+'\','+e.id+')"><i></i><div class="t"><b>'+E(e.name)+'</b></div><span class="m">'+(window.dayLabel ? E(dayLabel(e.days_since)) : '')+'</span></div>').join('');
  }
  return '';
}
window.cySkTap = id => {
  const kind = id[0], i = +id[1], session = VIEW === 'card', p = P();
  if(!session){ if(kind === 'l' && !skState().g[i]) return; if(kind === 'l') prefetchTracks(); return skSheetOpen(kind, i); }
  const sl = p.slots[i], f = p.fajin[i];
  if(kind === 'g'){ if(sl.sets > 0) return; CY.sk = null; skState(); return skSheetOpen('g', i); }
  if(kind === 'l'){ if(sl.exercise_id && EX_BY_ID[sl.exercise_id]) openExercise(sl.exercise_id); else { prefetchTracks(); skSheetOpen('l', i); } return; }
  if(f.na && (sl.sets || !t23(f.group).length)) return;
  if(f.na || f.skipped || (!f.sets && !f.chosen)) return skSheetOpen('f', i);
  if(f.exercise_id && EX_BY_ID[f.exercise_id]) openExercise(f.exercise_id);
};
function skQueuePlan(){
  const s = skState(), groups = s.g.slice(), lifts = {}, fj = {};
  groups.forEach(g => { if(s.lift[g]) lifts[g] = s.lift[g]; if(s.fj[g]) fj[g] = s.fj[g]; });
  const p2 = {}; if(s.p2.t2) p2.t2 = s.p2.t2; if(s.p2.goals && Object.keys(s.p2.goals).length) p2.goals = s.p2.goals;
  obQueue('plan', '/api/gym/plan', dateBody({groups, lifts, fj, skips: [...s.skips],
    closed: [...s.closed].sort(), short: [...s.short].sort((a, b) => a - b), p2}), 'plan|' + curDayIso());
}
window.cySkPick = (kind, i, v) => {
  const s = skState(), session = VIEW === 'card';
  if(kind === 't2' || kind === 'pg'){
    if(kind === 't2') s.p2.t2 = v || null;
    else { s.p2.goals = s.p2.goals || {}; s.p2.no = (s.p2.no || []).filter(x => x !== i);
      if(v) s.p2.goals[i] = v; else { delete s.p2.goals[i]; s.p2.no.push(i); } }
    CY.skJust = kind === 't2' ? 't2' : i; cySkClose(); buzz(10); skQueuePlan();
    if(!CY.p2edit && phase2Open() && v && EX_BY_ID[v]){ openExercise(v); return; }
    CURRENT = null; PREFILL = null; renderAll(); return;
  }
  if(kind === 'g'){ const old = s.g[i]; s.g[i] = v; if(old && old !== v){ delete s.lift[old]; delete s.fj[old]; s.skips.delete('fj'+(i+1)); } prefetchTracks(); }
  else if(kind === 'l') s.lift[s.g[i]] = v;
  else { const k = 'fj'+(i+1); if(v){ s.fj[s.g[i]] = v; s.skips.delete(k); } else { delete s.fj[s.g[i]]; s.skips.add(k); } }
  CY.skJust = kind + i; cySkClose(); buzz(10);
  if(session){ skQueuePlan(); renderAll(); if(kind !== 'g' && v && EX_BY_ID[v]) openExercise(v); return; }
  renderAll();
};
window.cySkGoal = (k, id) => { const s = skState(); s.p2.goals = s.p2.goals || {}; s.p2.goals[k] = id; skQueuePlan(); cySkClose(); if(EX_BY_ID[id]) openExercise(id); };
window.cyGoalOpen = k => { const p = P(); if(!p) return;
  if(!both(p)){ toast('Standing goals open once both T1s have a set'); buzz(6); return; }
  const g = p.goals[k]; if(g.via){ toast(PLBL[k]+' is covered by today\'s shoulders T1'); return; }
  const N = p2Name(k); if(N && EX_BY_ID[N.id]){ openExercise(N.id); return; }
  skSheetOpen('goal', k); };

function planView(){
  const p = P(); if(!p) return '';
  const s = skState(), cols = skCols(false), nx = skNext(cols, false), ready = cols.every(c => c.g && c.lift.id);
  const step = !cols[0].g || !cols[1].g ? 1 : (!ready ? 2 : 3);
  if(CY.replan) return '<div class="cy-start cy-skp"><div class="cy-k">Plan · editing</div><div class="cy-t">Change today\'s plan</div>'
    + '<div class="cy-s">Touch a node to change it.'+(cols.some(c => c.locked) ? ' A T1 you have already logged stays as it is.' : '')+'</div>'
    + skSpines(false)
    + '<button type="button" class="cy-cta"'+(ready ? ' onclick="cyStartWith()"' : ' disabled style="opacity:.4"')+'>'+(ready ? 'Save plan' : 'Fill both groups and lifts')+'</button>'
    + '<button type="button" class="cy-cta cy-cta-q" onclick="cyReplanCancel()">Cancel</button></div>';
  return '<div class="cy-start cy-skp"><div class="cy-k">Plan · step '+step+' of 3</div><div class="cy-t">Build today\'s session</div>'
    + '<div class="cy-s">Touch a hollow node to fill it: group, then lift, then a primer (Fa Jin or a same-group warm-up).'+(nx ? '' : ' Ready.')+'</div>'
    + skSpines(false)
    + '<button type="button" class="cy-cta"'+(ready ? ' onclick="cyStartWith()"' : ' disabled style="opacity:.4"')+'>'+(ready ? 'Start warm-up' : 'Fill both groups and lifts')+'</button></div>';
}
// ── Back to planning (phase 1) ─────────────────────────────────────────────
// After Start, the plan screen again, seeded from the saved plan. A T1 that
// already has sets (or was Finished), and its primer, stay as they are: the
// sets belong to it. Save queues the plan like Start; Cancel drops the edits.
// Phase 2 has its own "Edit plan" (CY.p2edit).
function replanLocks(i){
  const p = P(), sl = p && p.slots[i], f = p && p.fajin[i];
  const t1 = !!(CY.replan && sl && (sl.sets > 0 || sl.closed));
  return { t1, fj: t1 || !!(CY.replan && f && f.sets > 0) };
}
const canReplan = () => { const p = P();
  return !!p && !LIVE.finished && !isBackdated() && !phase2Open() && (!!p.has_plan || (LIVE.sets || []).length > 0); };
window.cyCanReplan = canReplan;
window.cyReplan = () => {
  if(!canReplan()) return;
  CY.sk = null; CY.replan = true; VIEW = 'plan'; const s = skState(), p = P();
  // What is logged wins over what was planned: seed a kept T1 from the live slot.
  [0, 1].forEach(i => { const sl = p.slots[i], f = p.fajin[i]; if(!replanLocks(i).t1 || !sl.group) return;
    const was = s.g[i]; s.g[i] = sl.group;
    if(was && was !== sl.group){ delete s.lift[was]; delete s.fj[was]; }
    if(sl.exercise_id) s.lift[sl.group] = sl.exercise_id;
    if(f && f.exercise_id && f.sets) s.fj[sl.group] = f.exercise_id; });
  if(typeof cySkClose === 'function') cySkClose();
  CURRENT = null; PREFILL = null; buzz(8); renderAll(); window.scrollTo(0, 0);
};
window.cyEditP2 = () => { CY.p2edit = true; };
window.cyReplanCancel = () => { CY.sk = null; CY.replan = false; VIEW = 'card'; renderAll(); window.scrollTo(0, 0); };
// The plan is saved on the phone and queued, so Start never waits on Wi-Fi.
// It lands on the hub: warm-ups and T2s come from Change exercise.
window.cyStartWith = () => {
  const s = skState(); if(!s.g[0] || !s.g[1] || !s.lift[s.g[0]] || !s.lift[s.g[1]]){ toast('Fill both groups and lifts first'); return; }
  const again = !!CY.replan; CY.replan = false;
  skQueuePlan(); VIEW = 'card'; CURRENT = null; PREFILL = null; CY.prev = null; buzz([10, 30, 14]);
  const nx = nextStep(P(), null);         // D61: straight into the first step (primer, else T1 #1)
  if(nx && EX_BY_ID[nx.id]){ openExercise(nx.id); window.scrollTo(0, 0); ribbon(again ? 'Up next' : 'First up', nx.label+' · '+EX_BY_ID[nx.id].name); return; }
  renderAll(); window.scrollTo(0, 0);
};
// The session hub: the same skeleton, live. Shown on the card when no exercise is open.
window.cyHub = () => { const p = P();
  if(p && phase2Open()) return '<section class="card cy-hub cy-p2">' + phase2Card(p)
    + '<details class="cy-p1"><summary>Phase 1 · T1s</summary>' + skSpines(true) + '</details></section>';
  return '<section class="card cy-hub"><div class="cy-k">Session · tap a node to log it</div>' + skSpines(true)
  + '<div class="cy-hub-n">Tap <b>✓ Finished</b> on each T1 to move on: phase 2 (supporting T2 + standing goals) opens after T1 #2.</div>'
  + (canReplan() ? '<button type="button" class="cy-cta cy-cta-q" onclick="cyReplan()">↺ Back to planning</button>' : '') + '</section>'; };
window.cyStartView = planView;
window.cyPlanView = planView;

// ── Guided flow (D61) ──────────────────────────────────────────────────────
// plan → primer → ✓ → T1 #1 → ✓ → (primer 2) → T1 #2 → ✓ → phase-2 planner
// → supporting T2 → ✓ → planned standing goals → hub. "✓ Finished" closes the
// step (saved on the plan, so a reload or another phone resumes in place) and
// the card folds into its ring before the next one rises.
function flowSteps(p){
  const s = skState(), out = [];
  [0, 1].forEach(i => { const f = p.fajin[i], sl = p.slots[i];
    if(f && f.chosen && f.exercise_id && !f.skipped) out.push({key: 'pr'+(i+1), id: f.exercise_id, ring: i, label: (f.kind === 'warmup' ? 'Warm-up' : 'Fa Jin')+' · primes '+LBL[sl.group]});
    out.push({key: i ? 't1b' : 't1a', id: sl.exercise_id, ring: i, label: 'T1 #'+(i+1)+' · '+LBL[sl.group]}); });
  const t2 = s.p2.t2 || (p.t2.what && p.t2.what.exercise_id);
  if(t2) out.push({key: 't2', id: t2, tri: true, label: 'Supporting T2'});
  ['sh', 'ar', 'co'].forEach(k => { const g = p.goals[k]; if(g.via) return; const id = (s.p2.goals || {})[k];
    if(id) out.push({key: k, id, tri: k, label: 'Standing goal · '+LBL[PART[k]]}); });
  return out;
}
// Read-only views of the flow for other skins (cockpit: Up next, deck staircase).
window.cyNextStep = from => { const p = P(); return p ? nextStep(p, from || null) : null; };
window.cyStepFor = id => { const p = P(); return p && id ? stepFor(p, id) : null; };
window.cyPhase2Open = () => !!P() && phase2Open();
window.cyFlowSteps = () => { const p = P(); return p ? flowSteps(p) : []; };
window.cyStepClosed = id => { const p = P(); if(!p) return false; const st = stepFor(p, id); return !!(st && skState().closed.has(st.key)); };
const phase2Open = () => { const s = skState(); return s.closed.has('t1a') && s.closed.has('t1b'); };
function stepFor(p, id){
  const ex = EX_BY_ID[id] || {}, steps = flowSteps(p);
  const hit = steps.find(x => x.id === id && !skState().closed.has(x.key)) || steps.find(x => x.id === id);
  if(hit) return hit;
  const i = p.slots.findIndex(sl => ex.tier === 1 && sl.group === ex.muscle_group);   // a different lift in the slot's group
  return i >= 0 ? steps.find(x => x.key === (i ? 't1b' : 't1a')) : null;
}
function nextStep(p, from){
  const s = skState(), steps = flowSteps(p), at = from ? steps.findIndex(x => x.key === from.key) : -1;
  const open = x => !s.closed.has(x.key) && !(x.key[0] === 'p' && p.slots[x.ring].sets > 0)    // a primer is pointless once its T1 started
    && (!x.tri || phase2Open());
  return steps.slice(at + 1).find(open) || steps.slice(0, Math.max(at, 0)).find(x => (x.key === 't1a' || x.key === 't1b') && open(x)) || null;
}
// '*': the card folds into the ring (or triangle) it fed, that ring flashes,
// and the next card rises with an "up next" ribbon.
function stepTarget(st){
  const host = document.getElementById('pillars-root'); if(!host || !st) return null;
  return st.tri ? host.querySelector(st.tri === true ? '.cy-tri-c' : '[data-goal="'+st.tri+'"]') || host.querySelector('.cy-tri')
                : host.querySelector('.cy-pillar[data-i="'+st.ring+'"] .cy-ring');
}
function ribbon(kicker, text){
  if(RM()) return; const old = document.getElementById('cy-next'); if(old) old.remove();
  const el = document.createElement('div'); el.id = 'cy-next'; el.className = 'cy-next';
  el.innerHTML = '<small>'+E(kicker)+'</small><b>'+E(text)+'</b>';
  const pr = document.getElementById('pillars-root'), r = pr && !pr.classList.contains('hidden') ? pr.getBoundingClientRect() : null;
  el.style.top = Math.max(12, r ? r.bottom + 14 : 120) + 'px'; document.body.appendChild(el);
  setTimeout(() => el.remove(), 1900);
}
function cyTransition(from, go){
  const card = document.querySelector('#card-root .card'), tgt = stepTarget(from);
  const land = () => { go();
    const t = stepTarget(from); if(t && !RM()){ t.classList.remove('cy-absorb'); void t.getBoundingClientRect(); t.classList.add('cy-absorb'); }
    const root = document.getElementById('card-root'); if(root && !RM()){ root.classList.remove('cy-rise'); void root.offsetWidth; root.classList.add('cy-rise'); setTimeout(() => root.classList.remove('cy-rise'), 700); } };
  if(RM() || !card || !tgt || !card.animate){ land(); return; }
  // A fixed copy folds, so a re-render underneath (a sync landing) can't cut it short.
  const a = card.getBoundingClientRect(), b = tgt.getBoundingClientRect(), ghost = card.cloneNode(true), root = document.getElementById('card-root');
  const dx = (b.left + b.width / 2) - (a.left + a.width / 2), dy = (b.top + b.height / 2) - (a.top + a.height / 2);
  ghost.removeAttribute('id'); ghost.querySelectorAll('[id]').forEach(x => x.removeAttribute('id'));
  Object.assign(ghost.style, {position: 'fixed', left: a.left + 'px', top: a.top + 'px', width: a.width + 'px', height: a.height + 'px', margin: 0,
    zIndex: 45, pointerEvents: 'none', transformOrigin: 'center', overflow: 'hidden', boxSizing: 'border-box'});
  document.body.appendChild(ghost); if(root) root.style.visibility = 'hidden';
  embers(card, tgt, 12, 120);
  ghost.animate([{transform: 'none', opacity: 1, filter: 'none', borderRadius: '14px'},
                 {transform: 'translate('+dx.toFixed(0)+'px,'+(dy * .55).toFixed(0)+'px) scale(.42)', opacity: .8, filter: 'none', borderRadius: '40px', offset: .55},
                 {transform: 'translate('+dx.toFixed(0)+'px,'+dy.toFixed(0)+'px) scale(.08)', opacity: 0, filter: 'blur(3px)', borderRadius: '50%'}],
                {duration: 520, easing: 'cubic-bezier(.5,0,.75,.25)', fill: 'forwards'});
  setTimeout(() => { if(root) root.style.visibility = ''; land(); setTimeout(() => ghost.remove(), 30); }, 530);
}
// Finished: close this step, then carry on to the next one.
// D64: two ways to leave an exercise. Finished = done. Cut short = gave up,
// which records the intent so the exercise stops reading as outstanding. Cut
// short only appears once something is logged and the exercise has not met its
// bar — there is nothing to give up on before that, and nothing to admit after.
window.cyFinishedBtn = (e, inline) => {
  const fin = '<button type="button" class="cy-fin'+(inline ? '' : ' wide')+'" onclick="cyFinished()">✓ Finished</button>';
  if(!e || !canCutShort(e)) return fin;
  return '<span class="cy-finrow'+(inline ? '' : ' wide')+'">'+fin
    + '<button type="button" class="cy-cut" onclick="cyCutShort()" title="Stopped early on purpose">Cut short</button></span>';
};
function canCutShort(e){
  const p = P(); if(!p || !e || e.tier < 1 || e.tier > 3) return false;
  if(skState().short.has(e.id)) return false;
  const mine = setsFor(e.id).filter(working);
  if(!mine.length) return false;
  if(e.tier === 1) return !(p.slots.find(sl => sl.exercise_id === e.id) || {}).passed;
  return !enoughFor(e.id, mine);
}
window.cyCutShort = () => {
  const e = window.curEx && curEx(); if(!e) return;
  const s = skState();
  s.short.add(e.id); skQueuePlan();
  toast('Cut short — it stays on the receipt, but banks nothing');
  cyFinished();
};
window.cyFinished = () => {
  const p = P(), id = CURRENT, s = skState(), st = p && id ? stepFor(p, id) : null;
  if(p && id){ const i = p.slots.findIndex(sl => sl.exercise_id === id), j = p.fajin.findIndex(f => f.exercise_id === id); CY.skJust = i >= 0 ? 'l'+i : (j >= 0 ? 'f'+j : null); }
  const wasP2 = phase2Open();
  if(st && !s.closed.has(st.key)){ s.closed.add(st.key); skQueuePlan(); }
  const opens = !wasP2 && phase2Open(), nx = st && !opens ? nextStep(P(), st) : null;
  buzz(10);
  cyTransition(st, () => {
    CURRENT = null; PREFILL = null;
    if(opens){ CY.p2edit = true; renderAll(); window.scrollTo(0, 0); ribbon('Phase 2', 'Plan the rest'); return; }
    if(nx && EX_BY_ID[nx.id]){ openExercise(nx.id); window.scrollTo(0, 0); ribbon('Up next', nx.label+' · '+(EX_BY_ID[nx.id].name || '')); return; }
    renderAll(); window.scrollTo({top: 0, behavior: 'smooth'});
  });
};

// ── Phase 2 skeleton: supporting T2 (centre, required) + standing goals ────
function p2Name(k){ const s = skState(), p = P();
  if(k === 't2'){ const id = s.p2.t2 || (p.t2.what && p.t2.what.exercise_id); return id && EX_BY_ID[id] ? {id, name: EX_BY_ID[id].name} : null; }
  const g = p.goals[k]; if(g.via) return {id: p.slots[+g.via.slice(-1) - 1].exercise_id, name: 'via '+(p.slots[+g.via.slice(-1) - 1].name || g.via), via: true};
  const id = (s.p2.goals || {})[k] || (g.what && g.what.exercise_id); return id && EX_BY_ID[id] ? {id, name: EX_BY_ID[id].name} : null; }
function p2Skel(live){
  const p = P(), W = 343, V = {sh: [171, 42], ar: [52, 246], co: [290, 246], t2: [171, 182]};
  const names = {t2: p2Name('t2'), sh: p2Name('sh'), ar: p2Name('ar'), co: p2Name('co')};
  const nx = live ? null : (!names.t2 ? 't2' : ['sh', 'ar', 'co'].find(k => !names[k] && !(skState().p2.no || []).includes(k)));
  let s = '<svg class="cy-sk" viewBox="0 0 '+W+' 300" width="100%">';
  s += '<path d="M'+V.sh+' L'+V.ar+' L'+V.co+' Z" fill="none" stroke="#2a313a" stroke-width="1.2" stroke-dasharray="3 3"/>';
  ['sh', 'ar', 'co'].forEach(k => { const ok = names[k] && names.t2, c = col(PART[k]);
    s += '<line x1="'+V.t2[0]+'" y1="'+V.t2[1]+'" x2="'+V[k][0]+'" y2="'+V[k][1]+'" stroke="'+(ok ? c : '#2a313a')+'" stroke-width="'+(ok ? 1.6 : 1.2)+'"'+(ok ? '' : ' stroke-dasharray="3 3"')+' opacity=".7"/>'; });
  const triUp = (x, y, r) => 'M'+x+' '+(y-r)+' L'+(x+r*0.94)+' '+(y+r*0.62)+' L'+(x-r*0.94)+' '+(y+r*0.62)+' Z';
  const triDn = (x, y, r) => 'M'+(x-r*0.94)+' '+(y-r*0.62)+' L'+(x+r*0.94)+' '+(y-r*0.62)+' L'+x+' '+(y+r)+' Z';
  const hollow = next => 'fill="none" stroke="'+(next ? '#e6b877' : '#3f4651')+'" stroke-width="1.4" stroke-dasharray="3 3"'+(next ? ' class="cy-sk-next"' : '');
  const node = (k, d, inner, filled, c, tap) => '<g class="cy-sk-n'+(tap ? '' : ' na')+(CY.skJust === k ? ' cy-sk-fill' : '')+'"'+(tap ? ' onclick="cyP2Tap(\''+k+'\')"' : '')+'>'
    + '<path d="'+d+'" '+(filled ? 'fill="'+c+'" fill-opacity=".16" stroke="'+c+'" stroke-width="2"' : hollow(nx === k))+'/>'+inner+'</g>';
  const T = names.t2, n2 = p.t2.n || 0;
  s += node('t2', triDn(V.t2[0], V.t2[1] - 10, 44),
    skT(V.t2[0], V.t2[1] - 26, 'SUPPORTING T2', {mono: 1, fs: 7, ls: 1.2, c: T ? SUP : '#6b7480'})
    + skT(V.t2[0], V.t2[1] - 12, T ? skShort(T.name) : 'required', {fs: T ? 9.5 : 8.5, fw: T ? 600 : 400, c: T ? '#edf0f3' : '#6b7480'})
    + (live && T ? skT(V.t2[0], V.t2[1] + 2,
        (p.t2.what && p.t2.what.short) ? Math.min(n2, 99)+' sets · cut short'
        : n2 ? (p.t2.done ? Math.min(n2, 99)+' sets ✓' : Math.min(n2, 99)+'/'+SUPPORT_SETS+' sets') : 'tap to log',
        {mono: 1, fs: 7, c: p.t2.done ? GOLD : '#8b93a0'}) : ''),
    !!T, SUP, true);
  ['sh', 'ar', 'co'].forEach(k => { const [x, y] = V[k], N = names[k], c = col(PART[k]), g = p.goals[k], no = !N && (skState().p2.no || []).includes(k);
    s += node(k, triUp(x, y, 34), skT(x, y + 4, PLBL[k], {mono: 1, fs: 10, fw: 600, c: N ? c : '#6b7480'})
      + skT(x, y + (k === 'sh' ? 42 : 40), N ? skShort(N.name, 19) : no ? 'not today' : LBL[PART[k]]+' · bonus', {fs: 9, c: N ? (N.via ? c : '#edf0f3') : '#6b7480'})
      + (live && N && !N.via ? skT(x, y + (k === 'sh' ? 53 : 51),
          (g.what && g.what.short) ? g.n+' sets · cut short'
          : g.n ? (g.ok ? g.n+' sets ✓' : g.n+'/'+SUPPORT_SETS+' sets') : 'tap to log',
          {mono: 1, fs: 7, c: g.ok ? c : '#8b93a0'}) : ''),
      !!N, c, !(N && N.via)); });
  CY.skJust = null;
  return s + '</svg>';
}
function phase2Card(p){
  const s = skState(), editing = CY.p2edit || !p2Name('t2');
  if(editing) return '<div class="cy-k">Phase 2 · plan the rest</div><div class="cy-t">Supporting T2 + standing goals</div>'
    + '<div class="cy-s">Same as before: touch a hollow node. The centre is required for the day\'s goal; the corners are the bonus.</div>'
    + p2Skel(false)
    + '<button type="button" class="cy-cta"'+(p2Name('t2') ? ' onclick="cyP2Go()"' : ' disabled style="opacity:.4"')+'>'+(p2Name('t2') ? 'Continue' : 'Pick the supporting T2')+'</button>';
  return '<div class="cy-k">Phase 2 · tap a node to log it</div>' + p2Skel(true)
    + '<div class="cy-hub-n">'+(p.gate.ready ? '<b>Day\'s goal ✓</b> · the corners are the bonus.' : 'The supporting T2 ('+SUPPORT_SETS+' sets) completes the day\'s goal.')
    + ' <a href="#" onclick="CY.p2edit=true;renderAll();return false">Edit plan</a></div>';
}
window.cyP2Tap = k => {
  const live = !(CY.p2edit || !p2Name('t2')), N = p2Name(k);
  if(live && N && EX_BY_ID[N.id]){ openExercise(N.id); return; }
  skSheetOpen(k === 't2' ? 't2' : 'pg', k);
};
window.cyP2Go = () => { const T = p2Name('t2'); if(!T) return; CY.p2edit = false; buzz([10, 30, 14]);
  const root = document.getElementById('card-root');
  openExercise(T.id); window.scrollTo(0, 0); ribbon('Up next', 'Supporting T2 · '+T.name);
  if(root && !RM()){ root.classList.remove('cy-rise'); void root.offsetWidth; root.classList.add('cy-rise'); setTimeout(() => root.classList.remove('cy-rise'), 700); } };
window.cyTriCentre = () => { const p = P(); if(!p) return;
  if(!both(p)){ openSummary(); return; }
  const T = p2Name('t2'); if(T && EX_BY_ID[T.id] && !CY.p2edit){ openExercise(T.id); return; }
  CURRENT = null; PREFILL = null; if(!phase2Open()) skSheetOpen('t2', 't2'); else renderAll(); };

// ── Card: rung track, suggestion, clinch preview, mastery (D31, D32) ────────
function cardTrackData(e){ return trackWith(e, PREFILL && PREFILL.track); }
// Any ladder track (the card's, or a batch one for the cockpit's sequencer)
// plus the passes today's working sets at its weight add.
function trackWith(e, t){
  if(!t || t.kind !== 'ladder') return null;
  const tt = t.tracking_type, mine = setsFor(e.id).filter(working), pairs = t.rung_pairs || rungs(t.tier, tt);
  const atW = mine.filter(s => wk(s.weight_kg) === wk(t.weight));
  const add = atW.length ? dayPasses(t.tier, tt, atW.map(s => val(s, tt)), t.rung_pairs) : pairs.map(() => 0);
  return Object.assign({}, t, {after: t.before.map((b, i) => b + add[i]), today: add, pairs});
}
function predictWorking(e){
  if(e.tier === 1) return true; if(e.tier !== 2 && e.tier !== 3) return false;
  return (LIVE.sets || []).some(s => s.phase === 't1a' || s.phase === 't1b');
}
function clinchFor(e, tt){
  const d = cardTrackData(e); if(!d || !predictWorking(e)) return null;
  const wEl = document.getElementById('ws-w'), rEl = document.getElementById('ws-r');
  const w = wEl ? wk(parseFloat(wEl.value) || 0) : wk(d.weight), v = rEl ? (parseInt(rEl.value) || 0) : 0;
  if(timed(tt) || !v || w !== wk(d.weight)) return null;
  const atW = setsFor(e.id).filter(working).filter(s => wk(s.weight_kg) === w).map(s => val(s, tt));
  const before = dayPasses(d.tier, tt, atW, d.rung_pairs), next = dayPasses(d.tier, tt, atW.concat([v]), d.rung_pairs);
  const gained = next.map((x, i) => x && !before[i] ? i : -1).filter(i => i >= 0);
  return gained.length ? {idx: gained, top: d.rungs[gained[gained.length - 1]]} : null;
}
window.cyTrackData = e => cardTrackData(e);
window.cyTrackWith = (e, t) => trackWith(e, t);
window.cyClinchFor = (e, tt) => clinchFor(e, tt);
window.cyCardTrack = function(e, tt){
  const t = PREFILL && PREFILL.track;
  if(t && t.kind === 'count') return '<div class="cy-ct"><div class="cy-ct-h"><span>FA JIN · PRIMER</span><span>'+setsFor(e.id).length+' / '+t.target+' sets</span></div></div>';
  const d = cardTrackData(e);
  if(!d) return (!PREFILL && window.PF_FAIL && PF_FAIL[e.id] && e.tier >= 1 && e.tier <= 3)
    ? '<div class="cy-ct"><div class="cy-rt-cap">No connection · this lift\'s history and track appear once you are back online. Logging works.</div></div>' : '';
  const key = e.id + '@' + d.weight, prev = CY.cardPrev[key], from = prev || d.after;
  CY.cardPrev[key] = d.after.slice();
  const cl = clinchFor(e, tt);
  const sug = d.pairs[d.suggested], str = d.pairs[d.stretch];
  const mastered = d.after.every(v => v >= d.mastery);
  const gainedNow = prev ? d.after.reduce((a, v, i) => a + v - prev[i], 0) : 0;
  const masterNew = prev && mastered && !prev.every(v => v >= d.mastery);
  if(gainedNow > 0) setTimeout(() => { const root = document.getElementById('cy-card-rt'); if(!root) return; const pts = root.querySelector('.cy-pts');
    d.after.forEach((v, i) => { if(v > prev[i]) embers(root.querySelector('.cy-rc[data-i="'+i+'"]'), pts, 7, 300 + i * 60); });
    if(pts){ pts.classList.remove('cy-roll'); void pts.offsetWidth; pts.classList.add('cy-roll'); } buzz(14); }, 30);
  if(masterNew) setTimeout(() => cyMasteryBloom(), 900);
  const head = predictWorking(e) ? 'Rung track' : 'Rung track · warm-up now, not banked';
  let html = '<div class="cy-ct'+(mastered?' mastered':'')+'">' + rungTrack(d, {animFrom: from, head, clinch: cl ? cl.idx : null, id: 'cy-card-rt'})
    + (PREFILL && PREFILL._cached ? '<div class="cy-rt-cap cy-offl">phone copy from '+E(String(PREFILL._cached).slice(5).split('-').reverse().join('/'))+(window.PF_FAIL && PF_FAIL[e.id] ? ' · offline' : ' · refreshing')+'</div>' : '');
  if(mastered){
    html += '<div class="cy-master"><div class="cy-master-b">WEIGHT MASTERED</div><div class="cy-master-q">Every rung at '+d.weight+' kg has '+d.mastery+' passes. Choose your next weight:</div>'
      + '<div class="cy-master-btns">' + (d.next_weights || []).map((nw, i) => '<button type="button" onclick="cyNextWeight('+e.id+','+nw+')">+'+[5,10][i]+' kg<small>'+nw+' kg</small></button>').join('') + '</div></div>';
  } else if(!timed(d.tracking_type)){
    html += '<div class="cy-sug"><button type="button" class="aim" onclick="cyAim('+sug[1]+','+d.weight+')"><small>AIM</small>'+sug[0]+' × '+sug[1]+'</button>'
      + (d.stretch !== d.suggested ? '<button type="button" onclick="cyAim('+str[1]+','+d.weight+')"><small>STRETCH</small>'+str[0]+' × '+str[1]+'</button>' : '')
      + '<span class="cy-sug-n">'+(d.weight != null ? 'at '+d.weight+' kg' : '')+'</span></div>';
  }
  return html + '</div>';
};
window.cyAim = (reps, w) => { const r = document.getElementById('ws-r'), we = document.getElementById('ws-w'); if(r) r.value = reps; if(we && w != null) we.value = w; buzz(8); renderCard(); };
window.cyClinchLabel = (e, tt) => { const c = clinchFor(e, tt); return c ? '<span class="cy-clinch-l">· CLINCHES '+c.top+'</span>' : ''; };
window.cyUpdateClinch = function(){
  const e = window.curEx && curEx(), btn = document.getElementById('log-tick'); if(!e || !btn || btn.classList.contains('saving')) return;
  const tt = (PREFILL && PREFILL.tracking_type) || e.tracking_type || 'weight_reps';
  const c = clinchFor(e, tt), old = btn.querySelector('.cy-clinch-l');
  if(old) old.remove(); btn.classList.toggle('cy-clinching', !!c);
  if(c) btn.insertAdjacentHTML('beforeend', '<span class="cy-clinch-l">· CLINCHES '+c.top+'</span>');
  document.querySelectorAll('#cy-card-rt .cy-rc').forEach(el => el.classList.toggle('cy-clinch', !!c && c.idx.includes(+el.dataset.i)));
};
document.addEventListener('input', ev => { if(ev.target && (ev.target.id === 'ws-w' || ev.target.id === 'ws-r')) window.cyUpdateClinch(); });
window.cyMasteryBloom = function(){
  const root = document.getElementById('cy-card-rt'); if(!root) return;
  root.classList.remove('cy-bloom'); void root.offsetWidth; root.classList.add('cy-bloom');
  root.querySelectorAll('.cy-rc').forEach((c, i) => setTimeout(() => embers(c, null, 6), i * 60));
  buzz([20, 50, 20, 50, 40]);
};
window.cyNextWeight = async (id, kg) => {
  const r = await apiPost('/api/gym/exercise/'+id+'/next-weight', {kg});
  if(!(r.ok && r.data.ok)){ toast('Could not set the next weight'); return; }
  buzz([10, 30, 14]); toast('Next weight: '+kg+' kg · new track');
  CY.cardPrev = {}; await openExercise(id);
  const we = document.getElementById('ws-w'); if(we && CURRENT === id){ we.value = kg; renderCard(); }   // after prefill re-primes it
};

// ── Picker scoping (D10): only what fits now; anything else via search ──────
window.cyPickResults = function(base){
  const p = P();
  if(!p || PICK_SCOPE === 'cardio' || (PICK_Q && PICK_Q.trim()) || PICK_BROWSE) return base;
  const groups = p.groups, stage = both(p) ? 'post' : p.stage;
  const meta = e => { const d = window.exDays ? exDays(e) : e.days_since; return [window.dayLabel ? dayLabel(d) : '', d === 0 ? ' live' : ((d == null || d >= 7) ? ' stale' : '')]; };
  const row = e => { const m = meta(e); return pickRow(EX_BY_ID[e.id] || e, m[0], m[1]); };
  const sect = (t, list) => list.length ? '<div class="sect">'+t+'</div>' + list.map(row).join('') : '';
  const started = []; (LIVE.sets || []).forEach(s => { if(s.exercise_id !== CURRENT && !started.includes(s.exercise_id) && EX_BY_ID[s.exercise_id] && EX_BY_ID[s.exercise_id].muscle_group !== 'cardio') started.push(s.exercise_id); });
  let html = started.length ? '<div class="sect">Continue</div>' + started.map(id => pickRow(EX_BY_ID[id], setsFor(id).length + ' sets', ' live')).join('') : '';
  const t1 = g => (p.recommend.rotation[g] || []).map(l => EX_BY_ID[l.id]).filter(Boolean);
  const fjs = groups.map((g, i) => p.fajin[i].exercise_id).filter(id => id && EX_BY_ID[id]).map(id => EX_BY_ID[id]);
  if(stage === 'pre'){
    html += sect('Warm-up · primes ' + groups.map(g => LBL[g]).join(' + '), groups.flatMap(t23));
    html += sect('Fa Jin', fjs);
    groups.forEach((g, i) => { html += sect('T1 #' + (i + 1) + ' · ' + LBL[g], t1(g)); });
  } else if(stage === 'mid'){
    groups.forEach((g, i) => { if(!p.slots[i].done) html += sect('T1 #' + (i + 1) + ' · ' + LBL[g], t1(g)); });
    html += sect('Primer', p.fajin.filter((f, i) => !f.done && !f.skipped && !p.slots[i].sets && f.exercise_id && EX_BY_ID[f.exercise_id]).map(f => EX_BY_ID[f.exercise_id]));
    html += sect('Supporting T2 · ' + groups.map(g => LBL[g]).join(' + '), groups.flatMap(g => t23(g).filter(e => e.tier === 2)));
  } else {
    const pl = [p2Name('t2'), p2Name('sh'), p2Name('ar'), p2Name('co')].filter(x => x && !x.via && EX_BY_ID[x.id]).map(x => EX_BY_ID[x.id]);
    html += sect('Planned · phase 2', pl.filter((e, j) => pl.indexOf(e) === j));
    html += sect('Supporting T2 · ' + (p.t2.done ? 'done ✓' : SUPPORT_SETS+' sets · required'), groups.flatMap(g => t23(g).filter(e => e.tier === 2)));
    ['shoulders', 'arms', 'core'].filter(g => !groups.includes(g)).forEach(g => {
      const k = {shoulders:'sh', arms:'ar', core:'co'}[g];
      html += sect('◆ Standing goal · ' + LBL[g] + (p.goals[k].ok ? ' ✓' : ''), t23(g)); });
  }
  return html + '<div class="cy-search-note">⌕ Anything else: search, or the full list below. A chest/back/legs T2 still counts toward T2.</div>'
    + '<div class="sect">All exercises</div>' + base;
};

// ── Receipt (∑ sheet) ───────────────────────────────────────────────────────
const tagHTML = s => { const t = s.phase;
  if(t === 'warm') return '<span class="cy-ph'+(P() && P().warm.provisional ? ' prov' : '')+'">WARM'+(P() && P().warm.provisional ? ' ?' : '')+'</span>';
  if(t === 'fj1' || t === 'fj2') return '<span class="cy-ph fj">FJ·'+t[2]+'</span>';
  if(t === 't1a' || t === 't1b') return '<span class="cy-ph t1">T1·'+(t === 't1a' ? 1 : 2)+'</span>';
  if(t === 't2') return '<span class="cy-ph t2">T2</span>';
  if(t === 'rec') return '<span class="cy-ph rec">REC</span>';
  if(t && t.indexOf('goal:') === 0){ const k = t.slice(5); return '<span class="cy-ph sg" style="--c:'+col(PART[k])+'">◆ '+PLBL[k]+'</span>'; }
  return '<span class="cy-ph cd">—</span>'; };
window.cyReceiptHTML = function(armed){
  const p = P(), sets = LIVE.sets || [];
  const head = '<div class="sheet-h"><span class="sheet-title">Session</span><span class="sheet-sub">'+(LIVE.session_id ? '#'+LIVE.session_id : 'not started')+'</span>'
    + '<button type="button" class="sheet-close" onclick="closeSummary()">&#10005;</button></div>';
  if(!sets.length) return head + '<div class="empty-note">No sets logged yet.</div><button type="button" class="log-btn sec" onclick="closeSummary()">Keep going</button>';
  const blocks = []; sets.forEach(s => { const b = blocks[blocks.length - 1]; if(b && b[0].exercise_id === s.exercise_id && b[0].phase === s.phase) b.push(s); else blocks.push([s]); });
  const hm = s => { const d = new Date(String(s.recorded_at).replace(' ', 'T') + (String(s.recorded_at).length > 10 ? 'Z' : '')); return isNaN(d) ? '' : d.toTimeString().slice(0, 5); };
  const fmtSets = b => { const same = b.every(x => x.weight_kg === b[0].weight_kg && x.reps === b[0].reps && x.duration_s === b[0].duration_s);
    return same ? '<b>'+b.length+' set'+(b.length>1?'s':'')+'</b> · '+E(setLabel(b[0])) : b.map(x => E(setLabel(x))).join(' · '); };
  const lines = blocks.map(b => { const s = b[0], isW = s.phase === 'warm', ex = EX_BY_ID[s.exercise_id] || {}, flip = s.tier >= 1 && s.tier <= 3;
    let pass = '';
    if(!isW && s.tier >= 1 && s.tier <= 3 && s.phase){ const all = sets.filter(x => x.exercise_id === s.exercise_id && x.phase === s.phase);
      if(b[b.length - 1].id === all[all.length - 1].id){ const sc = exSc(s.exercise_id), bd = bestDay(s.tier, s.tracking_type, all, sc); if(bd && bd.hi >= 0) pass = '<span class="cy-pass">PASS '+rlab(rungs(s.tier, s.tracking_type, sc)[bd.hi], s.tracking_type)+'</span>'; } }
    const sup = s.phase === 't2' && p && p.groups.includes(s.muscle_group) ? ' <small class="cy-sup">· supports '+LBL[s.muscle_group]+'</small>' : '';
    const cut = !isW && p && (p.flow.short || []).includes(s.exercise_id) ? '<span class="cy-cutb">cut short</span>' : '';
    return '<div class="cy-rl'+(isW?' wu':'')+(cut?' cut':'')+'"><span class="tm">'+hm(s)+'</span>'+tagHTML(s)+'<div><div class="nm">'+E(s.exercise_name)+cut+sup+'</div><div class="ss"><span>'+fmtSets(b)+'</span>'+pass+'</div>'
      + (flip && s.phase !== 'rec' && !b.some(x => x.id < 0) ? '<span class="fl" onclick="cyFlip(['+b.map(x => x.id).join(',')+'],\''+(isW ? 'work' : 'warm')+'\')">'+(isW ? '↺ count as working set' : '↺ mark as warm-up')+'</span>' : '') + '</div></div>'; }).join('');
  let top = '';
  if(p && p.kind === 'recovery') top = '<div class="cy-arban"><b>∿ ACTIVE RECOVERY</b><span>No T1 logged. Finishing saves this as a recovery session with its own counter. These sets still bank rung passes. No clocks reset.</span></div>';
  else if(p){
    top = p.slots.map((sl, i) => { const t = sl.track;
      if(sl.planned) return '<div class="cy-sbox no"><div class="cy-sbox-h"><small>T1 #'+(i+1)+' ✗</small><span class="dim">not logged · planned '+E(sl.name||'—')+'</span></div></div>';
      const key = (LIVE.session_id || '') + '|' + sl.exercise_id + '@' + (t && t.weight), from = CY.rcPrev[key] || (t ? t.after : null); if(t) CY.rcPrev[key] = t.after.slice();
      return '<div class="cy-sbox'+(sl.done?' ok':'')+'"><div class="cy-sbox-h"><small>T1 #'+(i+1)+' ✓ · '+sl.sets+' set'+(sl.sets>1?'s':'')+'</small><span>'+E(sl.name)+'</span><em>'+(sl.passed?'★ '+E(sl.best):'')+'</em></div>'
        + (t && t.kind === 'ladder' ? rungTrack(t, {mini: true, animFrom: from, cap: true}) : '') + '</div>'; }).join('');
    const gc = (ok, lab, c) => '<span class="cy-gc'+(c?' g':'')+(ok?' ok':'')+'"'+(c?' style="--c:'+c+'"':'')+'><i class="cy-dm'+(ok?' f':'')+'"></i>'+lab+'</span>';
    top += '<div class="cy-gaterow">'+gc(p.t2.done, 'T2 '+(p.t2.done ? '· '+E(p.t2.what.name)+(p.t2.what.rung ? ' ★ '+E(p.t2.what.rung) : '') : (p.t2.n || 0)+'/'+SUPPORT_SETS))
      + ['sh','ar','co'].map(k => gc(p.goals[k].ok, PLBL[k] + (p.goals[k].via ? ' via '+p.goals[k].via : ''), col(PART[k]))).join('') + '</div>';
  }
  const work = sets.filter(s => s.phase && s.phase !== 'warm'), warm = sets.filter(s => s.phase === 'warm');
  const vol = a => a.reduce((t, s) => t + ((s.weight_kg > 0 && s.reps) ? s.weight_kg * s.reps : 0), 0), fv = v => v >= 1000 ? (v / 1000).toFixed(1) + 'k' : Math.round(v);
  const reset = [...new Set(sets.filter(s => s.phase === 't1a' || s.phase === 't1b').map(s => s.muscle_group))];
  let btn;
  if(!LIVE.session_id) btn = '';
  else if(p && p.kind === 'recovery') btn = armed ? '<button type="button" class="log-btn danger" onclick="finishSession()">Tap again to finish as recovery</button>' : '<button type="button" class="log-btn cy-btn-ar" onclick="armFinish()">Finish as active recovery</button>';
  else if(p && p.gate.ready) btn = armed ? '<button type="button" class="log-btn danger" onclick="finishSession()">Tap again to finish</button>' : '<button type="button" class="log-btn cy-btn-go" onclick="armFinish()">Finish session</button>';
  else btn = armed ? '<button type="button" class="log-btn danger" onclick="finishSession()">Tap again · finish anyway</button>' : '<button type="button" class="log-btn cy-btn-warn" onclick="armFinish()">Finish · '+E((p ? p.gate.missing : []).join(' + '))+' outstanding</button>';
  return head + top + '<div class="cy-tear"></div>' + lines + '<div class="cy-tear flip"></div>' + fzSession(p)
    + '<div class="cy-tot"><div><b>'+work.length+'</b><small>Working sets</small></div><div><b>'+fv(vol(work))+'</b><small>Working kg</small></div><div><b>'+fv(vol(warm))+'</b><small>Warm-up kg</small></div></div>'
    + '<div class="cy-rline"><span class="l">CLOCKS RESET</span><span class="v">'+(reset.length ? reset.map(g => LBL[g] || g).join(' · ') : 'none')+'</span></div>'
    + btn + '<button type="button" class="log-btn sec" onclick="closeSummary()">Keep going</button>';
};
window.cyFlip = async (ids, to) => {
  let last = null, err = null;
  for(const id of ids.filter(i => i > 0)){           // unsynced sets have no server row yet
    const r = await apiPost('/api/gym/set/'+id+'/phase', dateBody({override: to}));
    if(!(r.ok && r.data.ok)){ err = (r.data && r.data.error) || 'Could not change that set'; break; }
    last = r.data.workout_so_far; }
  if(last){ setLive(last); buzz(10); renderSummary(); renderAll(); }
  if(err) toast(err);
};

// ── L4 · Dusk: the ONE finish moment (stats + every track's passes) ─────────
window.cyDusk = function(data, done){
  const live = (data && data.workout_so_far) || LIVE, p = live.program, sets = live.sets || [];
  const tracks = (data && data.tracks) || [];
  const work = sets.filter(s => s.phase && s.phase !== 'warm');
  const passes = tracks.reduce((a, t) => a + t.track.today.reduce((x, v) => x + v, 0), 0);
  const groups = [...new Set(sets.filter(s => s.phase === 't1a' || s.phase === 't1b').map(s => s.muscle_group))];
  const rec = p && p.kind === 'recovery';
  const goalsN = p ? Object.keys(p.goals).filter(k => p.goals[k].ok).length : 0;
  const c1 = p ? col(p.slots[0].group) : GOLD, c2 = p ? col(p.slots[1].group) : GOLD;
  const rows = tracks.map((t, n) => {
    const tr = t.track, T = tr.mastery || 5;
    const newM = tr.rungs.filter((_, i) => tr.after[i] >= T && tr.before[i] < T);
    const weightNew = tr.mastered && !tr.mastered_before;
    return '<div class="cy-dk-ex" style="--n:'+n+'" data-i="'+n+'"><div class="cy-dk-exh"><span>'+E(t.name)+'</span>'
      + (newM.length ? '<span class="cy-dk-m">MASTERED '+newM.join(' · ')+'</span>' : '') + '</div>'
      + '<div class="cy-dk-rt"></div>'
      + (weightNew ? '<div class="cy-master"><div class="cy-master-b">WEIGHT MASTERED</div><div class="cy-master-btns">'
          + (tr.next_weights || []).map((nw, i) => '<button type="button" onclick="event.stopPropagation();cyDuskNext(this,'+t.exercise_id+','+nw+')">+'+[5,10][i]+' kg<small>'+nw+' kg</small></button>').join('') + '</div></div>' : '')
      + '</div>'; }).join('');
  const ov = document.createElement('div'); ov.className = 'cy-dusk';
  ov.innerHTML = '<div class="cy-dusk-in"><svg class="cy-dusk-rings" viewBox="0 0 200 200">'
    + '<circle class="r1" cx="100" cy="100" r="54" stroke="'+c1+'"/><circle class="r2" cx="100" cy="100" r="54" stroke="'+c2+'"/>'
    + '<circle class="gold" cx="100" cy="100" r="54" pathLength="1"/></svg>'
    + '<div class="cy-dusk-t">'+(rec ? 'RECOVERY LOGGED' : 'SESSION COMPLETE')+'</div>'
    + '<div class="cy-dusk-s">'+(groups.length ? 'Clocks reset · ' + groups.map(g => LBL[g] || g).join(' · ') : (rec ? 'Light work still banks rungs' : 'Rest well'))+'</div>'
    + '<div class="cy-dusk-n"><div><b data-n="'+work.length+'">0</b><small>working sets</small></div><div><b data-n="'+passes+'">0</b><small>rung passes</small></div><div><b data-n="'+goalsN+'">0</b><small>goals</small></div></div>'
    + (rows ? '<div class="cy-dk-list"><div class="cy-dk-k">PASSES BANKED</div>'+rows+'</div>' : '') + fzReadyAgain(p)
    + '<button type="button" class="cy-cta cy-dk-done">Done</button></div>';
  document.body.appendChild(ov);
  requestAnimationFrame(() => ov.classList.add('on'));
  buzz([20, 60, 20, 60, 60]);
  const reduce = RM();
  const tick = () => ov.querySelectorAll('[data-n]').forEach(b => { const n = +b.dataset.n, t0 = performance.now();
    const step = t => { const k = reduce ? 1 : Math.min((t - t0) / 700, 1); b.textContent = Math.round(n * (1 - Math.pow(1 - k, 3))); if(k < 1) requestAnimationFrame(step); }; requestAnimationFrame(step); });
  const timers = [];
  const at = (ms, fn) => timers.push(setTimeout(fn, reduce ? 0 : ms));
  at(1100, () => { tick(); embers(ov.querySelector('.cy-dusk-rings'), null, 40); });
  // Each track draws in turn: before → today's strokes cascade, embers, mastery bloom.
  tracks.forEach((t, n) => at(1700 + n * 650, () => {
    const el = ov.querySelector('.cy-dk-ex[data-i="'+n+'"]'); if(!el) return;
    el.classList.add('in');
    el.querySelector('.cy-dk-rt').innerHTML = rungTrack(t.track, {mini: true, animFrom: t.track.before, cap: true});
    const T = t.track.mastery || 5;
    t.track.after.forEach((v, i) => { if(v > t.track.before[i]) embers(el.querySelector('.cy-rc[data-i="'+i+'"]'), null, v >= T && t.track.before[i] < T ? 14 : 5, 260 + i * 60); });
    if(t.track.after.some((v, i) => v >= T && t.track.before[i] < T)) { buzz([12, 40, 18]); el.classList.add('mastery'); }
  }));
  let closed = false;
  const close = () => { if(closed) return; closed = true; timers.forEach(clearTimeout); ov.classList.remove('on'); setTimeout(() => { ov.remove(); done && done(); }, 350); };
  ov.querySelector('.cy-dk-done').addEventListener('click', close);
  // Tap outside the list fast-forwards the sequence (skippable, motion § 1.5).
  ov.addEventListener('click', ev => { if(ev.target.closest('.cy-dk-done, .cy-master-btns')) return;
    timers.forEach(clearTimeout); timers.length = 0;
    tracks.forEach((t, n) => { const el = ov.querySelector('.cy-dk-ex[data-i="'+n+'"]'); if(el && !el.classList.contains('in')){ el.classList.add('in'); el.querySelector('.cy-dk-rt').innerHTML = rungTrack(t.track, {mini: true, cap: true}); } });
    ov.querySelectorAll('[data-n]').forEach(b => { b.textContent = b.dataset.n; }); });
};
window.cyDuskNext = async (btn, id, kg) => {
  const r = await apiPost('/api/gym/exercise/'+id+'/next-weight', {kg});
  if(r.ok && r.data.ok){ const box = btn.closest('.cy-master'); box.innerHTML = '<div class="cy-master-b">NEXT: '+kg+' KG</div>'; buzz([10, 30, 14]); }
  else toast('Could not set the next weight');
};
})();
