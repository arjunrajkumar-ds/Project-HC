/* pose_svg.js — high-fidelity "anatomy plate" SVG of a stretch pose (PLAN § 15.2).
 * Same FK as the 3D figure (poses.js), orthographic projection from the pose's view.
 *   StretchSVG.render(svgEl, pose, {labels:true})
 * Tapered limb capsules · target muscle wash + glow · stretch-direction arc · floor line + contact shadow.
 */
(function (root) {
  'use strict';
  const SP = root.StretchPose, D = Math.PI / 180, NS = 'http://www.w3.org/2000/svg';

  function project(J, view) {
    const az = view[0] * D, el = view[1] * D;
    const out = {};
    Object.keys(J).forEach(k => {
      const [x, y, z] = J[k];
      // rotate around y by az (camera orbit), then tilt by el
      const x1 = x * Math.cos(az) - z * Math.sin(az), z1 = x * Math.sin(az) + z * Math.cos(az);
      const y1 = y * Math.cos(el) - z1 * Math.sin(el), d = y * Math.sin(el) + z1 * Math.cos(el);
      out[k] = [x1, -y1, d];
    });
    return out;
  }

  // tapered capsule path between two points with radii r0 → r1
  function capsule(a, b, r0, r1) {
    const dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy) || 1e-6;
    const nx = -dy / L, ny = dx / L, ux = dx / L, uy = dy / L;
    const p = (x, y) => x.toFixed(4) + ' ' + y.toFixed(4);
    // slight belly at 35% of the length for a muscular silhouette
    const m = [a[0] + dx * .35, a[1] + dy * .35], rm = r0 * 1.06;
    return 'M' + p(a[0] + nx * r0, a[1] + ny * r0)
      + ' Q' + p(m[0] + nx * rm * 1.1, m[1] + ny * rm * 1.1) + ' ' + p(b[0] + nx * r1, b[1] + ny * r1)
      + ' A' + r1.toFixed(4) + ' ' + r1.toFixed(4) + ' 0 0 1 ' + p(b[0] - nx * r1, b[1] - ny * r1)
      + ' Q' + p(m[0] - nx * rm * 1.1, m[1] - ny * rm * 1.1) + ' ' + p(a[0] - nx * r0, a[1] - ny * r0)
      + ' A' + r0.toFixed(4) + ' ' + r0.toFixed(4) + ' 0 0 1 ' + p(a[0] + nx * r0, a[1] + ny * r0) + 'Z'
      + (ux, uy, '');
  }

  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(k => e.setAttribute(k, attrs[k]));
    if (parent) parent.appendChild(e);
    return e;
  }

  let uid = 0;
  function render(svg, pose, opt) {
    opt = opt || {};
    const id = 'sp' + (++uid);
    const J = project(SP.fk(pose), pose.view || [35, 8]);
    const hl = SP.highlightRegions(pose);
    // bounds
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    Object.values(J).forEach(([x, y]) => { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); });
    const pad = .22, w = Math.max(x1 - x0, .9) + pad * 2, h = Math.max(y1 - y0, .9) + pad * 2;
    const cx = (x0 + x1) / 2, floorY = Math.max(...['lAn', 'rAn', 'lToe', 'rToe', 'lKn', 'rKn', 'lHand', 'rHand', 'seat', 'head', 'chest']
      .map(k => J[k] ? J[k][1] : -Infinity)) + .03;
    svg.setAttribute('viewBox', [cx - w / 2, y0 - pad, w, h + .06].map(v => v.toFixed(3)).join(' '));
    svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
    while (svg.firstChild) svg.removeChild(svg.firstChild);

    const defs = el('defs', {}, svg);
    const g1 = el('linearGradient', { id: id + 'b', x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
    el('stop', { offset: 0, 'stop-color': '#262b33' }, g1); el('stop', { offset: 1, 'stop-color': '#171a1f' }, g1);
    const g2 = el('linearGradient', { id: id + 'h', x1: 0, y1: 0, x2: 1, y2: 1 }, defs);
    el('stop', { offset: 0, 'stop-color': '#eef2f6', 'stop-opacity': .95 }, g2); el('stop', { offset: 1, 'stop-color': '#9aa6b4', 'stop-opacity': .8 }, g2);
    const f = el('filter', { id: id + 'g', x: '-50%', y: '-50%', width: '200%', height: '200%' }, defs);
    el('feGaussianBlur', { stdDeviation: .028 }, f);
    const sh = el('radialGradient', { id: id + 's' }, defs);
    el('stop', { offset: 0, 'stop-color': '#000', 'stop-opacity': .55 }, sh); el('stop', { offset: 1, 'stop-color': '#000', 'stop-opacity': 0 }, sh);

    // floor + contact shadow
    el('line', { x1: cx - w / 2 + .05, x2: cx + w / 2 - .05, y1: floorY, y2: floorY, stroke: '#3f4651', 'stroke-width': .006 }, svg);
    el('ellipse', { cx: cx, cy: floorY + .004, rx: (x1 - x0) / 2 + .08, ry: .03, fill: 'url(#' + id + 's)' }, svg);

    // draw segments far → near
    const segs = SP.SEGMENTS.filter(s => J[s[0]] && J[s[1]]).map(s => ({ s, d: (J[s[0]][2] + J[s[1]][2]) / 2 }))
      .sort((a, b) => b.d - a.d);
    const body = el('g', { 'stroke-linejoin': 'round' }, svg);
    const glow = el('g', { filter: 'url(#' + id + 'g)', opacity: .7 }, svg);
    segs.forEach(({ s }) => {
      const [a, b, r0, r1, reg] = s;
      const d = capsule(J[a], J[b], r0 * .9, r1 * .9);
      const on = hl.has(reg);
      el('path', { d, fill: on ? 'url(#' + id + 'h)' : 'url(#' + id + 'b)', stroke: on ? '#cdd6e0' : '#2a313a', 'stroke-width': .007 }, body);
      if (on) el('path', { d, fill: '#cdd6e0', opacity: .35 }, glow);
    });
    // head
    const hd = J.head;
    el('circle', { cx: hd[0], cy: hd[1], r: SP.LEN.head * .82, fill: hl.has('neck') ? 'url(#' + id + 'h)' : 'url(#' + id + 'b)', stroke: '#2a313a', 'stroke-width': .007 }, body);
    // joints
    ['lKn', 'rKn', 'lEl', 'rEl', 'lHip', 'rHip', 'lSh', 'rSh'].forEach(k => el('circle', { cx: J[k][0], cy: J[k][1], r: .012, fill: '#0a0b0d', stroke: '#3f4651', 'stroke-width': .004 }, svg));

    // stretch direction arc on the primary target
    if (opt.arrows !== false && pose.hl && pose.hl.length) {
      const reg = Array.from(hl)[0];
      const seg = SP.SEGMENTS.find(s => s[4] === reg);
      if (seg) {
        const a = J[seg[0]], b = J[seg[1]], m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
        const dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy) || 1;
        const nx = -dy / L * .09, ny = dx / L * .09;
        const p0 = [m[0] + nx - dx * .25, m[1] + ny - dy * .25], p1 = [m[0] + nx + dx * .25, m[1] + ny + dy * .25];
        el('path', { d: `M${p0[0]} ${p0[1]} Q${m[0] + nx * 1.7} ${m[1] + ny * 1.7} ${p1[0]} ${p1[1]}`, fill: 'none', stroke: '#cdd6e0',
                     'stroke-width': .007, 'stroke-dasharray': '.022 .016', 'stroke-linecap': 'round', opacity: .85 }, svg);
        const ang = Math.atan2(p1[1] - (m[1] + ny * 1.7), p1[0] - (m[0] + nx * 1.7));
        const ah = .03;
        el('path', { d: `M${p1[0]} ${p1[1]} l${-ah * Math.cos(ang - .5)} ${-ah * Math.sin(ang - .5)} M${p1[0]} ${p1[1]} l${-ah * Math.cos(ang + .5)} ${-ah * Math.sin(ang + .5)}`,
                     stroke: '#cdd6e0', 'stroke-width': .007, 'stroke-linecap': 'round', fill: 'none' }, svg);
        if (opt.labels !== false) {
          const lab = (SP.AREA_LABEL[pose.hl[0]] || '').toUpperCase() + (pose.hlSide && pose.hlSide !== 'both' ? ' · ' + pose.hlSide.toUpperCase() : '');
          const lx = m[0] + nx * 3.2, ly = m[1] + ny * 3.2;
          el('line', { x1: m[0] + nx * 1.9, y1: m[1] + ny * 1.9, x2: lx, y2: ly, stroke: '#6b7480', 'stroke-width': .004 }, svg);
          const t = el('text', { x: lx, y: ly - .012, 'text-anchor': lx > cx ? 'start' : 'end', fill: '#8b93a0',
                                 'font-family': 'JetBrains Mono, monospace', 'font-size': .042, 'letter-spacing': .004 }, svg);
          t.textContent = lab;
        }
      }
    }
    return svg;
  }

  root.StretchSVG = { render };
})(window);
