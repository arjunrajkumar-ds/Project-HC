"""
test_home_uplift.py — the Today screen's cockpit uplift (17 Dec 2026)
=====================================================================
static/css/home_uplift.css + static/js/home_motion.js. What must hold:

  * the header is two rows and never scrolls sideways (B55: 320–414 px);
  * every panel reveals once — on-screen ones at load, the rest as they
    scroll in — and nothing can stay hidden: with home_motion.js blocked the
    page shows everything after the inline safety timer;
  * the radial numbers count up and END on the server's value, and a live
    update from the food logger mid-count wins over the count;
  * gilt (gold = earned) only on goal progress at 100 %, never on the
    top-contributor leader (always 100 %) or calories past the goal;
  * reduced motion: no movement and no count-up, just a quick fade;
  * no console errors.

Run:
    python3 -m tests.browser.test_home_uplift
"""
import time
from datetime import datetime

from tests.browser.harness import Harness, check, db, done


def seed_food(kcal, prot):
    """One logged food entry today for profile 1 (the radials' source)."""
    c = db()
    cols = {r['name'] for r in c.execute("PRAGMA table_info(food_log)")}
    if not cols:
        c.close()
        return False
    today = datetime.now().strftime('%Y-%m-%d')
    row = {'profile_id': 1, 'date': today, 'name': 'Test meal', 'calories': kcal, 'protein_g': prot,
           'carbs_g': 10, 'fat_g': 5, 'meal_type': 'lunch'}
    row = {k: v for k, v in row.items() if k in cols}
    c.execute("INSERT INTO food_log (%s) VALUES (%s)" % (', '.join(row), ', '.join('?' * len(row))), list(row.values()))
    c.commit()
    c.close()
    return True


