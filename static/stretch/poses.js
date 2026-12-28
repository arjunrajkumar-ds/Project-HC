/* poses.js — shared pose data + forward kinematics for the stretch figure (PLAN § 15).
 *
 * One source of truth for BOTH renderers: rig3d.js (three.js, MT "solid" look) and
 * pose_svg.js (high-fidelity anatomy plate). A pose is a set of angles in DEGREES:
 *
 *   root:  pitch (+ = lean forward; 90 = face-down horizontal, -90 = lying on back), yaw, roll
 *   spine: flex (+ = fold forward, split lumbar 40% / thorax 60%), twist (+ = chest turns to fighter's left)
 *   neck:  nflex (+ = chin down), ntilt (+ = ear to left shoulder), nturn
 *   legs:  lhip/rhip = [flex, abd]   flex + = thigh forward from hanging; abd + = outward
 *          lknee/rknee = flex (0 straight, + = heel toward glute)
 *   arms:  lsh/rsh = [flex, abd]     flex + = arm forward/up from hanging (180 = overhead)
 *          lel/rel = flex
 *   view:  [az, el] camera degrees (az 90 = see the fighter's left side)
 *   hl:    target areas to highlight; side comes from the step (L/R/both)
 *   breath: which param breathes during a hold (default 'flex'), amp in degrees
 *
 * Frame: +y up, +z forward (toward the opponent), +x = fighter's LEFT. Poses are authored
 * for the LEFT side; mirror() produces the right. FK grounds the figure on its lowest point.
 */
