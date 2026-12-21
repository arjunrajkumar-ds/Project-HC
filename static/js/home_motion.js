/* home_motion.js — the Today screen's entrance, once per training day (D72).
 *
 * The inline head script arms it (<html>.hu-arm) only on the first open of a
 * training day; every later open shows the page as it is, at once. Home is a
 * screen you check many times a day, so the entrance is a greeting, not a
 * toll. The earned (gilt) state is kept current either way.
 *
 *  - each panel reveals once as it scrolls into view (one entrance per panel,
 *    short non-uniform stagger for the ones already on screen);
 *  - the two radials draw from empty to their value and their numbers count up;
 *  - bars grow in (CSS, keyed off .hu-in), week-board LEDs light column by column;
 *  - a bar or radial at 100 % turns gilt (earned).
 *
 * Nothing here is needed to read the page. <html>.hu-arm (set inline in the
 * head, before first paint) is what hides panels until they reveal; a safety
 * timer (script never ran), a try/catch (script threw) and the
 * no-IntersectionObserver path reveal everything, so a failure can never leave
 * the page blank. Reduced motion: a plain fade, no
 * draw, no count-up.
 */
(function () {
  var root = document.documentElement;
  var RM = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;

  function earned() {
    // Only goal progress can be earned: weekly-summary rows and the radials'
    // bars. (A top-contributor bar is a share of the leader, so #1 is always 100 %.)
    document.querySelectorAll('body.hu .ws-row .hv-track i, body.hu .tr-pct .hv-track i').forEach(function (i) {
      var w = parseFloat(i.style.width), card = i.closest('.tr-card');
      var over = !!(card && card.querySelector('.tr-fill.over'));   // past the calorie goal is not earned
      i.classList.toggle('hu-full', w >= 99.5 && !over);
    });
    ['cal', 'prot'].forEach(function (k) {
      var bar = document.getElementById('tr-' + k + '-bar'), ring = document.getElementById('tr-' + k);
      if (bar && ring) ring.closest('.tr-ring').classList.toggle('hu-full', parseFloat(bar.style.width) >= 99.5 && !ring.classList.contains('over'));
    });
  }

  // Count a number up to the value the server rendered. Aborts if anything
  // else (the food logger's macroBarUpdate) writes the element meanwhile.
  function countUp(el, ms) {
    if (!el) return;
    var txt = el.textContent, target = parseFloat(txt.replace(/,/g, ''));
    if (!(target > 0) || RM) return;
    var t0 = null, last = null, comma = txt.indexOf(',') >= 0;
    function fmt(v) { v = Math.round(v); return comma ? v.toLocaleString('en-US') : String(v); }
    function step(t) {
      if (last !== null && el.textContent !== last) return;     // someone else updated it: theirs wins
      if (t0 === null) t0 = t;
      var p = Math.min(1, (t - t0) / ms), e = 1 - Math.pow(1 - p, 3);
      last = p < 1 ? fmt(target * e) : txt;
      el.textContent = last;
      if (p < 1) requestAnimationFrame(step);
    }
    last = fmt(0); el.textContent = last;
    requestAnimationFrame(step);
  }

  // Radials: start empty, then let the existing dash-offset transition draw them.
  var rings = [];
  function armRings() {
    if (RM) return;
    ['tr-cal', 'tr-prot'].forEach(function (id) {
      var c = document.getElementById(id); if (!c) return;
      var to = c.getAttribute('stroke-dashoffset'), full = c.getAttribute('stroke-dasharray');
      c.style.transition = 'none'; c.style.strokeDashoffset = full;
      rings.push({ c: c, to: to });
    });
  }
  function drawRings(card) {
    rings.forEach(function (r) {
      if (!card.contains(r.c) || r.done) return;
      r.done = true;
      void r.c.getBoundingClientRect();
      r.c.style.transition = 'stroke-dashoffset 700ms cubic-bezier(.3,.7,.2,1) 80ms, stroke .2s';
      // Only if nothing repainted it meanwhile (the food logger owns it after load)
      if (r.c.style.strokeDashoffset === r.c.getAttribute('stroke-dasharray')) r.c.style.strokeDashoffset = r.to;
      setTimeout(function () { r.c.style.transition = ''; }, 900);
    });
    countUp(card.querySelector('#tr-cal-val'), 600);
    countUp(card.querySelector('#tr-prot-val'), 600);
  }

  function reveal(card) {
    if (card.classList.contains('hu-in')) return;
    card.classList.add('hu-in');
    drawRings(card);
  }

  function keepEarned() {
    earned();
    var prev = window.macroBarUpdate;
    if (typeof prev === 'function') {
      window.macroBarUpdate = function () { var r = prev.apply(this, arguments); earned(); return r; };
    }
  }

  function init() {
    if (!root.classList.contains('hu-arm')) { keepEarned(); return; }   // seen today: no entrance
    var cards = [].slice.call(document.querySelectorAll(
      'body.hu .hv-grid > .hv-card, body.hu .hv-grid > .hv-cell, body.hu .sa-card'));
    if (!cards.length) { root.classList.remove('hu-arm'); return; }
    window.__hu = true;
    try { if (root.dataset.huDay) localStorage.setItem('hu-seen', root.dataset.huDay); } catch (e) { /* private mode */ }
    cards.forEach(function (c) { c.classList.add('hu-rv'); });
    // Week board LEDs light by column: tag each cell with its column index.
    document.querySelectorAll('body.hu .tw-cell').forEach(function (cell) {
      var row = cell.parentElement, idx = [].indexOf.call(row.querySelectorAll('.tw-cell'), cell);
      cell.style.setProperty('--hu-col', idx);
    });
    armRings();

    var vh = window.innerHeight, k = 0, delays = [0, 40, 70, 95, 115, 130, 140];
    if (!('IntersectionObserver' in window)) { cards.forEach(reveal); return; }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        io.unobserve(en.target);
        reveal(en.target);
      });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.01 });
    cards.forEach(function (c) {
      var top = c.getBoundingClientRect().top;
      if (top < vh) {                                   // on screen at load: staggered, in reading order
        c.style.setProperty('--hu-dl', (delays[Math.min(k++, delays.length - 1)]) + 'ms');
        requestAnimationFrame(function () { requestAnimationFrame(function () { reveal(c); }); });
      } else {
        io.observe(c);
      }
    });

    // Keep the earned state current as the food logger repaints the radials.
    keepEarned();
  }

  // If anything here throws, show the page as it is rather than leave panels hidden.
  function safeInit() {
    try { init(); } catch (e) { root.classList.remove('hu-arm'); throw e; }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', safeInit);
  else safeInit();
})();
