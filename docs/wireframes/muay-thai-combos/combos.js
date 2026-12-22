/* MT combos — strike vocabulary, shorthand parser, strike glyphs and the seed library.
 *   MT.STRIKES[code]            {code, name, short, side:'lead'|'rear'|null, limb, call, dur:[out,hold,back] ms}
 *   MT.parse('1 2 rk')          → {codes:['1','2','RK'], bad:[]}   (aliases, commas, ›, case-insensitive)
 *   MT.glyph(code, {size})      → inline SVG (currentColor). Lead = open glove/foot, rear = filled.
 *   MT.COMBOS                   seed library (the two existing combos keep their exercise ids 62/63)
 *   MT.defaultTiming(codes)     impact-to-impact gaps in ms (first = 0)
 * Orthodox: lead = left. Dates are pinned to Sun 20 Dec 2026 so the suggestions read the same every time.
 */
(function(){
  const S = {};
  const def = (code, name, short, side, limb, call, dur, family) => { S[code] = {code, name, short, side, limb, call, dur, family}; };
  //   code   name                 short      side    limb      call           out  hold back   family
  def('1',   'Jab',                'Jab',     'lead', 'hand',   'jab',         [120, 40, 190], 'straight');
  def('2',   'Cross',              'Cross',   'rear', 'hand',   'cross',       [150, 50, 220], 'straight');
  def('3',   'Lead hook',          'Hook',    'lead', 'hand',   'hook',        [170, 40, 230], 'hook');
  def('4',   'Rear hook',          'R hook',  'rear', 'hand',   'rear hook',   [190, 40, 250], 'hook');
  def('5',   'Lead uppercut',      'Upper',   'lead', 'hand',   'upper',       [160, 40, 220], 'upper');
  def('6',   'Rear uppercut',      'R upper', 'rear', 'hand',   'rear upper',  [180, 40, 240], 'upper');
  def('LK',  'Lead roundhouse',    'L kick',  'lead', 'leg',    'kick',        [300, 60, 380], 'kick');
  def('RK',  'Rear roundhouse',    'R kick',  'rear', 'leg',    'rear kick',   [340, 70, 420], 'kick');
  def('LLK', 'Lead low kick',      'L low',   'lead', 'leg',    'low kick',    [280, 50, 340], 'low');
  def('RLK', 'Rear low kick',      'R low',   'rear', 'leg',    'rear low',    [310, 60, 380], 'low');
  def('LT',  'Lead teep',          'Teep',    'lead', 'leg',    'teep',        [240, 60, 330], 'teep');
  def('RT',  'Rear teep',          'R teep',  'rear', 'leg',    'rear teep',   [280, 60, 360], 'teep');
  def('LKN', 'Lead knee',          'L knee',  'lead', 'knee',   'knee',        [250, 60, 320], 'knee');
  def('RKN', 'Rear knee',          'R knee',  'rear', 'knee',   'rear knee',   [270, 70, 340], 'knee');
  def('LE',  'Lead elbow',         'L elbow', 'lead', 'elbow',  'elbow',       [170, 50, 240], 'elbow');
  def('RE',  'Rear elbow',         'R elbow', 'rear', 'elbow',  'rear elbow',  [190, 50, 260], 'elbow');
  def('CHK', 'Check',              'Check',   'lead', 'defence','check',       [200, 120, 260], 'check');
  def('SLP', 'Slip',               'Slip',    null,   'defence','slip',        [190, 80, 220], 'slip');

  const ALIAS = {
    'jab': '1', 'j': '1', 'cross': '2', 'c': '2', 'straight': '2', 'hook': '3', 'lh': '3', 'lead hook': '3', 'rh': '4', 'rear hook': '4',
    'upper': '5', 'uppercut': '5', 'lu': '5', 'ru': '6', 'rear upper': '6', 'rear uppercut': '6',
    'kick': 'RK', 'roundhouse': 'RK', 'rear kick': 'RK', 'rear roundhouse': 'RK', 'lead kick': 'LK', 'switch kick': 'LK',
    'low': 'RLK', 'low kick': 'RLK', 'rear low kick': 'RLK', 'lead low kick': 'LLK', 'll': 'LLK', 'rl': 'RLK',
    'teep': 'LT', 'push kick': 'LT', 'lead teep': 'LT', 'rear teep': 'RT',
    'knee': 'RKN', 'rear knee': 'RKN', 'lead knee': 'LKN', 'kn': 'RKN', 'rkn': 'RKN', 'lkn': 'LKN',
    'elbow': 'RE', 'rear elbow': 'RE', 'lead elbow': 'LE', 'el': 'RE',
    'check': 'CHK', 'ch': 'CHK', 'block': 'CHK', 'slip': 'SLP', 'sl': 'SLP'
  };
  function parse(txt){
    const codes = [], bad = [], toks = [];
    // split on separators first, then greedily join two-word aliases ("rear kick")
    const words = String(txt || '').toLowerCase().replace(/[›>,;+\-–—/|]+/g, ' ').trim().split(/\s+/).filter(Boolean);
    for(let i = 0; i < words.length; i++){
      const two = words[i] + ' ' + (words[i + 1] || ''), w = words[i];
      if(words[i + 1] && ALIAS[two]){ toks.push({raw: two, code: ALIAS[two]}); i++; continue; }
      const up = w.toUpperCase();
      if(S[up]) toks.push({raw: w, code: up});
      else if(ALIAS[w]) toks.push({raw: w, code: ALIAS[w]});
      else if(/^[1-6]{2,}$/.test(w)) w.split('').forEach(d => toks.push({raw: d, code: d}));   // "123" → 1 2 3
      else toks.push({raw: w, code: null});
    }
    toks.forEach(t => t.code ? codes.push(t.code) : bad.push(t.raw));
    return {codes, bad, toks};
  }
  const toShorthand = codes => codes.join(' ');
  const nameOf = codes => codes.map(c => S[c].short).join(' · ');
  const callOf = (codes, n) => codes.slice(0, n == null ? codes.length : n).map(c => S[c].call).join(', ');

  // impact-to-impact gaps. Hands chain fast; anything into or out of a leg needs a reset.
  function defaultTiming(codes){
    return codes.map((c, i) => {
      if(!i) return 0; const a = S[codes[i - 1]], b = S[c];
      const legA = a.limb === 'leg' || a.limb === 'knee', legB = b.limb === 'leg' || b.limb === 'knee';
      if(a.limb === 'defence') return 330;
      if(legA && legB) return 760;
      if(legA) return 560;
      if(legB) return 430;
      if(a.code === b.code) return 240;
      return a.side === b.side ? 330 : 270;
    });
  }

  // ── glyphs: 24×24, currentColor. Lead strikes are open, rear strikes filled. ─
  const P = {
    straight: (f) => `<path d="M2.5 12h10.5" stroke-width="2.2" stroke-linecap="round"/><path d="M9 8.5l3.5 3.5L9 15.5" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" opacity=".55"/><circle cx="17.5" cy="12" r="4.3" ${f}/>`,
    hook: (f) => `<path d="M4 19.5C3.5 11 7.5 7 13 7" stroke-width="2.2" stroke-linecap="round"/><circle cx="17.2" cy="7.2" r="4.1" ${f}/>`,
    upper: (f) => `<path d="M8 21.5C8 16 9.5 12.5 12 10.5" stroke-width="2.2" stroke-linecap="round"/><circle cx="14.6" cy="7" r="4.1" ${f}/>`,
    kick: (f) => `<path d="M4 21l5-7.5L21 9.5" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/><path d="M5 9.5A11 11 0 0 1 16 3.2" stroke-width="1.4" stroke-linecap="round" stroke-dasharray="2 2.4" opacity=".6"/><circle cx="21" cy="9.5" r="1.9" ${f}/>`,
    low: (f) => `<path d="M4 6l5.5 6.5L21 17" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/><path d="M6 20.5A11 11 0 0 0 17 21.5" stroke-width="1.4" stroke-linecap="round" stroke-dasharray="2 2.4" opacity=".6"/><circle cx="21" cy="17" r="1.9" ${f}/>`,
    teep: (f) => `<path d="M3 21l5-7h10" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/><rect x="18.5" y="8.2" width="3" height="10" rx="1.4" ${f}/>`,
    knee: (f) => `<path d="M5 21l10-11-5 9.5" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/><circle cx="15.5" cy="9.5" r="3.3" ${f}/><path d="M19.5 4.5l1.6-1.6M21 9h2M20 13.8l1.6 1.2" stroke-width="1.4" stroke-linecap="round" opacity=".6"/>`,
    elbow: (f) => `<path d="M3.5 16.5L15 8.5 7.5 5" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/><circle cx="15.5" cy="8.6" r="3.1" ${f}/><path d="M19.5 4l1.8-1.4M20.6 9.6h2.2" stroke-width="1.4" stroke-linecap="round" opacity=".6"/>`,
    check: (f) => `<path d="M6 21.5l3-7.5 1-9" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/><path d="M13.5 6.5c3 1.2 5.2 3.6 6 7" stroke-width="2" stroke-linecap="round"/><circle cx="9.6" cy="13.4" r="2.6" ${f}/>`,
    slip: (f) => `<circle cx="8" cy="9" r="4.2" stroke-width="1.4" stroke-dasharray="2.2 2" opacity=".55"/><circle cx="15.5" cy="12.5" r="4.2" ${f}/><path d="M4.5 19.5c3.5 1.8 8 1.8 13-.5" stroke-width="1.6" stroke-linecap="round"/>`
  };
  function glyph(code, o){
    o = o || {}; const s = S[code]; if(!s) return '';
    const filled = s.side === 'rear' || s.family === 'slip';
    const f = filled ? 'fill="currentColor" stroke="none"' : 'fill="none" stroke-width="1.8"';
    return `<svg class="mt-g mt-g-${s.family} ${s.side || ''}" viewBox="0 0 24 24" width="${o.size || 24}" height="${o.size || 24}" fill="none" stroke="currentColor" aria-label="${s.name}">${P[s.family](f)}</svg>`;
  }

  // ── seed library ──────────────────────────────────────────────────────────
  // timing: impact-to-impact ms. `timingSrc` 'video:n' means n pro clips were analysed (pipeline in PLAN §6).
  const C = (id, codes, o) => Object.assign({id, codes, name: o.name || nameOf(codes), tags: [], stance: 'orthodox',
    timing: o.timing || defaultTiming(codes), timingSrc: o.timing ? o.timingSrc : 'default', rounds: 0, history: []}, o);
  const COMBOS = [
    C(70, ['LT', '2', '3'], {name: 'Teep · cross · hook', learned: '2026-12-18', source: 'Thu fundamentals', note: 'Teep to the hip, follow the leg down with the cross. Hook comes as you land.',
      tags: ['kicks', 'boxing'], level: 0, due: '2026-12-20', interval: 0, timing: [0, 540, 170], timingSrc: 'video:3', video: 'clips/teep-cross-hook.mp4', rounds: 1}),
    C(73, ['SLP', '2', '3', 'RLK'], {name: 'Slip · cross · hook · low', learned: '2026-12-16', source: 'Tue night class', note: 'Slip outside the jab. Cross over the top, roll the hook, finish on the low kick.',
      tags: ['counter', 'boxing', 'kicks'], level: 0, due: '2026-12-20', interval: 0, timing: [0, 360, 210, 470], timingSrc: 'video:2', rounds: 2}),
    C(62, ['1', '2', '3'], {name: '1 2 3', learned: '2026-11-18', source: 'Tue night class', note: 'Hands only. Snap back to guard each time.',
      tags: ['boxing'], level: 2, due: '2026-12-17', interval: 4, rounds: 9}),
    C(63, ['1', '2', 'RK'], {name: '1 2 rear roundhouse', learned: '2026-11-18', source: 'Tue night class', note: 'Cross loads the hip — kick off the rotation.',
      tags: ['kicks'], level: 3, due: '2026-12-22', interval: 6, timing: [0, 250, 460], timingSrc: 'video:4', rounds: 14}),
    C(72, ['CHK', 'RK'], {name: 'Check · rear kick', learned: '2026-11-27', source: 'Sat sparring class', note: 'Check, land heavy, kick straight off the landing.',
      tags: ['counter', 'kicks'], level: 2, due: '2026-12-14', interval: 3, rounds: 5}),
    C(71, ['1', '2', 'RKN'], {name: 'Jab · cross · rear knee', learned: '2026-12-04', source: 'Thu fundamentals', note: 'Grab after the cross, pull down into the knee.',
      tags: ['clinch', 'knees'], level: 1, due: '2026-12-19', interval: 2, rounds: 4}),
    C(78, ['LLK', '2', 'RK'], {name: 'Low · cross · kick', learned: '2026-12-09', source: 'Pad session', note: 'Low kick draws the guard down. Cross, then kick high.',
      tags: ['kicks'], level: 1, due: '2026-12-18', interval: 2, rounds: 3}),
    C(74, ['3', 'RE'], {name: 'Hook · rear elbow', learned: '2026-12-11', source: 'Tue night class', note: 'Close range only. The hook turns the head into the elbow.',
      tags: ['elbows', 'clinch'], level: 1, due: '2026-12-21', interval: 3, rounds: 3}),
    C(77, ['2', '3', '2'], {name: 'Cross · hook · cross', learned: '2026-10-16', source: 'Pad session', tags: ['boxing'], level: 4, due: '2026-12-20', interval: 12, rounds: 22}),
    C(75, ['1', '1', '2', 'LK'], {name: 'Double jab · cross · switch kick', learned: '2026-10-30', source: 'Sat sparring class', tags: ['kicks', 'boxing'], level: 4, due: '2026-12-28', interval: 14, rounds: 18}),
    C(76, ['1', 'RT'], {name: 'Jab · rear teep', learned: '2026-11-06', source: 'Thu fundamentals', tags: ['kicks'], level: 5, due: '2027-01-10', interval: 30, rounds: 26})
  ];

  window.MT = Object.assign(window.MT || {}, {STRIKES: S, ALIAS, parse, toShorthand, nameOf, callOf, defaultTiming, glyph, COMBOS,
    PAD: [['1', '2', '3', '4'], ['5', '6', 'SLP', 'CHK'], ['LT', 'RT', 'LK', 'RK'], ['LLK', 'RLK', 'LKN', 'RKN'], ['LE', 'RE']]});
})();
