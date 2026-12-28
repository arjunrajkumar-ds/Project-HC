// tests/js/mt_engine.test.js — the Muay Thai practice engine (static/mt/engine.js)
// Plain node + assert, no deps. Run from the repo:  node tests/js/mt_engine.test.js
// (MT_STATIC=<dir> points it at another copy of static/mt). Wrapped by tests/test_mt_engine.py.
//
// Bugs pinned here (catalogue continues tests/test_regressions_server.py):
//   B84 bagwork skip credited a full 90 s half (6 s of work logged as 90) — live session 20 Dec 2026
//   B85 the workout clock froze while the phone slept (rAF-driven, dt capped at 0.25 s): rounds after
//       the sleep never ended or logged — live session 20 Dec 2026
//   B87 iPhone: the engine's AudioContext was first created outside a tap, so no bells/ticks/clacks
//   B88 a round whose two halves are the same combo ("practise this line") logged one 180 s row and
//       rebuilt the combo twice
//   B89 "skip this half" skipped the whole round
//   B90 halves with 2:00 or 5:00 rounds: dead last 30 s, or three "halves"
//   B93 an exception during catch-up left the engine silent (_quiet stuck true) and could kill the loop
//   B102 combos named in the app's own style ("Jab · rear kick") didn't parse — '·' wasn't a separator, short
//        labels ("R kick") weren't aliases, three-word aliases ("rear low kick") never matched — so a combo
//        added in the databank was silently left off the practice page
// Server-side bugs (B86 B95 B97) are in tests/test_mt_regressions.py.
const assert = require('assert');
const path = require('path');
const DIR = (process.env.MT_STATIC ? path.resolve(process.env.MT_STATIC) : path.resolve(__dirname, '../../static/mt')) + path.sep;

// ── stubs ──
globalThis.window = globalThis;
let spoken = [];
globalThis.speechSynthesis = {cancel(){}, speak(u){ spoken.push(u.text); }};
globalThis.SpeechSynthesisUtterance = function(t){ this.text = t; };
let rafCb = null, ivCb = null;
globalThis.requestAnimationFrame = cb => { rafCb = cb; return 1; };
globalThis.cancelAnimationFrame = () => {};
const realSetInterval = setInterval, realClearInterval = clearInterval;
globalThis.setInterval = (cb) => { ivCb = cb; return 42; };
globalThis.clearInterval = () => {};
globalThis.document = {visibilityState: 'visible', addEventListener(){}, removeEventListener(){}};
let NOW = 1_000_000; const realNow = Date.now; Date.now = () => NOW;

// Web Audio stub that counts contexts (B87)
let ctxMade = 0, srcStarted = 0;
class FakeCtx { constructor(){ ctxMade++; this.state = 'suspended'; this.currentTime = 0; this.destination = {}; this.sampleRate = 44100; }
  resume(){ this.state = 'running'; return Promise.resolve(); }
  createBuffer(){ return {}; }
  createBufferSource(){ return {buffer: null, connect(){}, start(){ srcStarted++; }}; }
  createGain(){ return {gain: {value: 1, setValueAtTime(){}, linearRampToValueAtTime(){}, exponentialRampToValueAtTime(){}}, connect(){}}; }
  createOscillator(){ return {type: '', frequency: {value: 0}, connect(){}, start(){}, stop(){}}; } }
globalThis.AudioContext = FakeCtx;
Object.defineProperty(globalThis, 'navigator', {value: {audioSession: {type: 'auto'}}, configurable: true, writable: true});
globalThis.setTimeout = (cb) => 0;   // bells schedule with setTimeout; never fire them in tests

require(DIR + 'combos.js'); require(DIR + 'engine.js');
const M = window.MT; M.sound = false;

