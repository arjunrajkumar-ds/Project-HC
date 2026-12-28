/* player.js — guided stretch session (PLAN § 5.3, § 6).
 * State machine: PREP → HOLD → REST → next … → FINISHED, with PAUSED from any running phase.
 * Wall-clock driven (phase_ends_at), so a throttled/locked tab catches up without replaying beeps.
 * Steps POST as they end (idempotent on ord); raw events batch to the ML event log; both queue in
 * localStorage and flush on reconnect. Screen kept awake via Wake Lock, else the MT awake.mp4 loop.
 */
(function () {
  'use strict';
  const B = window.STRETCH_BOOT, CFG = B.cfg, SNAP = B.session.snapshot, SID = B.session.id;
  const STEPS = SNAP.steps, N = STEPS.length;
  const CSRF = document.querySelector('meta[name="csrf-token"]')?.content || '';
  const $ = id => document.getElementById(id);
  const LSK = 'stretch_play_v1_' + SID, QK = 'stretch_outbox_v1';
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const now = () => performance.timeOrigin + performance.now();

  const speed = +(new URLSearchParams(location.search).get('speed') || 1);   // dev: ?speed=10
  // ── state ────────────────────────────────────────────────────────────
  let S = load() || { i: 0, phase: 'prep', endsAt: 0, remain: 0, paused: false, held: 0, extended: 0, flags: {}, logged: {}, mult: 1, startedAt: 0, speed: speed };
  let lastBeep = -1, lastTick = 0;
  function save() { try { localStorage.setItem(LSK, JSON.stringify(S)); } catch (e) {} }
  function load() { try { return JSON.parse(localStorage.getItem(LSK) || 'null'); } catch (e) { return null; } }

  // ── outbox ───────────────────────────────────────────────────────────
  const outbox = () => { try { return JSON.parse(localStorage.getItem(QK) || '[]'); } catch (e) { return []; } };
  const setOutbox = q => { try { localStorage.setItem(QK, JSON.stringify(q)); } catch (e) {} };
  let events = [];
  function ev(event, payload) { events.push({ ord: S.i, ts_ms: Math.round(now()), event, payload, client_id: SID + '-' + Math.round(now()) + '-' + Math.random().toString(36).slice(2, 6) }); }
  async function send(url, body) {
    const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': CSRF }, body: JSON.stringify(body) });
    if (r.status >= 400 && r.status < 500) return true;      // permanent: drop it (B91 rule)
    return r.ok;
  }
  async function flush() {
    const q = outbox(); if (!q.length) return;
    const keep = [];
    for (const it of q) { try { if (!(await send(it.url, it.body))) keep.push(it); } catch (e) { keep.push(it); } }
    setOutbox(keep);
  }
  function enqueue(url, body) { const q = outbox(); q.push({ url, body }); setOutbox(q); flush(); }
  addEventListener('online', flush);

  // ── timing ───────────────────────────────────────────────────────────
  const step = () => STEPS[S.i];
  const next = () => STEPS[S.i + 1];
  function holdS(st) { return Math.max(5, Math.round(st.hold_s * (st.kind === 'dynamic' && !CFG.scale_dynamic ? 1 : S.mult) / 5) * 5); }
  function prepS(st, prev) {
    if (!prev) return Math.max(CFG.prep_s, 3);
    if (prev.move_id === st.move_id && prev.side !== st.side) return CFG.side_swap_s;
    return CFG.prep_s + (prev.position !== st.position ? 2 : 0);
  }
  function phaseLen() {
    const st = step();
    if (S.phase === 'prep') return prepS(st, STEPS[S.i - 1]);
    if (S.phase === 'hold') return holdS(st) + S.extended;
    if (S.phase === 'rest') return st.rest_s;
    return 0;
  }
  function begin(phase) {
    S.phase = phase; S.paused = false;
    S.endsAt = now() + phaseLen() * 1000 / speed;
    lastBeep = -1;
    if (phase === 'hold') { S.held = 0; ev('start'); }
    save(); render(true);
  }
  function remaining() { return S.paused ? S.remain : Math.max(0, (S.endsAt - now()) / 1000 * speed); }

  // ── step end + logging ───────────────────────────────────────────────
  function endHold(outcome) {
    const st = step(), planned = holdS(st);
    const held = Math.round(outcome === 'skipped' ? (planned + S.extended - remaining()) : planned + S.extended);
    let oc = outcome;
    if (outcome === 'skipped' && held >= planned * .5) oc = 'partial';
    if (outcome === 'done' && S.extended > 0) oc = 'extended';
    S.logged[S.i] = 1;
    ev(outcome === 'skipped' ? 'skip' : 'end', { held });
    enqueue('/stretch/api/session/' + SID + '/step', { ord: st.ord, planned_s: planned, actual_s: Math.max(0, held), outcome: oc, flag: S.flags[S.i] || null, events: events.splice(0) });
    S.extended = 0;
  }
  function advance() {
    if (S.i >= N - 1) return finish();
    S.i += 1; begin('prep');
  }
  function onPhaseEnd() {
    if (S.phase === 'prep') { cue('go'); return begin('hold'); }
    if (S.phase === 'hold') {
      cue('end'); endHold('done');
      if (S.i >= N - 1) return finish();
      if (!CFG.auto_advance) { S.phase = 'wait'; save(); return render(true); }
      return step().rest_s > 0 ? begin('rest') : advance();
    }
    if (S.phase === 'rest') return advance();
  }

  // ── controls ─────────────────────────────────────────────────────────
  function togglePause() {
    if (S.phase === 'done') return;
    if (S.phase === 'wait') { tap(); return step().rest_s > 0 ? begin('rest') : advance(); }
    if (S.paused) { S.paused = false; S.endsAt = now() + S.remain * 1000 / speed; ev('resume'); }
    else { S.remain = remaining(); S.paused = true; ev('pause'); }
    tap(); save(); render(true);
  }
  function skip() {
    tap();
    if (S.phase === 'hold') { endHold('skipped'); }
    else if (S.phase === 'prep' && !S.logged[S.i]) { S.phase = 'hold'; S.extended = 0; S.endsAt = now(); endHold('skipped'); }
    if (S.i >= N - 1) return finish();
    advance();
  }
  function back() {
    tap(); ev('back');
    const into = S.phase === 'hold' ? holdS(step()) + S.extended - remaining() : 0;
    if ((S.phase === 'prep' || into < 3) && S.i > 0) { S.i -= 1; delete S.logged[S.i]; }
    S.extended = 0; begin('prep');
  }
  function plus10() {
    if (S.phase !== 'hold') return;
    tap(); S.extended += 10; ev('extend', { add: 10 });
    if (S.paused) S.remain += 10; else S.endsAt += 10000 / speed;
    save(); render(true);
  }
  function flag(kind) {
    const on = S.flags[S.i] !== kind;
    S.flags[S.i] = on ? kind : null;
    ev(on ? 'flag_' + kind : 'resume', { off: !on });
    if (on && kind === 'pain') toast('Ease off. Skip it if it\'s sharp.');
    tap(); save(); render(true);
  }

  // ── audio / haptics / voice ──────────────────────────────────────────
  let ac = null;
  function tone(f, ms, vol, type) {
    if (CFG.sound === 'off') return;
    try {
      ac = ac || new (window.AudioContext || window.webkitAudioContext)();
      const o = ac.createOscillator(), g = ac.createGain(), t = ac.currentTime;
      o.type = type || 'sine'; o.frequency.value = f; g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(vol || .12, t + .01); g.gain.exponentialRampToValueAtTime(.0001, t + ms / 1000);
      o.connect(g).connect(ac.destination); o.start(t); o.stop(t + ms / 1000 + .02);
    } catch (e) {}
  }
  function buzz(p) { if (CFG.haptics && navigator.vibrate) try { navigator.vibrate(p); } catch (e) {} }
  function say(t) { if (CFG.voice && window.speechSynthesis) try { speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(t); u.rate = 1.02; speechSynthesis.speak(u); } catch (e) {} }
  function tap() { buzz(8); }
  function cue(kind) {
    if (kind === 'tick') { tone(CFG.sound === 'tick' ? 1200 : 880, 70, .07, 'triangle'); return; }
    if (kind === 'half') { tone(660, 160, .06); return; }
    if (kind === 'go') { tone(523, 120, .1); setTimeout(() => tone(784, 220, .1), 110); buzz([12, 40, 18]);
      const st = step(); say(st.name + (st.side !== 'both' ? ', ' + (st.side === 'L' ? 'left' : 'right') + ' side' : '')); return; }
    if (kind === 'end') { tone(784, 120, .1); setTimeout(() => tone(523, 260, .09), 120); buzz([18]); }
  }

  // ── wake lock ────────────────────────────────────────────────────────
  let lock = null;
  async function wake() {
    try { if ('wakeLock' in navigator) { lock = await navigator.wakeLock.request('screen'); return; } } catch (e) {}
    const v = $('st-awake'); if (v) { v.play().catch(() => {}); }
  }
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') { wake(); flush(); } });

  // ── render ───────────────────────────────────────────────────────────
  const R = 46, CIRC = 2 * Math.PI * R;
  const mmss = s => { s = Math.ceil(s); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
  const sideTxt = s => s === 'L' ? 'LEFT' : s === 'R' ? 'RIGHT' : '';
  let rig = null, poseKey = '';
  function pose(st) { return window.StretchPose.forStep(st); }
  function showPose(st, ms) {
    const k = st.slug + st.side; if (k === poseKey) return; poseKey = k;
    const p = pose(st);
    if (rig) rig.setPose(p, ms);
    window.StretchSVG.render($('st-svg'), p, { labels: true });
  }
  function render(full) {
    const st = step(), nx = next(), rem = remaining(), len = phaseLen() || 1;
    const phase = S.phase;
    document.body.dataset.phase = phase;
    $('st-prog').innerHTML = STEPS.map((x, k) => '<i class="' + (k < S.i || S.logged[k] ? 'd' : k === S.i ? 'c' : '') + '"></i>').join('');
    $('st-count').textContent = (S.i + 1) + ' / ' + N;
    const showSt = (phase === 'rest' || phase === 'wait') && nx ? nx : st;
    if (full) {
      $('st-name').textContent = showSt.name;
      $('st-sidepill').textContent = sideTxt(showSt.side); $('st-sidepill').hidden = !sideTxt(showSt.side);
      $('st-area').textContent = (showSt.areas || []).filter(a => a.weight >= 1).map(a => B.areas[a.area] || a.area).join(' · ');
      $('st-cue').textContent = showSt.cue || '';
      const prev = STEPS[S.i - 1];
      $('st-eyebrow').textContent = phase === 'prep' ? (prev && prev.move_id === st.move_id && prev.side !== st.side ? 'Switch sides' : (prev && prev.position !== st.position ? (st.position === 'standing' ? '↑ Stand up' : '↓ Down to the mat') : 'Get into position'))
        : phase === 'hold' ? (st.kind === 'dynamic' ? 'Keep moving' : 'Hold · breathe out to sink') : phase === 'rest' ? 'Next up' : phase === 'wait' ? 'Tap to continue' : '';
      $('st-flag-tight').classList.toggle('on', S.flags[S.i] === 'tight');
      $('st-flag-pain').classList.toggle('on', S.flags[S.i] === 'pain');
      $('st-pp').innerHTML = S.paused || phase === 'wait' ? '<svg viewBox="0 0 24 24"><path d="M8 5v14l11-7z" fill="currentColor"/></svg>' : '<svg viewBox="0 0 24 24"><path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z" fill="currentColor"/></svg>';
      $('st-plus').disabled = phase !== 'hold';
      if (nx) { $('st-next').hidden = false; $('st-next-n').textContent = nx.name + (sideTxt(nx.side) ? ' · ' + sideTxt(nx.side) : ''); $('st-next-t').textContent = mmss(holdS(nx)); }
      else $('st-next').hidden = true;
      showPose(showSt, phase === 'prep' ? 900 : 700);
      if (rig) rig.breathe(phase === 'hold' && !S.paused);
    }
    // ring: prep fills backwards (dim), hold drains, rest dim
    const f = phase === 'wait' ? 0 : Math.max(0, Math.min(1, rem / len));
    const ring = $('st-ring-fg');
    const ff = reduced ? Math.round(f * 20) / 20 : f;
    // hold/rest: ring drains clockwise; prep: ring refills (inverse), drawn dim via CSS
    ring.style.strokeDashoffset = String(CIRC * (phase === 'prep' ? ff : 1 - ff));
    $('st-time').textContent = phase === 'wait' ? '✓' : mmss(rem);
    $('st-time').classList.toggle('paused', S.paused);
  }

  // ── loop ─────────────────────────────────────────────────────────────
  function loop() {
    requestAnimationFrame(loop);
    const t = now();
    if (t - lastTick < (reduced ? 250 : 60)) return;
    lastTick = t;
    if (S.phase === 'done' || S.phase === 'wait') return;
    if (S.paused) return render(false);
    const rem = remaining();
    const sec = Math.ceil(rem);
    if (sec !== lastBeep) {
      if (sec <= 3 && sec >= 1 && (S.phase !== 'rest')) cue('tick');
      if (S.phase === 'hold' && holdS(step()) >= 60 && sec === Math.ceil(phaseLen() / 2)) cue('half');
      lastBeep = sec;
    }
    if (rem <= 0) {
      // catch-up: a backgrounded tab may have slept through several phases
      // Catch-up after the tab slept: carry the overshoot into the next phase so the
      // session lands on the right step. Beeps only fire for the live phase.
      let guard = 0;
      while (remaining() <= 0 && S.phase !== 'done' && S.phase !== 'wait' && !S.paused && guard++ < 200) {
        const overshoot = Math.max(0, now() - S.endsAt);
        onPhaseEnd();
        if (S.phase !== 'done' && S.phase !== 'wait') { S.endsAt -= overshoot; save(); }
      }
      render(true);
      return;
    }
    render(false);
  }

  // ── finish sheet ─────────────────────────────────────────────────────
  function finish() {
    if (S.phase === 'done') return;
    S.phase = 'done'; save();
    if (events.length) enqueue('/stretch/api/session/' + SID + '/events', { events: events.splice(0) });
    try { lock && lock.release(); } catch (e) {}
    const done = Object.keys(S.logged).length;
    const flagged = Object.keys(S.flags).filter(k => S.flags[k]).length;
    $('fin-stats').innerHTML = '<span><b>' + mmss((now() - S.startedAt) / 1000 * speed) + '</b>time</span><span><b>' + done + '/' + N + '</b>steps</span><span><b>' + flagged + '</b>flagged</span>';
    document.body.classList.add('st-finished');
    setTimeout(() => $('fin').classList.add('on'), reduced ? 0 : 900);
  }
  async function saveFinish(discard) {
    $('fin-save').disabled = true;
    await flush();
    if (discard) {
      await send('/stretch/api/session/' + SID + '/abandon', {});
      localStorage.removeItem(LSK); location.href = '/stretch/'; return;
    }
    const ratings = {}; document.querySelectorAll('#fin-rate .st-rate').forEach(r => { const on = r.querySelector('.on'); if (on) ratings[r.dataset.area] = +on.dataset.v; });
    const feel = document.querySelector('#fin-feel .on')?.dataset.v || null;
    const context = document.querySelector('#fin-ctx .on')?.dataset.v || null;
    const r = await fetch('/stretch/api/session/' + SID + '/finish', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': CSRF },
      body: JSON.stringify({ ratings, feel, context, notes: $('fin-notes').value }) }).then(x => x.json()).catch(() => null);
    if (r && r.ok) { localStorage.removeItem(LSK); location.href = r.url; }
    else { $('fin-save').disabled = false; toast((r && r.error) || 'Saved offline — try again when connected'); }
  }

  // ── exit sheet ───────────────────────────────────────────────────────
  function exitSheet(on) { $('exit').classList.toggle('on', on); if (on && !S.paused && S.phase !== 'done') togglePause(); }

  function toast(m) { const t = $('toast'); t.textContent = m; t.classList.add('on'); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove('on'), 2400); }

  // ── wire up ──────────────────────────────────────────────────────────
  function chipGroup(id, multi) {
    document.querySelectorAll('#' + id + ' [data-v]').forEach(b => b.onclick = () => {
      const on = !b.classList.contains('on'); if (!multi) b.parentElement.querySelectorAll('[data-v]').forEach(x => x.classList.remove('on')); if (on) b.classList.add('on'); tap();
    });
  }
  function boot() {
    try { rig = window.StretchRig && window.StretchRig.create($('st-stage3d')); } catch (e) { rig = null; }
    if (!rig) document.body.classList.add('st-no3d');
    $('st-pp').onclick = togglePause; $('st-ringbtn').onclick = togglePause;
    $('st-skip').onclick = skip; $('st-back').onclick = back; $('st-plus').onclick = plus10;
    $('st-flag-tight').onclick = () => flag('tight'); $('st-flag-pain').onclick = () => flag('pain');
    $('st-x').onclick = () => exitSheet(true);
    $('ex-keep').onclick = () => { exitSheet(false); togglePause(); };
    $('ex-finish').onclick = () => { exitSheet(false); if (S.phase === 'hold') endHold('skipped'); finish(); };
    $('ex-discard').onclick = () => saveFinish(true);
    $('fin-save').onclick = () => saveFinish(false);
    $('fin-discard').onclick = () => saveFinish(true);
    document.querySelectorAll('#fin-rate .st-dots').forEach(row => row.querySelectorAll('button').forEach(b => b.onclick = () => {
      const on = !b.classList.contains('on'); row.querySelectorAll('button').forEach(x => x.classList.remove('on')); if (on) b.classList.add('on'); tap(); }));
    chipGroup('fin-feel'); chipGroup('fin-ctx');
    // long-press the ring → length nudge for the rest of the session (§ 6.4)
    let lp = 0;
    $('st-ringbtn').addEventListener('pointerdown', () => { lp = setTimeout(() => { lp = -1; $('nudge').classList.add('on'); }, 550); });
    ['pointerup', 'pointerleave', 'pointercancel'].forEach(e => $('st-ringbtn').addEventListener(e, () => { if (lp > 0) clearTimeout(lp); }));
    $('st-ringbtn').addEventListener('click', e => { if (lp === -1) { e.stopImmediatePropagation(); lp = 0; } }, true);
    document.querySelectorAll('#nudge [data-m]').forEach(b => b.onclick = () => {
      S.mult = +b.dataset.m; $('nudge').classList.remove('on');
      if (S.phase === 'hold') { const into = holdS(step()) - remaining(); S.endsAt = now() + Math.max(1, holdS(step()) + S.extended - into) * 1000 / speed; }
      ev('extend', { mult: S.mult }); save(); render(true); toast('Holds ' + b.textContent.toLowerCase() + ' for the rest');
    });
    $('nudge').onclick = e => { if (e.target.id === 'nudge') $('nudge').classList.remove('on'); };
    addEventListener('keydown', e => { if (e.code === 'Space') { e.preventDefault(); togglePause(); } if (e.key === 'ArrowRight') skip(); if (e.key === 'ArrowLeft') back(); });

    flush();
    // Resume at a different speed (dev ?speed=N, or a reload): rebase the phase clock
    // from the speed it was saved at, so the time left is preserved, not rescaled.
    if (S.endsAt && !S.paused && S.speed && S.speed !== speed) {
      const left = Math.max(0, (S.endsAt - now()) / 1000 * S.speed);
      S.endsAt = now() + left * 1000 / speed;
    }
    S.speed = speed; save();
    if (!S.startedAt) { S.startedAt = now(); S.mult = 1; }
    if (S.phase === 'done') { finish(); return render(true); }
    if (!S.endsAt) begin('prep');
    else { render(true); if (!S.paused && remaining() <= 0) { /* loop catches up */ } }
    // first interaction unlocks audio + wake lock on iOS
    const unlock = () => { wake(); try { ac = ac || new (window.AudioContext || window.webkitAudioContext)(); ac.resume(); } catch (e) {} removeEventListener('pointerdown', unlock); };
    addEventListener('pointerdown', unlock); wake();
    requestAnimationFrame(loop);
  }
  boot();
})();
