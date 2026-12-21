"""
test_home_v3.py — Home enhancements in the browser (D72, 22 Dec 2026)
=====================================================================
  * an empty food day shows one "Log <meal>" prompt; opening a meal shows only
    that section; no empty donut, no empty Top contributors
  * the macro cards read pace (a tick and a label), not the % a third time
  * Recovery: a summary line heads the card and folds the strips away when
    every group is ready; the check-in is asked only of groups worked in the
    last 48 h; a cycle group past 48 h is tagged due
  * Today's session sits at the top of the gym section and links to Train
  * Close to mastery opens the full ladder grid on demand
  * the entrance plays once per training day
  * nothing overflows the 390 px viewport

Run:
    python3 -m tests.browser.test_home_v3
"""
from gymtracker import fatigue as fz

from tests.browser.harness import Harness, check, done, ex_id, reset_gym, db


def _caps(on):
    c = db()
    if on:
        c.execute("INSERT OR IGNORE INTO profile_capabilities (profile_id, capability_key) VALUES (1, 'gym_panels')")
    else:
        c.execute("DELETE FROM profile_capabilities WHERE profile_id = 1 AND capability_key = 'gym_panels'")
    c.commit()
    c.close()


def _clear():
    reset_gym()
    fz.ensure_schema()
    c = db()
    c.execute("DELETE FROM gym_checkins")
    c.execute("DELETE FROM food_log")
    c.commit()
    c.close()


def food_and_macros(h):
    print("\n[food] an empty day is one prompt")
    _clear()
    h.new_context()
    p = h.open('/')
    meal = p.evaluate("document.querySelector('.fl-start-go').lastChild.textContent.trim()")
    check("one 'Log <meal>' button", meal.startswith('Log '), meal)
    check("…plus chips for the other three meals", p.evaluate("document.querySelectorAll('.fl-start-chip').length") == 3)
    vis = p.evaluate("[...document.querySelectorAll('#fl-grid .fl-col')].filter(c => getComputedStyle(c).display !== 'none').length")
    check("no empty meal sections on screen", vis == 0, vis)
    check("no empty donut", p.evaluate("document.querySelector('.hv-mb').hidden") is True)
    check("no empty Top contributors", p.evaluate("!document.getElementById('top-contrib')"))
    p.click('.fl-start-go'); p.wait_for_timeout(200)
    shown = p.evaluate("[...document.querySelectorAll('#fl-grid .fl-col')].filter(c => getComputedStyle(c).display !== 'none').map(c => c.dataset.meal)")
    check("tapping it opens just that meal", len(shown) == 1 and meal.lower().endswith(shown[0]), shown)
    check("…with the input focused", p.evaluate("document.activeElement && document.activeElement.classList.contains('fl-name-input')"))
    check("…and the prompt steps aside", p.evaluate("getComputedStyle(document.querySelector('.fl-start')).display") == 'none')

    print("\n[macros] the bar reads pace")
    lab = p.evaluate("document.getElementById('tr-cal-pct').textContent")
    check("calorie label is a pace word, not a %", '%' not in lab and lab != '', lab)
    check("protein label too", '%' not in p.evaluate("document.getElementById('tr-prot-pct').textContent"))
    check("carbs / fat are visible on a phone", p.evaluate("getComputedStyle(document.querySelector('.tr-sub')).display") != 'none')
    check("nothing overflows 390 px", p.evaluate("document.scrollingElement.scrollWidth <= innerWidth + 1"),
          p.evaluate("[document.scrollingElement.scrollWidth, innerWidth]"))
    check("no console errors", not h.console_errors, h.console_errors[:3])