const mk = (id, codes, level) => ({id, codes, name: M.nameOf(codes), learned: '2026-11-01', source: '', tags: [], timing: M.defaultTiming(codes), level, due: '2026-12-20', interval: 0, rounds: 0, history: []});
function seed(list){ M.COMBOS.length = 0; (list || [mk(1, ['1', '2', 'RK'], 0), mk(2, ['1', 'RK'], 1), mk(3, ['2', '3', 'RK'], 2), mk(4, ['LT', '1', '2'], 3), mk(5, ['CHK', 'RK'], 4), mk(6, ['1', '2', '3', 'RLK'], 0)]).forEach(c => M.COMBOS.push(c)); }
const plan = (o) => M.plan(Object.assign({mode: 'blocks', roundS: 180, restS: 90, blockS: 90}, o));
const expectRounds = min => Math.max(1, Math.floor((min * 60 + 90) / 270));

const results = [];
function test(name, fn){ seed(); spoken = []; M._quiet = false; try { fn(); results.push(['PASS', name]); } catch(e){ results.push(['FAIL', name, e.message.split('\n')[0]]); } }

// recorder session (start() hooks the loop; we drive advance directly)
function rec(p){
  const s = new M.Session(p), ev = [];
  s.on('phase', (ph) => ev.push({e: 'phase', ph, ri: s.ri}))
   .on('roundEnd', (r, t) => ev.push({e: 'roundEnd', i: r.i, t}))
   .on('call', (c) => ev.push({e: 'call', t: c.t, id: c.combo.id, block: c.block, prefix: c.prefix, fresh: !!c.fresh}))
   .on('catchup', (dt) => ev.push({e: 'catchup', dt}));
  s.start();
  return {s, ev};
}
const near = (a, b, eps = 1e-6) => Math.abs(a - b) < eps;

// ── plan: blocks ──
test('blocks: round count for 10/15/20/30 min', () => {
  for(const m of [10, 15, 20, 30]){ const p = plan({minutes: m}); assert.strictEqual(p.rounds.length, expectRounds(m), m + ' min'); }
});
test('blocks: each round has 2 combos', () => {
  const p = plan({minutes: 20}); p.rounds.forEach(r => { assert.strictEqual(r.combos.length, 2); assert.strictEqual(r.combo, r.combos[0]); });
});
test('blocks guide: level-0 multi-strike combos laddered, others held every 30 s', () => {
  const p = plan({minutes: 30, guide: true});
  p.rounds.forEach(r => r.combos.forEach((c, j) => {
    const cs = r.calls.filter(x => x.block === j);
    assert(cs.length, 'block has calls');
    assert(cs.every(x => x.combo === c), 'calls use block combo');
    assert.strictEqual(cs.filter(x => x.fresh).length, 1, 'one fresh per block');
    assert(cs[0].fresh && cs[0].t === j * 90, 'fresh first at block start ' + cs[0].t);
    if(c.level === 0 && c.codes.length > 1){
      assert.strictEqual(r.blockModes[j], 'ladder');
      const b = cs.filter(x => x.build).map(x => x.prefix);
      assert.deepStrictEqual(b, c.codes.map((_, k) => k + 1), 'ladder prefixes 1..n');
    } else {
      assert.strictEqual(r.blockModes[j], 'focus');
      cs.forEach((x, k) => { assert.strictEqual(x.t, j * 90 + k * 30); assert.strictEqual(x.prefix, c.codes.length); });
    }
  }));
});
test('blocks: calls never exceed roundS-8', () => {
  for(const g of [false, true]){ const p = plan({minutes: 30, guide: g}); p.rounds.forEach(r => r.calls.forEach(c => assert(c.t <= 180 - 8, 't=' + c.t))); }
});
test('blocks: calls sorted by t within a round', () => {
  const p = plan({minutes: 30, guide: true}); p.rounds.forEach(r => r.calls.forEach((c, k) => { if(k) assert(c.t >= r.calls[k - 1].t, 'order'); }));
});
test('blocks: 1 combo → combos [c,c]', () => {
  seed([mk(9, ['1', '2'], 2)]); const p = plan({minutes: 10}); p.rounds.forEach(r => { assert.strictEqual(r.combos.length, 2); assert.strictEqual(r.combos[0], r.combos[1]); assert.strictEqual(r.combos[0].id, 9); });
});

