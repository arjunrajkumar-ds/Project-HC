/* MTKit — demo panel + small helpers shared by the five concepts.
 *   MTKit.stage({kind, title, blurb, flow:[html], notes:[html], jumps:[{label, fn}]})
 *   MTKit.status(text)   writes the panel's live state line
 *   MTKit.h(html)        → element ·  MTKit.chips(codes, cls)  → glyph-chip HTML ·  MTKit.reduced()
 */
(function(){
  const reduced = () => (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches) || document.documentElement.classList.contains('gx-reduce');
  let stateEl;
  function stage(o){
    const panel = document.createElement('aside'); panel.className = 'gx-panel';
    panel.innerHTML = `<div class="gx-kind"><a href="index.html">← all concepts</a><span>·</span><span>${o.kind}</span></div>
      <h1>${o.title}</h1><p>${o.blurb}</p>
      ${o.flow ? '<div class="gx-sec">The flow</div><ol class="gx-flow">' + o.flow.map(n => '<li>' + n + '</li>').join('') + '</ol>' : ''}
      <div class="gx-sec">Jump to</div><div class="gx-row" id="gx-jumps"></div>
      <div class="gx-sec">Clock speed (round timer)</div>
      <div class="gx-row" id="gx-speed"><button class="gx-btn" data-s="1">×1 real</button><button class="gx-btn on" data-s="8">×8</button><button class="gx-btn" data-s="30">×30</button></div>
      <div class="gx-sec">Output</div>
      <div class="gx-row"><button class="gx-btn on" id="gx-voice">Voice callouts</button><button class="gx-btn on" id="gx-sound">Bell + clacks</button><button class="gx-btn" id="gx-rm">Reduced motion</button></div>
      <div class="gx-state" id="gx-state">—</div>
      ${o.notes ? '<div class="gx-sec">What to look at</div><ul class="gx-notes">' + o.notes.map(n => '<li>' + n + '</li>').join('') + '</ul>' : ''}
      <div class="gx-keys"><kbd>space</kbd> pause · <kbd>→</kbd> skip phase · drag the mannequin to orbit</div>`;
    document.body.appendChild(panel);
    const $ = s => panel.querySelector(s); stateEl = $('#gx-state');
    (o.jumps || []).forEach(j => { const b = document.createElement('button'); b.className = 'gx-btn'; b.textContent = j.label; b.onclick = j.fn; $('#gx-jumps').appendChild(b); });
    MT.speed = 8;
    panel.querySelectorAll('[data-s]').forEach(b => b.onclick = () => { MT.speed = +b.dataset.s; panel.querySelectorAll('[data-s]').forEach(x => x.classList.toggle('on', x === b)); });
    $('#gx-voice').onclick = e => { MT.voice = !MT.voice; e.target.classList.toggle('on', MT.voice); if(!MT.voice) try { speechSynthesis.cancel(); } catch(_){} };
    $('#gx-sound').onclick = e => { MT.sound = !MT.sound; e.target.classList.toggle('on', MT.sound); };
    $('#gx-rm').onclick = () => { document.documentElement.classList.toggle('gx-reduce'); $('#gx-rm').classList.toggle('on'); };
    document.addEventListener('keydown', e => { if(e.target.matches('input,textarea')) return;
      if(e.key === ' ' && o.onSpace){ e.preventDefault(); o.onSpace(); } if(e.key === 'ArrowRight' && o.onSkip){ e.preventDefault(); o.onSkip(); } });
    // keep a live clock in the status bar
    const tick = () => { const t = document.getElementById('gx-time'); if(t){ const d = new Date(); t.textContent = '18:' + String(10 + (d.getMinutes() % 40)).padStart(2, '0'); } };
    tick(); setInterval(tick, 30000);
  }
  const status = t => { if(stateEl) stateEl.innerHTML = t; };
  const h = html => { const d = document.createElement('div'); d.innerHTML = html.trim(); return d.firstElementChild; };
  const chips = (codes, cls, n) => codes.map((c, i) => `<span class="${cls || 'chip'}${n != null && i >= n ? ' off' : ''}" data-i="${i}">${MT.glyph(c)}<em>${MT.STRIKES[c].short}</em></span>`).join('');
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  window.MTKit = {stage, status, h, chips, esc, reduced};
})();
