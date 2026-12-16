/* GymKit — shared stage helpers for the logging concepts.
 *   GymKit.stage({title, kind, blurb, notes:[html], device: el})  → builds panel, wires demo controls
 *   GymKit.embers(fromEl, toEl|null, n, color, {delay, spread})  pooled canvas particles over the device
 *   GymKit.buzz(pattern)        navigator.vibrate where available (silent on iOS)
 *   GymKit.roll(el, to, ms)     odometer-style number roll (tabular nums)
 *   GymKit.reduced()            true when reduced motion is on (OS or panel toggle)
 *   GymKit.springTo(el, {x,y,scale}, {response, damping})  tiny critically-damped spring (interruptible)
 * The device markup each concept writes:
 *   <div class="gx-device" id="device"><div class="gx-island"></div><div class="gx-status"><span id="gx-time">18:10</span><span class="gx-sig"><i></i><b></b></span></div>
 *     <div class="gx-screen"> … concept … </div><div class="gx-home"></div></div>
 */
(function(){
  const reducedOS = () => window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  const reduced = () => reducedOS() || document.documentElement.classList.contains('gx-reduce');

  // ── embers: one pooled canvas per device (motion § 7) ───────────────────────
  let cv, ctx, parts = [], raf = 0, host;
  function ensure(){
    host = document.getElementById('device'); if(!host) return false;
    if(!cv){ cv = document.createElement('canvas'); cv.className = 'gx-fx'; host.appendChild(cv); ctx = cv.getContext('2d'); }
    const r = host.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    if(cv.width !== r.width * dpr){ cv.width = r.width * dpr; cv.height = r.height * dpr; cv.style.width = r.width + 'px'; cv.style.height = r.height + 'px'; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); }
    return true;
  }
  const centre = el => { const a = el.getBoundingClientRect(), b = host.getBoundingClientRect(); return [a.left - b.left + a.width / 2, a.top - b.top + a.height / 2]; };
  function embers(from, to, n, color, o){
    o = o || {}; if(reduced() || !from || !ensure()) return;
    const go = () => { const [x, y] = centre(from), t = to ? centre(to) : null, spread = o.spread || 26;
      for(let i = 0; i < (n || 10) && parts.length < 120; i++){
        const a = Math.random() * Math.PI * 2, v = 1.2 + Math.random() * 2.6;
        parts.push({x: x + (Math.random() - .5) * spread * .4, y: y + (Math.random() - .5) * spread * .4, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 1.2,
          life: 0, max: 620 + Math.random() * 380, r: 1.1 + Math.random() * 1.9, c: color || '#ffd98a', tx: t && t[0], ty: t && t[1], seed: Math.random()}); }
      if(!raf){ let last = performance.now(); const tick = now => { const dt = Math.min(32, now - last); last = now;
        ctx.clearRect(0, 0, cv.width, cv.height);
        parts = parts.filter(p => { p.life += dt; const k = p.life / p.max; if(k >= 1) return false;
          if(p.tx != null){ const e = k * k; p.x += (p.tx - p.x) * e * .18 + p.vx * (1 - k); p.y += (p.ty - p.y) * e * .18 + p.vy * (1 - k); }
          else { p.vy += .05; p.vx *= .985; p.x += p.vx; p.y += p.vy; }
          ctx.globalAlpha = (1 - k) * (k < .1 ? k * 10 : 1); ctx.fillStyle = p.c; ctx.shadowColor = p.c; ctx.shadowBlur = 8;
          ctx.beginPath(); ctx.arc(p.x, p.y, p.r * (1 - k * .5), 0, 6.283); ctx.fill(); return true; });
        raf = parts.length ? requestAnimationFrame(tick) : 0; if(!raf) ctx.clearRect(0, 0, cv.width, cv.height); };
        raf = requestAnimationFrame(tick); } };
    o.delay ? setTimeout(go, o.delay) : go();
  }
  // only after a real gesture (browsers block vibrate before user activation)
  const buzz = p => { try { const ua = navigator.userActivation; if(navigator.vibrate && (!ua || ua.hasBeenActive)) navigator.vibrate(p); } catch(e){} };
  function roll(el, to, ms){
    if(!el) return; const from = +(el.dataset.v || el.textContent.replace(/[^\d.-]/g, '') || 0); el.dataset.v = to;
    if(reduced() || from === to){ el.textContent = Math.round(to).toLocaleString(); return; }
    const t0 = performance.now(), d = ms || 500;
    const step = now => { const k = Math.min(1, (now - t0) / d), e = 1 - Math.pow(1 - k, 4); el.textContent = Math.round(from + (to - from) * e).toLocaleString();
      if(k < 1) requestAnimationFrame(step); }; requestAnimationFrame(step);
  }
  // critically damped spring on transform; interruptible (starts from current value + velocity)
  const SP = new WeakMap();
  function springTo(el, target, o){
    o = o || {}; const response = o.response || .35, damping = o.damping == null ? 1 : o.damping;
    const s = SP.get(el) || {x: 0, y: 0, scale: 1, vx: 0, vy: 0, vs: 0, raf: 0}; SP.set(el, s);
    const T = Object.assign({x: s.tx ?? 0, y: s.ty ?? 0, scale: s.tscale ?? 1}, target); s.tx = T.x; s.ty = T.y; s.tscale = T.scale;
    if(reduced()){ s.x = T.x; s.y = T.y; s.scale = T.scale; el.style.transform = `translate(${s.x}px,${s.y}px) scale(${s.scale})`; return; }
    const k = Math.pow(2 * Math.PI / response, 2), c = 4 * Math.PI * damping / response; cancelAnimationFrame(s.raf); let last = performance.now();
    const tick = now => { const dt = Math.min(.032, (now - last) / 1000); last = now;
      [['x', 'vx', T.x], ['y', 'vy', T.y], ['scale', 'vs', T.scale]].forEach(([p, v, tg]) => { const a = -k * (s[p] - tg) - c * s[v]; s[v] += a * dt; s[p] += s[v] * dt; });
      el.style.transform = `translate(${s.x}px,${s.y}px) scale(${s.scale})`;
      const rest = Math.abs(s.x - T.x) + Math.abs(s.y - T.y) + Math.abs(s.scale - T.scale) * 100 + Math.abs(s.vx) + Math.abs(s.vy) + Math.abs(s.vs) * 100;
      if(rest > .05) s.raf = requestAnimationFrame(tick); else { s.x = T.x; s.y = T.y; s.scale = T.scale; el.style.transform = `translate(${s.x}px,${s.y}px) scale(${s.scale})`; } };
    s.raf = requestAnimationFrame(tick);
  }

  // ── demo panel ───────────────────────────────────────────────────────────────
  function stage(o){
    const sim = o.sim, panel = document.createElement('aside'); panel.className = 'gx-panel';
    panel.innerHTML = `<div class="gx-kind"><a href="index.html">← all concepts</a><span>·</span><span>${o.kind}</span></div>
      <h1>${o.title}</h1><p>${o.blurb}</p>
      <button class="gx-btn primary" id="gx-next">▶ Next step</button>
      <div class="gx-next" id="gx-nexttxt"></div>
      <div class="gx-meter"><i id="gx-prog" style="transform:scaleX(0)"></i></div>
      <div class="gx-sec">Jump to</div>
      <div class="gx-row"><button class="gx-btn" data-j="plan">Start</button><button class="gx-btn" data-j="t1">T1 #1 done</button><button class="gx-btn" data-j="phase2">Phase 2</button><button class="gx-btn" data-j="done">Complete</button></div>
      <div class="gx-sec">Controls</div>
      <div class="gx-row"><button class="gx-btn" id="gx-auto">Autoplay</button><button class="gx-btn" id="gx-undo">Undo set</button><button class="gx-btn" id="gx-slow">Slow-mo ×¼</button><button class="gx-btn" id="gx-rm">Reduced motion</button></div>
      <div class="gx-keys"><kbd>→</kbd> next · <kbd>⌫</kbd> undo · <kbd>A</kbd> autoplay</div>
      ${o.notes ? '<div class="gx-sec">What to look at</div><ul class="gx-notes">' + o.notes.map(n => '<li>' + n + '</li>').join('') + '</ul>' : ''}`;
    document.body.appendChild(panel);
    const $ = s => panel.querySelector(s);
    let auto = 0, slow = 0;
    const doNext = () => { const s = sim.state; if(s.scriptPos >= s.scriptLen){ stopAuto(); return; } sim.next(); };
    const stopAuto = () => { clearInterval(auto); auto = 0; $('#gx-auto').classList.remove('on'); };
    $('#gx-next').onclick = doNext;
    $('#gx-undo').onclick = () => sim.undo();
    $('#gx-auto').onclick = () => { if(auto) return stopAuto(); $('#gx-auto').classList.add('on'); doNext(); auto = setInterval(doNext, o.autoMs || 1900); };
    $('#gx-slow').onclick = () => { slow = slow ? (clearInterval(slow), 0) : setInterval(() => document.getAnimations().forEach(a => { a.playbackRate = .25; }), 60);
      $('#gx-slow').classList.toggle('on', !!slow); if(!slow) document.getAnimations().forEach(a => { a.playbackRate = 1; }); };
    $('#gx-rm').onclick = () => { document.documentElement.classList.toggle('gx-reduce'); $('#gx-rm').classList.toggle('on'); };
    panel.querySelectorAll('[data-j]').forEach(b => { b.onclick = () => { stopAuto(); sim.jump(b.dataset.j); }; });
    document.addEventListener('keydown', e => { if(e.target.matches('input,textarea')) return;
      if(e.key === 'ArrowRight'){ e.preventDefault(); doNext(); } else if(e.key === 'Backspace'){ e.preventDefault(); sim.undo(); } else if(e.key === 'a' || e.key === 'A') $('#gx-auto').click(); });
    sim.subscribe(s => { $('#gx-nexttxt').innerHTML = s.nextAction ? 'Next: <b>' + s.nextAction + '</b>' : '<b>Session complete.</b> Jump to replay.';
      $('#gx-prog').style.transform = 'scaleX(' + (s.scriptPos / s.scriptLen) + ')';
      const t = document.getElementById('gx-time'); if(t) t.textContent = GymSim.fmtClock(s.clock); });
  }
  window.GymKit = {stage, embers, buzz, roll, reduced, springTo};
})();