// ── session timing ──
test('session: ready → round → rest → … → done, roundEnd t=180', () => {
  const p = plan({minutes: 15}), {s, ev} = rec(p), n = p.rounds.length;
  for(let k = 0; k < 4000 && s.phase !== 'done'; k++) s.advance(0.5);
  const phases = ev.filter(e => e.e === 'phase').map(e => e.ph + e.ri);
  const want = ['ready0']; for(let i = 0; i < n; i++){ want.push('round' + i); if(i < n - 1) want.push('rest' + i); } want.push('done' + (n - 1));
  assert.deepStrictEqual(phases, want);
  const ends = ev.filter(e => e.e === 'roundEnd'); assert.strictEqual(ends.length, n); ends.forEach(e => assert(near(e.t, 180, 1e-6), 't=' + e.t));
});
test('session: skip mid-round reports real t (37)', () => {
  const p = plan({minutes: 15}), {s, ev} = rec(p);
  s.advance(10); s.advance(37); assert.strictEqual(s.phase, 'round'); s.skip();
  const e = ev.filter(x => x.e === 'roundEnd'); assert.strictEqual(e.length, 1); assert(near(e[0].t, 37), 't=' + e[0].t); assert.strictEqual(s.phase, 'rest');
});
test('session: skip during rest → next round, no roundEnd', () => {
  const p = plan({minutes: 15}), {s, ev} = rec(p);
  s.advance(10); s.advance(180); assert.strictEqual(s.phase, 'rest'); const before = ev.filter(x => x.e === 'roundEnd').length;
  s.advance(20); s.skip(); assert.strictEqual(s.phase, 'round'); assert.strictEqual(s.ri, 1); assert.strictEqual(ev.filter(x => x.e === 'roundEnd').length, before);
});
test('session: pause freezes loop step (wall clock)', () => {
  const p = plan({minutes: 15}), {s} = rec(p);
  assert(ivCb, 'loop installed an interval');
  NOW += 5000; ivCb(); assert.strictEqual(s.phase, 'ready'); assert(near(s.t, 5, 1e-6), 'ready t=' + s.t);
  s.pause(); NOW += 60000; ivCb(); assert(near(s.t, 5, 1e-6), 'paused t moved: ' + s.t); assert.strictEqual(s.phase, 'ready');
  s.pause(); NOW += 2000; ivCb(); assert(near(s.t, 7, 1e-6), 'resumed t=' + s.t);
  s.stop();
});
test('session: wall-clock step via rAF advances real elapsed', () => {
  const p = plan({minutes: 15}), {s} = rec(p);
  NOW += 3000; rafCb(); assert(near(s.t, 3, 1e-6), 't=' + s.t); s.stop();
});
test('session: advance(0) no-op', () => {
  const p = plan({minutes: 15}), {s, ev} = rec(p); s.advance(10); s.advance(5); const t = s.t, ph = s.phase, n = ev.length;
  s.advance(0); assert.strictEqual(s.t, t); assert.strictEqual(s.phase, ph); assert.strictEqual(ev.filter(e => e.e !== 'call').length, ev.slice(0, n).filter(e => e.e !== 'call').length);
});