def main():
    with Harness() as h:
        seeded = seed_food(1234, 61)

        print("\n[header]")
        p = h.open('/', wait_ms=300)
        rows = p.evaluate("document.querySelectorAll('.dash-header.hu-hd > .hu-row').length")
        check("the header is two rows", rows == 2, rows)
        for w in (320, 360, 390, 414):
            p.set_viewport_size({'width': w, 'height': 844}); p.wait_for_timeout(150)
            sw = p.evaluate("[document.documentElement.scrollWidth, innerWidth]")
            check("no sideways scroll at %d px (B55)" % w, sw[0] <= sw[1], sw)
        p.set_viewport_size({'width': 390, 'height': 844})
        p.close()

        print("\n[entrance]")
        h.new_context(reduced_motion='no-preference')
        # Every value the calorie number shows, from the moment the DOM exists.
        h.ctx.add_init_script("""window.__calHist = [];
            document.addEventListener('readystatechange', () => {
              if(document.readyState !== 'interactive') return;
              const el = document.getElementById('tr-cal-val'); if(!el) return;
              __calHist.push(el.textContent);
              new MutationObserver(() => __calHist.push(el.textContent))
                .observe(el, {childList: true, characterData: true, subtree: true}); });""")
        p = h.open('/', wait_ms=1600)
        hist = p.evaluate("window.__calHist || []")
        st = p.evaluate("""(() => { const c = [...document.querySelectorAll('.hu-rv')];
            return {total: c.length, onscreen: c.filter(x => x.getBoundingClientRect().top < innerHeight).length,
                    shownOn: c.filter(x => x.getBoundingClientRect().top < innerHeight && x.classList.contains('hu-in')).length,
                    hiddenBelow: c.filter(x => x.getBoundingClientRect().top >= innerHeight && !x.classList.contains('hu-in')).length,
                    val: (document.getElementById('tr-cal-val') || {}).textContent}; })()""")
        check("panels are armed for an entrance", st['total'] >= 4, st)
        check("every on-screen panel has revealed", st['onscreen'] > 0 and st['shownOn'] == st['onscreen'], st)
        check("panels below the fold wait for the scroll", st['hiddenBelow'] > 0, st)
        if seeded:
            mids = [x for x in hist if x not in ('1,234',)]
            check("the calorie number counts up through intermediate values", len(set(mids)) >= 3, hist[:12])
            nums = [int(x.replace(',', '')) for x in hist[1:] if x.replace(',', '').isdigit()]
            check("…rising, never overshooting", nums == sorted(nums) and max(nums or [0]) <= 1234, nums[:12])
            check("…and ends exactly on the server's value", st['val'] == '1,234', st['val'])
        p.evaluate("window.scrollTo(0, document.body.scrollHeight)"); p.wait_for_timeout(900)
        p.evaluate("window.scrollTo(0, 0)"); p.wait_for_timeout(300)
        left = p.evaluate("[...document.querySelectorAll('.hu-rv')].filter(x => !x.classList.contains('hu-in')).length")
        check("scrolling through reveals every panel", left == 0, left)
        op = p.evaluate("Math.min(...[...document.querySelectorAll('.hu-rv')].map(x => +getComputedStyle(x).opacity))")
        check("…and all end fully opaque", op == 1, op)

        print("\n[a live update mid-count wins]")
        p.close()
        # The food logger repaints 150 ms after the DOM is ready: inside the
        # 800 ms count-up, which must then stand down rather than finish on 1,234.
        h.new_context(reduced_motion='no-preference')
        # (_trPrev reset: the logger's repaint lands at once instead of tweening
        # 700 ms, which would outlast the count-up and win either way.)
        h.ctx.add_init_script("""document.addEventListener('DOMContentLoaded', () =>
            setTimeout(() => { window._trPrev = {}; window.macroBarUpdate && window.macroBarUpdate(2500, 2200, 170, 168); }, 150));""")
        p = h.open('/', wait_ms=1500)
        v = p.evaluate("document.getElementById('tr-cal-val').textContent")
        check("the logger's value (2,500) is not overwritten by the count-up", v.replace(',', '') == '2500', v)
        gilt = p.evaluate("""[...document.querySelectorAll('.hu-full')].map(e => e.id || e.className)""")
        check("calories past the goal do not turn gilt", not any('tr-cal' in g for g in gilt), gilt)
        check("protein at 101 % does (earned)", any('tr-prot' in g or 'tr-ring' in g for g in gilt), gilt)
        tc = p.evaluate("[...document.querySelectorAll('#top-contrib .hu-full')].length")
        check("the top-contributor leader (always 100 %) is never gilt", tc == 0, tc)
        p.close()

        print("\n[safety: motion script blocked]")
        h.new_context(reduced_motion='no-preference')
        page = h.ctx.new_page()
        page.route('**/static/js/home_motion.js*', lambda r: r.abort())
        page.goto(h.base + '/'); page.wait_for_timeout(3000)
        armed = page.evaluate("document.documentElement.classList.contains('hu-arm')")
        check("with home_motion.js blocked, the arm is dropped and panels show", armed is False)
        op = page.evaluate("Math.min(...[...document.querySelectorAll('.hv-card')].map(x => +getComputedStyle(x).opacity))")
        check("…every panel is fully visible", op == 1, op)
        page.close()

        print("\n[safety: motion script throws]")
        h.new_context(reduced_motion='no-preference')
        h.ctx.add_init_script("window.IntersectionObserver = function(){ throw new Error('boom'); };")
        page = h.ctx.new_page()
        page.goto(h.base + '/'); page.wait_for_timeout(1200)
        check("if init throws, the arm is dropped at once",
              page.evaluate("document.documentElement.classList.contains('hu-arm')") is False)
        page.close()

        print("\n[reduced motion]")
        h.new_context(reduced_motion='reduce')
        p = h.open('/', wait_ms=0)
        early = p.evaluate("""async () => { await new Promise(r => setTimeout(r, 40));
            const c = document.querySelector('.hv-card');
            return [(document.getElementById('tr-cal-val') || {}).textContent, getComputedStyle(c).transform]; }""")
        if seeded:
            check("no count-up: the number is final at once", early[0] == '1,234', early)
        p.wait_for_timeout(600)
        tf = p.evaluate("[...new Set([...document.querySelectorAll('.hu-rv')].map(x => getComputedStyle(x).transform))]")
        check("no panel moves (transform none)", tf == ['none'], tf)
        check("no console errors on home", not h.console_errors, h.console_errors[:3])
        p.close()
    done()


if __name__ == '__main__':
    time.tzset() if hasattr(time, 'tzset') else None
    main()