(function (root) {
  'use strict';
  const D = Math.PI / 180;
  const LEN = { lumbar: .22, thorax: .30, neck: .09, head: .115, shW: .19, hipW: .10,
                up: .29, fore: .27, hand: .08, thigh: .44, shin: .43, foot: .17 };

  const BASE = {
    standing:  { lsh: [0, 8], rsh: [0, 8], lel: 8, rel: 8, view: [35, 8] },
    kneeling:  { lhip: [90, 4], lknee: 90, rhip: [-15, 4], rknee: 75, lsh: [0, 10], rsh: [0, 10], view: [90, 6] },
    seated:    { lhip: [90, 6], rhip: [90, 6], lsh: [-25, 14], rsh: [-25, 14], lel: 0, rel: 0, view: [55, 14] },
    supine:    { pitch: -90, lhip: [0, 4], rhip: [0, 4], lsh: [10, 18], rsh: [10, 18], view: [90, 30] },
    prone:     { pitch: 10, view: [70, 12] },
    quadruped: { pitch: 90, lhip: [90, 6], rhip: [90, 6], lknee: 90, rknee: 90, lsh: [90, 4], rsh: [90, 4], view: [90, 8] },
  };

  // slug → [base, overrides]. Slugs match stretch_moves.slug (seed). Authored LEFT side.
  const P = {
    jump_rope_light_skip:                 ['standing', { lknee: 14, rknee: 14, lhip: [8, 4], rhip: [8, 4], lsh: [18, 22], rsh: [18, 22], lel: 75, rel: 75, hl: ['calves_ankles'], breath: 'bounce' }],
    ankle_rocks_knee_to_wall_motion:      ['standing', { lhip: [32, 2], lknee: 62, rhip: [-14, 2], rknee: 6, flex: 8, lsh: [70, 6], rsh: [70, 6], lel: 30, rel: 30, view: [90, 6], hl: ['calves_ankles'], breath: 'lknee', amp: 10 }],
    arm_circles_cross_body_swings:        ['standing', { lsh: [10, 90], rsh: [10, 90], lel: 0, rel: 0, view: [0, 6], hl: ['shoulders'], breath: 'lsh', amp: 20 }],
    neck_cars_slow_circles:               ['standing', { ntilt: 28, nflex: 10, view: [0, 4], hl: ['neck'], breath: 'ntilt', amp: 10 }],
    wrist_circles_rocks:                  ['standing', { lsh: [80, 10], rsh: [80, 10], lel: 70, rel: 70, view: [40, 10], hl: ['wrists'] }],
    thoracic_rotations_standing_guard_up: ['standing', { twist: 42, lsh: [45, 16], rsh: [45, 16], lel: 125, rel: 125, view: [10, 14], hl: ['t_spine'], breath: 'twist', amp: 14 }],
    leg_swings_front_to_back:             ['standing', { lhip: [68, 2], lknee: 6, rsh: [6, 60], lsh: [30, 10], view: [90, 4], hl: ['hamstrings', 'hip_flexors'], breath: 'lhip', amp: 26 }],
    leg_swings_side_to_side:              ['standing', { lhip: [6, 44], lknee: 4, rsh: [70, 6], view: [0, 4], hl: ['adductors'], breath: 'labd', amp: 16 }],
    walking_lunge_with_rotation:          ['standing', { lhip: [82, 4], lknee: 92, rhip: [-28, 4], rknee: 84, twist: 40, lsh: [80, 10], rsh: [80, 10], lel: 20, rel: 20, view: [60, 10], hl: ['hip_flexors', 'glutes', 't_spine'] }],
    hip_openers_gate_swings_knee_circles: ['standing', { lhip: [88, 52], lknee: 92, lsh: [20, 30], rsh: [20, 30], lel: 90, rel: 90, view: [20, 8], hl: ['adductors', 'glutes'], breath: 'labd', amp: 14 }],
    cossack_squat_shifts:                 ['standing', { lhip: [70, 38], lknee: 116, rhip: [6, 52], rknee: 0, flex: 28, lsh: [80, 8], rsh: [80, 8], lel: 40, rel: 40, view: [0, 8], hl: ['adductors'] }],
    teep_kick_rehearsal_50_speed:         ['standing', { lhip: [92, 2], lknee: 26, rhip: [0, 2], rknee: 10, flex: -12, lsh: [40, 14], rsh: [40, 14], lel: 120, rel: 120, view: [90, 6], hl: ['hip_flexors', 'hamstrings'] }],
    standing_quad_stretch:                ['standing', { lhip: [-16, 4], lknee: 150, lsh: [-34, 10], lel: 4, rsh: [6, 40], view: [90, 6], hl: ['quads', 'hip_flexors'] }],
    standing_calf_stretch_wall:           ['standing', { pitch: 14, lhip: [24, 2], lknee: 30, rhip: [-24, 2], rknee: 0, lsh: [82, 8], rsh: [82, 8], lel: 10, rel: 10, view: [90, 6], hl: ['calves_ankles'], side: 'r' }],
    doorway_wall_chest_shoulder_stretch:  ['standing', { lsh: [-20, 90], lel: 90, twist: -18, view: [-20, 12], hl: ['shoulders'] }],
    upper_trap_neck_side_stretch:         ['standing', { ntilt: -38, rsh: [20, 150], rel: 120, view: [0, 4], hl: ['neck'], side: 'l' }],
    wrist_flexor_extensor_stretch:        ['standing', { lsh: [90, 4], lel: 0, rsh: [72, 8], rel: 62, view: [70, 10], hl: ['wrists'] }],
    half_kneeling_hip_flexor_stretch:     ['kneeling', { rhip: [-26, 4], rknee: 64, lhip: [96, 4], lknee: 96, pitch: -4, lsh: [168, 10], rsh: [168, 10], lel: 4, rel: 4, hl: ['hip_flexors'], side: 'r', breath: 'pitch', amp: 3 }],
    half_kneeling_hamstring_stretch:      ['kneeling', { lhip: [56, 4], lknee: 0, rhip: [0, 4], rknee: 90, pitch: 34, flex: 8, lsh: [40, 8], rsh: [40, 8], hl: ['hamstrings'] }],
    seated_butterfly:                     ['seated', { lhip: [80, 64], rhip: [80, 64], lknee: 140, rknee: 140, flex: 26, lsh: [46, 14], rsh: [46, 14], lel: 30, rel: 30, view: [20, 18], hl: ['adductors'] }],
    supine_figure_4:                      ['supine', { lhip: [92, 44], lknee: 98, rhip: [72, 4], rknee: 88, lsh: [40, 12], rsh: [40, 12], lel: 40, rel: 40, view: [60, 40], hl: ['glutes'] }],
    supine_twist:                         ['supine', { roll: -34, lhip: [86, -36], lknee: 88, rhip: [0, 4], lsh: [10, 90], rsh: [10, 90], view: [20, 60], hl: ['t_spine', 'lower_back'] }],
    child_s_pose_with_side_reach:         ['quadruped', { pitch: 82, flex: 6, lhip: [150, 14], rhip: [150, 14], lknee: 140, rknee: 140, lsh: [172, 6], rsh: [172, 18], lel: 0, rel: 0, twist: 8, hl: ['lats', 'lower_back'], side: 'r' }],
    cat_cow:                              ['quadruped', { flex: -14, nflex: -10, hl: ['lower_back', 't_spine'], breath: 'flex', amp: 22 }],
    thread_the_needle:                    ['quadruped', { roll: 18, twist: -38, lsh: [90, -64], lel: 0, pitch: 96, hl: ['t_spine', 'shoulders'] }],
    quadruped_wrist_stretch_series:       ['quadruped', { pitch: 74, lsh: [74, 6], rsh: [74, 6], hl: ['wrists'], breath: 'pitch', amp: 6 }],
    adductor_rock_backs_frog_rocks:       ['quadruped', { lhip: [90, 62], rhip: [90, 62], lknee: 90, rknee: 90, pitch: 88, view: [20, 30], hl: ['adductors'], breath: 'pitch', amp: 10 }],
    low_lunge_hip_flexor_couch_style_option: ['kneeling', { lhip: [104, 4], lknee: 104, rhip: [-42, 4], rknee: 48, pitch: -6, lsh: [20, 10], rsh: [20, 10], hl: ['hip_flexors', 'quads'], side: 'r' }],
    half_split_hamstring:                 ['kneeling', { lhip: [66, 2], lknee: 0, rhip: [0, 4], rknee: 90, pitch: 40, flex: 12, lsh: [60, 8], rsh: [60, 8], hl: ['hamstrings'] }],
    n90_90_hip_switches:                  ['seated', { lhip: [90, 46], lknee: 92, rhip: [8, 76], rknee: 92, lsh: [-42, 18], rsh: [-42, 18], view: [10, 30], hl: ['glutes'], breath: 'labd', amp: 10 }],
    n90_90_hold_front_leg_lean:           ['seated', { lhip: [90, 46], lknee: 92, rhip: [8, 76], rknee: 92, pitch: 32, flex: 10, lsh: [60, 14], rsh: [60, 14], view: [10, 30], hl: ['glutes'] }],
    pigeon_or_90_90_rear_leg_hold:        ['prone', { lhip: [86, 30], lknee: 112, rhip: [-86, 4], rknee: 0, pitch: 8, lsh: [24, 12], rsh: [24, 12], view: [55, 18], hl: ['glutes', 'hip_flexors'] }],
    seated_straddle_centre_split_prep:    ['seated', { lhip: [90, 52], rhip: [90, 52], lknee: 0, rknee: 0, pitch: 30, flex: 10, lsh: [64, 14], rsh: [64, 14], view: [10, 34], hl: ['adductors', 'hamstrings'] }],
    supine_hamstring_with_strap:          ['supine', { lhip: [88, 2], lknee: 0, rhip: [0, 4], lsh: [86, 6], rsh: [86, 6], lel: 22, rel: 22, hl: ['hamstrings'] }],
    supine_neck_release_diaphragmatic_breathing: ['supine', { lhip: [46, 6], rhip: [46, 6], lknee: 92, rknee: 92, ntilt: 18, lsh: [8, 24], rsh: [8, 24], view: [70, 46], hl: ['neck'] }],
  };
  // seed slugs starting with a digit are stored as e.g. "90_90_hip_switches"; map them.
  P['90_90_hip_switches'] = P.n90_90_hip_switches;
  P['90_90_hold_front_leg_lean'] = P.n90_90_hold_front_leg_lean;

  const KEYS = ['pitch', 'yaw', 'roll', 'flex', 'twist', 'nflex', 'ntilt', 'nturn', 'lknee', 'rknee', 'lel', 'rel'];
  const PAIRS = ['lhip', 'rhip', 'lsh', 'rsh'];

  function blank() {
    const o = { lhip: [0, 4], rhip: [0, 4], lsh: [0, 8], rsh: [0, 8] };
    KEYS.forEach(k => { o[k] = 0; });
    o.view = [35, 8];
    o.hl = [];
    return o;
  }

  function build(slug, fallbackPosition, fallbackAreas) {
    const def = P[slug];
    const base = def ? def[0] : (fallbackPosition || 'standing');
    const o = Object.assign(blank(), clone(BASE[base] || {}), def ? clone(def[1]) : {});
    if (!def && fallbackAreas) o.hl = fallbackAreas.slice();
    o.base = base;
    o.known = !!def;
    return o;
  }
  function clone(x) { return JSON.parse(JSON.stringify(x)); }

  function mirror(p) {
    const m = clone(p);
    [['lhip', 'rhip'], ['lsh', 'rsh'], ['lknee', 'rknee'], ['lel', 'rel']].forEach(([a, b]) => { m[a] = clone(p[b]); m[b] = clone(p[a]); });
    m.twist = -p.twist; m.roll = -p.roll; m.yaw = -p.yaw; m.ntilt = -p.ntilt; m.nturn = -p.nturn;
    m.view = [-(p.view[0]), p.view[1]];
    if (p.side) m.side = p.side === 'l' ? 'r' : 'l';
    if (p.breath === 'lknee') m.breath = 'rknee';
    if (p.breath === 'lhip') m.breath = 'rhip';
    if (p.breath === 'lsh') m.breath = 'rsh';
    if (p.breath === 'labd') m.breath = 'rabd';
    return m;
  }

  // pose for a stretch step: {slug, side:'L'|'R'|'both', position, areas:[{area,weight}]}
  function forStep(step) {
    const areas = (step.areas || []).filter(a => a.weight >= 1).map(a => a.area);
    let p = build(step.slug, step.position, areas);
    if (step.side === 'R') p = mirror(p);
    // which limb side to highlight: the pose may say the target is on the other leg (e.g. back leg)
    const s = p.side || (step.side === 'R' ? 'r' : step.side === 'L' ? 'l' : 'both');
    p.hlSide = step.side === 'both' && !P[step.slug]?.[1]?.side ? 'both' : s;
    return p;
  }

  function lerp(a, b, t) {
    const o = clone(b);
    KEYS.forEach(k => { o[k] = (a[k] || 0) + ((b[k] || 0) - (a[k] || 0)) * t; });
    PAIRS.forEach(k => { o[k] = [a[k][0] + (b[k][0] - a[k][0]) * t, a[k][1] + (b[k][1] - a[k][1]) * t]; });
    o.view = [a.view[0] + (b.view[0] - a.view[0]) * t, a.view[1] + (b.view[1] - a.view[1]) * t];
    return o;
  }

  // breathing: phase 0..1 over a 10 s cycle (4 in / 6 out) → small offset on one param
  function breathe(p, phase) {
    const o = clone(p);
    const inhale = 0.4;
    const s = phase < inhale ? Math.sin((phase / inhale) * Math.PI / 2) : Math.cos(((phase - inhale) / (1 - inhale)) * Math.PI / 2);
    const amp = p.amp == null ? 2.2 : p.amp;
    const key = p.breath || 'flex';
    const v = (1 - s) * amp; // exhale → sink deeper
    if (key === 'bounce') { o.lknee += v * 4; o.rknee += v * 4; return o; }
    if (key === 'labd') { o.lhip = [o.lhip[0], o.lhip[1] + v]; return o; }
    if (key === 'rabd') { o.rhip = [o.rhip[0], o.rhip[1] + v]; return o; }
    if (PAIRS.indexOf(key) >= 0) { o[key] = [o[key][0] + v, o[key][1]]; return o; }
    o[key] = (o[key] || 0) + v;
    return o;
  }

  // ── forward kinematics ──────────────────────────────────────────────
  function rx(v, a) { const c = Math.cos(a), s = Math.sin(a); return [v[0], v[1] * c - v[2] * s, v[1] * s + v[2] * c]; }
  function ry(v, a) { const c = Math.cos(a), s = Math.sin(a); return [v[0] * c + v[2] * s, v[1], -v[0] * s + v[2] * c]; }
  function rz(v, a) { const c = Math.cos(a), s = Math.sin(a); return [v[0] * c - v[1] * s, v[0] * s + v[1] * c, v[2]]; }
  function add(a, b, k) { k = k == null ? 1 : k; return [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k]; }
  function frame(v, rot) { return rot.reduce((acc, f) => f(acc), v); }

  // limb direction in a local frame: hang straight down, swing forward by flex, outward by abd (sign = side)
  function limbDir(flex, abd, sign) { return rz(rx([0, -1, 0], -flex * D), sign * abd * D); }

  function fk(p) {
    const R = [v => rz(v, (p.roll || 0) * D), v => rx(v, (p.pitch || 0) * D), v => ry(v, (p.yaw || 0) * D)];
    const W = v => frame(v, R);
    const pelvis = [0, 0, 0];
    const lumbarRot = v => rx(v, (p.flex || 0) * .4 * D);
    const thoraxRot = v => ry(rx(v, (p.flex || 0) * D), (p.twist || 0) * D);
    const lumbar = add(pelvis, W(lumbarRot([0, LEN.lumbar, 0])));
    const chest = add(lumbar, W(thoraxRot([0, LEN.thorax, 0])));
    const T = v => W(thoraxRot(v));
    const neckDir = T(rz(rx([0, 1, 0], (p.nflex || 0) * D), -(p.ntilt || 0) * D));
    const neckTop = add(chest, neckDir, LEN.neck);
    const head = add(neckTop, neckDir, LEN.head);
    const J = { pelvis, lumbar, chest, neckTop, head };
    J.seat = add(pelvis, W([0, -.09, -.02]));
    [['l', 1], ['r', -1]].forEach(([s, sg]) => {
      const sh = add(chest, T([sg * LEN.shW, -.03, 0]));
      const a = p[s + 'sh'];
      const upD = T(limbDir(a[0], a[1], sg));
      const el = add(sh, upD, LEN.up);
      const foD = T(limbDir(a[0] + (p[s + 'el'] || 0), a[1], sg));
      const wr = add(el, foD, LEN.fore);
      const hand = add(wr, foD, LEN.hand);
      const hip = add(pelvis, W([sg * LEN.hipW, -.04, 0]));
      const h = p[s + 'hip'];
      const thD = W(limbDir(h[0], h[1], sg));
      const kn = add(hip, thD, LEN.thigh);
      const shD = W(limbDir(h[0] - (p[s + 'knee'] || 0), h[1], sg));
      const an = add(kn, shD, LEN.shin);
      // foot: roughly perpendicular to the shin, pointing forward in the leg's plane
      const fwd = W(limbDir(h[0] - (p[s + 'knee'] || 0) + 90, h[1], sg));
      const toe = add(add(an, shD, .03), fwd, LEN.foot);
      Object.assign(J, { [s + 'Sh']: sh, [s + 'El']: el, [s + 'Wr']: wr, [s + 'Hand']: hand,
                         [s + 'Hip']: hip, [s + 'Kn']: kn, [s + 'An']: an, [s + 'Toe']: toe });
    });
    // ground on the lowest contact (feet, knees, hands, seat, back, head)
    let minY = Infinity;
    Object.keys(J).forEach(k => { const r = k === 'head' ? LEN.head * .9 : (k === 'chest' || k === 'lumbar' ? .09 : .035); minY = Math.min(minY, J[k][1] - r); });
    Object.keys(J).forEach(k => { J[k] = [J[k][0], J[k][1] - minY, J[k][2]]; });
    return J;
  }

  // segments: [from, to, r0, r1, region]
  const SEGMENTS = [
    ['pelvis', 'lumbar', .105, .095, 'core'], ['lumbar', 'chest', .1, .12, 'torso'], ['chest', 'neckTop', .045, .04, 'neck'],
    ['lSh', 'lEl', .05, .04, 'lUp'], ['lEl', 'lWr', .038, .028, 'lFore'], ['lWr', 'lHand', .03, .026, 'lHand'],
    ['rSh', 'rEl', .05, .04, 'rUp'], ['rEl', 'rWr', .038, .028, 'rFore'], ['rWr', 'rHand', .03, .026, 'rHand'],
    ['lHip', 'lKn', .075, .05, 'lThigh'], ['lKn', 'lAn', .05, .032, 'lShin'], ['lAn', 'lToe', .032, .026, 'lFoot'],
    ['rHip', 'rKn', .075, .05, 'rThigh'], ['rKn', 'rAn', .05, .032, 'rShin'], ['rAn', 'rToe', .032, .026, 'rFoot'],
    ['lSh', 'rSh', .05, .05, 'yoke'], ['lHip', 'rHip', .085, .085, 'hips'],
  ];

  // area → regions per side
  const AREA_REGIONS = {
    neck: ['neck'], shoulders: ['#Up', 'yoke'], t_spine: ['torso'], lats: ['torso', '#Up'], wrists: ['#Fore', '#Hand'],
    lower_back: ['core'], hip_flexors: ['#Thigh', 'hips'], glutes: ['hips', 'core'], adductors: ['#Thigh'],
    hamstrings: ['#Thigh'], quads: ['#Thigh'], calves_ankles: ['#Shin', '#Foot'],
  };
  const AREA_LABEL = { neck: 'Neck', shoulders: 'Shoulder', t_spine: 'T-spine', lats: 'Lats', wrists: 'Forearm', lower_back: 'Low back',
                       hip_flexors: 'Hip flexor', glutes: 'Glute', adductors: 'Adductor', hamstrings: 'Hamstring', quads: 'Quad', calves_ankles: 'Calf' };

  function highlightRegions(p) {
    const out = new Set();
    const sides = p.hlSide === 'both' ? ['l', 'r'] : [p.hlSide || 'l'];
    (p.hl || []).forEach(a => (AREA_REGIONS[a] || []).forEach(r => {
      if (r[0] === '#') sides.forEach(s => out.add(s + r.slice(1))); else out.add(r);
    }));
    return out;
  }

  root.StretchPose = { BASE, P, LEN, SEGMENTS, AREA_LABEL, build, forStep, mirror, lerp, breathe, fk, highlightRegions, known: s => !!P[s] };
})(window);