// ── catch-up ──
test('catch-up: r1 t=100 + 400 s → rest of r2 at t=50', () => {
  const p = plan({minutes: 30}), {s} = rec(p); s.advance(10); s.advance(100); s.advance(400);
  assert.strictEqual(s.phase, 'rest'); assert.strictEqual(s.ri, 1); assert(near(s.t, 50), 't=' + s.t);
});
test('catch-up: arithmetic for random sleeps; roundEnd 180 exactly once per fully passed round', () => {
  let seedR = 7; const rnd = () => (seedR = (seedR * 9301 + 49297) % 233280) / 233280;
  for(let trial = 0; trial < 40; trial++){
    seed(); const p = plan({minutes: 30}), n = p.rounds.length, {s, ev} = rec(p);
    s.advance(10); const t0 = Math.floor(rnd() * 170); s.advance(t0); const sleep = 3 + rnd() * 1500; s.advance(sleep);
    // expected position on the timeline (round i starts at i*270)
    const T = t0 + sleep, total = n * 180 + (n - 1) * 90;
    if(T >= total){ assert.strictEqual(s.phase, 'done', 'trial ' + trial); }
    else { const i = Math.floor(T / 270), off = T - i * 270;
      if(off < 180){ assert.strictEqual(s.phase, 'round', `trial ${trial} T=${T}`); assert.strictEqual(s.ri, i); assert(near(s.t, off, 1e-6), `t=${s.t} want ${off}`); }
      else { assert.strictEqual(s.phase, 'rest', `trial ${trial} T=${T}`); assert.strictEqual(s.ri, i); assert(near(s.t, off - 180, 1e-6), `t=${s.t} want ${off - 180}`); } }
    const ends = ev.filter(e => e.e === 'roundEnd'), passed = Math.min(n, Math.floor((T + 90) / 270) + (T >= total ? 0 : 0));
    const fullyPassed = [...Array(n).keys()].filter(i => T >= i * 270 + 180).length;
    assert.strictEqual(ends.length, fullyPassed, `trial ${trial}: roundEnds ${ends.length} want ${fullyPassed}`);
    ends.forEach(e => assert(near(e.t, 180, 1e-6), 'roundEnd t=' + e.t));
    assert.strictEqual(new Set(ends.map(e => e.i)).size, ends.length, 'no duplicate roundEnd');
  }
});
test('catch-up: emits catchup when dt>2.5, not otherwise', () => {
  const p = plan({minutes: 15}), {s, ev} = rec(p); s.advance(2.5); assert.strictEqual(ev.filter(e => e.e === 'catchup').length, 0);
  s.advance(2.6); assert.strictEqual(ev.filter(e => e.e === 'catchup').length, 1);
});
test('catch-up: speech suppressed during catch-up; one re-call after', () => {
  M.voice = true; const p = plan({minutes: 30}), {s} = rec(p); s.advance(10); s.advance(1);
  let quietSeen = false; s.on('call', () => { if(M._quiet) quietSeen = true; });
  spoken = []; s.advance(400);
  assert(quietSeen, '_quiet true during catch-up calls');
  assert.strictEqual(M._quiet, false, '_quiet reset');
  assert(spoken.length <= 1, 'spoken during catch-up: ' + JSON.stringify(spoken));
  if(s.phase === 'round') assert.strictEqual(spoken.length, 1, 're-call after catch-up');
});
test('catch-up: lands mid-round → exactly one re-call spoken', () => {
  M.voice = true; const p = plan({minutes: 30}), {s} = rec(p); s.advance(10); s.advance(1); spoken = [];
  s.advance(270 + 40); assert.strictEqual(s.phase, 'round'); assert.strictEqual(s.ri, 1);
  assert.strictEqual(spoken.length, 1, JSON.stringify(spoken));
});
test('catch-up: calls fire in order, block switch at 90', () => {
  const p = plan({minutes: 30, guide: true}), {s, ev} = rec(p); s.advance(10); s.advance(1);
  const from = ev.length; s.advance(800);
  const calls = ev.slice(from).filter(e => e.e === 'call');
  // group by round using roundEnd markers
  let ri = 0, lastT = -1, cur = [];
  for(const e of ev.slice(from)){
    if(e.e === 'roundEnd'){ ri++; lastT = -1; continue; }
    if(e.e !== 'call') continue;
    assert(e.t >= lastT, 'call order within round: ' + e.t + ' < ' + lastT); lastT = e.t;
    if(e.fresh) assert.strictEqual(e.t, e.block * 90, 'fresh at block start');
    assert.strictEqual(e.block, e.t >= 90 ? 1 : 0, 'block index by t ' + e.t);
  }
  assert(calls.length > 5, 'calls fired: ' + calls.length);
});
test('catch-up: done fires once after final round', () => {
  const p = plan({minutes: 15}), {s, ev} = rec(p); s.advance(10); s.advance(5000);
  assert.strictEqual(s.phase, 'done'); assert.strictEqual(ev.filter(e => e.e === 'phase' && e.ph === 'done').length, 1);
  s.advance(100); assert.strictEqual(ev.filter(e => e.e === 'phase' && e.ph === 'done').length, 1);
});
test('edge: huge dt 10000 s ends done without hang', () => {
  const p = plan({minutes: 60}), {s} = rec(p); const t0 = realNow(); s.advance(10000); assert.strictEqual(s.phase, 'done'); assert(realNow() - t0 < 1000);
});
test('edge: huge dt from ready (no prior advance) ends done; roundEnds = rounds', () => {
  const p = plan({minutes: 60}), {s, ev} = rec(p); s.advance(100000);
  assert.strictEqual(s.phase, 'done', 'phase ' + s.phase + ' ri ' + s.ri);
  assert.strictEqual(ev.filter(e => e.e === 'roundEnd').length, p.rounds.length);
});