def recovery(h):
    print("\n[recovery] summary, targeted check-in, due")
    _clear()
    _caps(True)
    ohp = ex_id('BB Overhead Press')
    for i in range(4):
        h.log(ohp, 50, 5, minutes_ago=360 - i * 3)
    h.new_context()
    p = h.open('/')
    nxt = p.evaluate("(t => { let n = t && t.nextElementSibling; while (n && !n.classList.contains('hv-card')) n = n.nextElementSibling; return n && n.id; })"
                     "(document.getElementById('ts'))")
    check("Today's session heads the gym section, right above Recovery", nxt == 'rs', nxt)
    check("…and starts a session in Train", p.get_attribute('#ts .ts-go', 'href') == '/train')
    sm = p.text_content('#rs-sum')
    check("summary names what is recovering", 'recovering' in sm and 'shoulders' in sm, sm)
    check("strips are open while a group is loaded", p.evaluate("!document.getElementById('rs-body').hidden"))
    asks = p.evaluate("[...document.querySelectorAll('#rs-ask .rs-ask-row')].map(r => [r.dataset.g, r.textContent])")
    check("the check-in is asked of the group worked in the last 48 h only", [a[0] for a in asks] == ['shoulders'], asks)
    check("…in words: 'Shoulders, worked today. How do they feel?'", asks and 'worked today' in asks[0][1] and 'do they feel' in asks[0][1], asks)
    due = p.evaluate("[...document.querySelectorAll('#rs .rs-row')].filter(r => r.querySelector('.rs-g .due')).map(r => r.dataset.g)")
    check("never-trained cycle groups are tagged due; shoulders and arms / core are not", set(due) == {'chest', 'back', 'legs'}, due)
    p.click('#rs-ask .rs-ask-row[data-g="shoulders"] button.sore'); p.wait_for_timeout(700)
    check("a chip in the prompt saves the check-in", fz.checkins().get('shoulders') == 'sore', fz.checkins())
    check("…and the row under the strips says so", 'sore' in p.text_content('#rs .rs-row[data-g="shoulders"] .rs-g'))
    p.click('#rs-sum'); p.wait_for_timeout(150)
    check("the summary folds the strips away", p.evaluate("document.getElementById('rs-body').hidden")
          and p.get_attribute('#rs-sum', 'aria-expanded') == 'false')

    _clear()
    for i in range(3):
        h.log(ohp, 50, 5, minutes_ago=60 * 24 * 3 + i)        # three days ago: recovered, not asked
    p = h.open('/')
    sm = p.text_content('#rs-sum')
    check("all ready: one line, strips folded", 'All recovered' in sm and p.evaluate("document.getElementById('rs-body').hidden"), sm)
    check("…and no check-in prompt", p.evaluate("document.querySelectorAll('#rs-ask .rs-ask-row').length") == 0)
    p.click('#rs-sum'); p.wait_for_timeout(150)
    check("tapping the line shows the strips", not p.evaluate("document.getElementById('rs-body').hidden"))
    check("no console errors", not h.console_errors, h.console_errors[:3])
    _caps(False)


def mastery_and_motion(h):
    print("\n[mastery] near rungs, and the full grid on demand")
    _clear()
    _caps(True)
    ohp = ex_id('BB Overhead Press')
    c = db()
    for k in (9, 5):                                           # two past days of 3×6 at 50 kg: 2 of 3 (T1)
        for j in range(3):
            c.execute("INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, recorded_at) "
                      "VALUES (?, 50, 1, 6, datetime('now', ?))", (ohp, '-%d days' % k))
    c.commit()
    c.close()
    h.new_context(reduced_motion='no-preference')
    p = h.open('/')
    rows = p.evaluate("[...document.querySelectorAll('#cm .cm-row')].map(r => r.getAttribute('aria-label'))")
    check("Close to mastery lists the lift in progress", any('BB Overhead Press' in r for r in rows), rows)
    check("the ladder grid starts folded", p.evaluate("!document.getElementById('sa-more').open"))
    p.click('#cm .cm-more'); p.wait_for_timeout(400)
    check("All ladders opens it", p.evaluate("document.getElementById('sa-more').open"))

    print("\n[motion] the entrance plays once per training day")
    check("first open of the day: armed, and remembered", p.evaluate("document.documentElement.classList.contains('hu-arm')")
          and p.evaluate("!!localStorage.getItem('hu-seen')"))
    p2 = h.open('/', wait_ms=200)
    check("second open: no entrance, cards visible at once", not p2.evaluate("document.documentElement.classList.contains('hu-arm')")
          and p2.evaluate("getComputedStyle(document.getElementById('cm')).opacity") == '1')
    check("no console errors", not h.console_errors, h.console_errors[:3])
    _caps(False)


def main():
    with Harness() as h:
        for f in (food_and_macros, recovery, mastery_and_motion):
            try:
                f(h)
            except Exception as e:                       # one broken section shouldn't hide the rest
                check("%s ran to the end" % f.__name__, False, repr(e)[:300])
    done()


if __name__ == '__main__':
    main()