// ── regressions from the 20 Dec 2026 live session and review ──
test('B87 unlock() creates + resumes the AudioContext synchronously, once', () => {
  assert.strictEqual(typeof M.unlock, 'function', 'MT.unlock missing');
  assert.strictEqual(ctxMade, 0, 'no context may exist before the tap');
  M.unlock();
  assert.strictEqual(ctxMade, 1, 'context made inside the tap'); assert.strictEqual(M.audioUnlocked, true);
  assert(srcStarted >= 1, 'a silent buffer was played to unlock'); assert.strictEqual(navigator.audioSession.type, 'playback');
  M.unlock(); M.sound = true; M.tick(); M.clack(); M.sound = false;
  assert.strictEqual(ctxMade, 1, 'later sounds reuse the unlocked context');
});
test('B84 skip mid-half reports the real seconds (96 s, not 180)', () => {
  const p = plan({minutes: 15}), {s, ev} = rec(p);
  s.advance(10); for(let k = 0; k < 96 * 4; k++) s.advance(.25);   // live ticks, not a catch-up
  assert.strictEqual(s.phase, 'round'); s.skip();
  const e = ev.filter(x => x.e === 'roundEnd'); assert.strictEqual(e.length, 1); assert(near(e[0].t, 96, 1e-6), 'roundEnd t=' + e[0].t);
  const half2 = ev.filter(x => x.e === 'call' && x.fresh && x.block === 1);
  assert.strictEqual(half2.length, 1, 'second half had started at 90'); assert.strictEqual(half2[0].t, 90);
});
test('B85 a 400 s wall-clock jump (phone asleep) catches up through the loop', () => {
  const p = plan({minutes: 30}), {s, ev} = rec(p);
  NOW += 10000; ivCb(); NOW += 100000; ivCb(); assert.strictEqual(s.phase, 'round'); assert(near(s.t, 100, 1e-6), 't=' + s.t);
  const before = ev.filter(x => x.e === 'catchup').length; NOW += 400000; ivCb();
  assert.strictEqual(s.phase, 'rest', 'phase ' + s.phase); assert.strictEqual(s.ri, 1); assert(near(s.t, 50, 1e-6), 't=' + s.t);
  const ends = ev.filter(x => x.e === 'roundEnd'); assert.deepStrictEqual(ends.map(x => x.i), [0, 1]); ends.forEach(x => assert(near(x.t, 180), 't=' + x.t));
  assert.strictEqual(ev.filter(x => x.e === 'catchup').length - before, 1, 'one catchup for the sleep');
  s.stop();
});
test('B85 the loop never caps a frame: one 30 s gap moves the clock 30 s', () => {
  const p = plan({minutes: 15}), {s} = rec(p); NOW += 10000; rafCb(); NOW += 30000; rafCb();
  assert.strictEqual(s.phase, 'round'); assert(near(s.t, 30, 1e-6), 't=' + s.t); s.stop();
});
test('B88 same combo in both halves: fresh calls at 0 and 90, built only in the first', () => {
  seed([mk(9, ['1', '2', 'RK'], 0)]); const p = plan({minutes: 3, guide: true, lineup: [M.COMBOS[0]]}), r = p.rounds[0];
  assert.strictEqual(r.combos[0], r.combos[1], 'both halves are the same combo');
  const fresh = r.calls.filter(c => c.fresh); assert.deepStrictEqual(fresh.map(c => [c.t, c.block]), [[0, 0], [90, 1]]);
  assert(r.calls.filter(c => c.build).every(c => c.block === 0), 'built only in the first half');
  assert(r.calls.some(c => c.build), 'the first half is built');
  assert.deepStrictEqual(r.blockModes, ['ladder', 'focus']);
});
test('B88 …and a session over it fires both halves\' fresh calls (so each half can log)', () => {
  seed([mk(9, ['1', '2', 'RK'], 0)]); const p = plan({minutes: 3, guide: true, lineup: [M.COMBOS[0]]}), {s, ev} = rec(p);
  s.advance(10); s.advance(180);
  assert.deepStrictEqual(ev.filter(x => x.e === 'call' && x.fresh).map(x => x.block), [0, 1]);
});
test('B89 skipBlock() in the first half jumps to the second half, not the round end', () => {
  const p = plan({minutes: 15}), {s, ev} = rec(p);
  assert.strictEqual(typeof s.skipBlock, 'function', 'Session.skipBlock missing');
  s.advance(10); s.advance(6); const w0 = s.worked;
  assert.strictEqual(s.skipBlock(), true);
  assert.strictEqual(s.phase, 'round'); assert.strictEqual(s.ri, 0); assert(near(s.t, 90, 1e-6), 't=' + s.t);
  assert.strictEqual(ev.filter(x => x.e === 'roundEnd').length, 0, 'no roundEnd');
  const f = ev.filter(x => x.e === 'call' && x.fresh && x.block === 1); assert.strictEqual(f.length, 1, 'second half call fired');
  assert(s.worked <= w0 + 1e-6, 'skipped seconds are not counted as worked (' + s.worked + ')');
});
test('B89 skipBlock() in the last half returns false and leaves the round alone', () => {
  const p = plan({minutes: 15}), {s, ev} = rec(p);
  s.advance(10); s.advance(120); assert.strictEqual(s.skipBlock(), false);
  assert.strictEqual(s.phase, 'round'); assert(near(s.t, 120, 1e-6)); assert.strictEqual(ev.filter(x => x.e === 'roundEnd').length, 0);
});
for(const [roundS, starts] of [[120, [0]], [180, [0, 90]], [300, [0, 90, 180]]]){
  test(`B90 ${roundS / 60 | 0}:${String(roundS % 60).padStart(2, '0')} rounds → halves at ${starts.join('/')}; calls run to the end`, () => {
    for(const guide of [false, true]){
      seed(); const p = plan({minutes: 30, roundS, guide});
      p.rounds.forEach(r => {
        assert.strictEqual(r.combos.length, starts.length, 'halves per round');
        assert.deepStrictEqual(r.calls.filter(c => c.fresh).map(c => c.t), starts, 'fresh starts');
        r.calls.forEach(c => { assert(c.t < roundS, 'call at ' + c.t); assert.strictEqual(c.block, starts.filter(s0 => s0 <= c.t).length - 1, 'block of t=' + c.t); });
        const last = Math.max(...r.calls.map(c => c.t)); assert(last >= roundS - 30 - 8, `calls stop at ${last}, round ${roundS}`);
      });
    }
  });
}
test('B93 a throwing roundEnd handler during catch-up: _quiet resets and time keeps moving', () => {
  const p = plan({minutes: 30}), {s, ev} = rec(p); let thrown = 0;
  s.on('roundEnd', () => { if(!thrown++) throw new Error('handler blew up (expected in this test)'); });
  const realErr = console.error; console.error = () => {};
  NOW += 10000; ivCb(); NOW += 100000; ivCb();
  NOW += 400000; try { ivCb(); } catch(e){ /* the loop step should swallow this */ }
  assert(thrown >= 1, 'the handler ran');   // rounds 1 and 2 both end during the catch-up; only the first throws assert.strictEqual(M._quiet, false, '_quiet stuck true');
  NOW += 1000; try { ivCb(); } catch(e){}
  // 10 ready + 100 + 400 + 1 = r1 at 101 → +400 → rest of r2 at 50 → +1 = 51
  console.error = realErr;
  const r0 = ev.filter(x => x.e === 'roundEnd' && x.i === 0).length;
  assert.strictEqual(r0, 1, 'round 1 ended ' + r0 + ' times (each roundEnd logs a half → double logging)');
  assert.strictEqual(s.phase, 'rest', 'phase ' + s.phase + ' r' + s.ri + ' t=' + s.t + ' (slept time lost)'); assert.strictEqual(s.ri, 1); assert(near(s.t, 51, 1e-6), 't=' + s.t);
  s.stop();
});
test('B93 a throwing handler inside advance() still resets _quiet (finally)', () => {
  const p = plan({minutes: 30}), {s} = rec(p); s.advance(10); s.advance(1);
  s.on('call', () => { throw new Error('call handler blew up'); });
  try { s.advance(300); } catch(e){}
  assert.strictEqual(M._quiet, false, '_quiet stuck true');
});

// ── parser (B102) ──
test('B102 names written with · parse (databank-style names)', () => {
  const cases = {'Jab · rear kick': ['1', 'RK'], 'Jab · cross · hook · low kick': ['1', '2', '3', 'RLK'], 'Check · rear kick': ['CHK', 'RK'],
    'Slip · cross · hook': ['SLP', '2', '3'], 'Teep · jab · cross': ['LT', '1', '2'], '1 2 rear roundhouse': ['1', '2', 'RK']};
  for(const [t, want] of Object.entries(cases)){ const r = M.parse(t); assert.deepStrictEqual(r.bad, [], t + ' bad ' + r.bad); assert.deepStrictEqual(r.codes, want, t); }
});
test('B102 three-word aliases match whole ("rear low kick", "lead low kick")', () => {
  assert.deepStrictEqual(M.parse('rear low kick').codes, ['RLK']); assert.deepStrictEqual(M.parse('lead low kick, 2').codes, ['LLK', '2']);
});
test('B102 every generated name parses back to its strikes (nameOf ∘ parse round-trip)', () => {
  const codes = Object.keys(M.STRIKES); let fails = [];
  for(const a of codes) for(const b of codes){ const r = M.parse(M.nameOf([a, b])); if(r.bad.length || r.codes.join() !== a + ',' + b) fails.push(M.nameOf([a, b])); }
  assert.strictEqual(fails.length, 0, fails.slice(0, 4).join(' | '));
});
test('B102 unknown words are still reported', () => { const r = M.parse('jab bogus cross'); assert.deepStrictEqual(r.bad, ['bogus']); assert.deepStrictEqual(r.codes, ['1', '2']); });

// ── report ──
results.forEach(r => console.log(r[0], '-', r[1], r[2] ? '\n     ' + r[2] : ''));
const f = results.filter(r => r[0] === 'FAIL').length; console.log(`\n${results.length - f}/${results.length} passed`);
process.exit(f ? 1 : 0);
