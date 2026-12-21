"""
test_fatigue_visuals.py — recovery strips, load radar, check-ins, scheme editor (20 Dec 2026)
=============================================================================================
  * Home: the Recovery card draws one strip per group with one crosshair that
    reads every group at the hour under the finger; tapping a group name opens
    fresh / normal / sore, which saves a check-in (D69) and redraws the row.
  * Train cockpit: the load radar replaces the W-01 clocks. The knob looks
    ahead (drag, arrows, Home / End) without wrapping past 12 o'clock; a tap
    anywhere else opens the load sheet.
  * Train group picker: each group row carries the same three chips; a chip
    saves the check-in without picking the group.
  * Exercise bank: a scheme thumb per row opens the editor (D70); toggling,
    saving, resetting and the 3-rung minimum all round-trip to the server; a
    tier change warns what it does to the ladder before Save.

Run:
    python3 -m tests.browser.test_fatigue_visuals
"""
import json

from gymtracker import fatigue as fz

from tests.browser.harness import Harness, check, done, ex_id, reset_gym, db

GROUPS6 = {'chest', 'back', 'legs', 'shoulders', 'arms', 'core'}


def _load_shoulders(h):
    """Four working OHP sets six hours ago: shoulders loaded, the rest fresh."""
    ohp = ex_id('BB Overhead Press')
    for i in range(4):
        h.log(ohp, 50, 5, minutes_ago=360 - i * 3)
    return ohp


def _clear_checkins():
    fz.ensure_schema()
    c = db()
    c.execute("DELETE FROM gym_checkins")
    c.commit()
    c.close()


def home_strips(h):
    print("\n[home] recovery strips")
    reset_gym(); _clear_checkins()
    c = db()
    c.execute("INSERT OR IGNORE INTO profile_capabilities (profile_id, capability_key) VALUES (1, 'gym_panels')")
    c.commit(); c.close()
    _load_shoulders(h)
    h.new_context()
    p = h.open('/')
    nxt = p.evaluate("(r => { if (!r) return null; let n = r.nextElementSibling; while (n && !n.classList.contains('hv-card')) n = n.nextElementSibling; "
                     "return n ? n.textContent.replace(/\\s+/g, ' ').slice(0, 60) : ''; })(document.getElementById('rs'))")
    check("the Recovery card is on Home, directly above This week", nxt is not None and 'This week' in nxt, nxt)
    rows = p.evaluate("[...document.querySelectorAll('#rs .rs-row')].map(r => r.dataset.g)")
    check("one strip per group (6)", set(rows) == GROUPS6 and len(rows) == 6, rows)
    st = p.evaluate("document.querySelector('#rs .rs-row[data-g=\"shoulders\"] .rs-st').textContent")
    check("shoulders, worked 6 h ago, carry load", 'load' in st and 'load 0' not in st, st)
    p.locator('#rs').scroll_into_view_if_needed(); p.wait_for_timeout(150)
    box = p.locator('#rs .rs-row[data-g="legs"] .rs-sv').bounding_box()
    p.mouse.move(box['x'] + box['width'] * 0.3, box['y'] + box['height'] / 2)
    p.wait_for_timeout(150)
    tip = p.evaluate("(t => [t.classList.contains('on'), t.textContent])(document.getElementById('rs-tip'))")
    check("the crosshair shows a tooltip reading every group", tip[0] and all(g in tip[1] for g in ('Chest', 'Shoulders', 'Core')), tip)
    xh = p.evaluate("[...document.querySelectorAll('#rs .rs-xh')].map(l => l.getAttribute('opacity'))")
    check("…with the crosshair drawn on every strip at once", len(xh) == 6 and all(o == '1' for o in xh), xh)
    p.mouse.move(5, 5); p.wait_for_timeout(100)

    btn = '#rs .rs-row[data-g="shoulders"] .rs-g'
    # D72: no bare "check in" under every name; only an answer or "due" shows there.
    check("a group name carries no 'check in' label", 'check in' not in p.text_content('#rs').lower())
    p.click(btn); p.wait_for_timeout(250)
    check("tapping it opens the three chips", p.get_attribute(btn, 'aria-expanded') == 'true'
          and p.evaluate("document.getElementById('rs-ci-shoulders').classList.contains('on')"))
    p.click('#rs-ci-shoulders button.sore'); p.wait_for_timeout(700)
    check("SORE saves a check-in on the server", fz.checkins().get('shoulders') == 'sore', fz.checkins())
    check("…the row says sore and the drain shift", 'sore' in p.text_content(btn)
          and '+15%' in p.text_content('#rs .rs-row[data-g="shoulders"] .rs-st'), p.text_content('#rs .rs-row[data-g="shoulders"] .rs-st'))
    check("…and the chip is pressed", p.get_attribute('#rs-ci-shoulders button.sore', 'aria-pressed') == 'true')
    p.click('#rs-ci-shoulders button.sore'); p.wait_for_timeout(700)
    check("tapping SORE again clears it", 'shoulders' not in fz.checkins() and 'sore' not in p.text_content(btn), fz.checkins())
    p.click('#rs-ci-shoulders button.normal'); p.wait_for_timeout(700)
    check("NORMAL is stored too (no drain shift shown)", fz.checkins().get('shoulders') == 'normal'
          and '%' not in p.text_content('#rs .rs-row[data-g="shoulders"] .rs-st'))
    row = fz.checkin_log()[0]
    check("…with the model's snapshot for learning", row['model_load'] is not None and row['hours_since_t1'] is not None, row)
    check("no console errors", not h.console_errors, h.console_errors[:3])
    c = db()
    c.execute("DELETE FROM profile_capabilities WHERE profile_id = 1 AND capability_key = 'gym_panels'")
    c.commit(); c.close()


def radar(h):
    print("\n[train] load radar")
    reset_gym(); _clear_checkins()
    _load_shoulders(h)
    h.new_context()
    p = h.open('/train?ui=cockpit')
    p.evaluate("ckDeck(false)"); p.wait_for_timeout(300)        # the live session opens the deck over the dashboard
    txt = p.evaluate("document.getElementById('ck-clocks').textContent")
    check("the radar replaces the W-01 clocks", 'Load radar' in txt and p.evaluate("!!document.querySelector('#ck-clocks svg .ck-rd-knob')"), txt[:120])
    check("every group is labelled on the radar (SHLDR, never SHOUL)",
          all(n in txt for n in ('CHEST', 'BACK', 'LEGS', 'SHLDR', 'ARMS', 'CORE')) and 'SHOUL' not in txt, txt[:300])
    knob = '#ck-clocks .ck-rd-knob'
    check("the knob is a slider at now", p.get_attribute(knob, 'role') == 'slider' and p.get_attribute(knob, 'aria-valuenow') == '0')
    ro0 = p.text_content('#ck-rd-ro')
    p.focus(knob); p.keyboard.press('ArrowRight'); p.keyboard.press('PageUp')
    check("arrows and PageUp step the look-ahead (1 h, 6 h)", p.get_attribute(knob, 'aria-valuenow') == '7', p.get_attribute(knob, 'aria-valuenow'))
    check("…the readout switches from live to 'if you rest'", 'live' in ro0.lower() and 'if you rest' in p.text_content('#ck-rd-ro').lower(),
          (ro0, p.text_content('#ck-rd-ro')))
    check("…and focus stays on the knob after the repaint", p.evaluate("document.activeElement && document.activeElement.classList.contains('ck-rd-knob')"))
    p.keyboard.press('End')
    check("End jumps to +48 h", p.get_attribute(knob, 'aria-valuenow') == '48')
    p.keyboard.press('Home')
    check("Home returns to now", p.get_attribute(knob, 'aria-valuenow') == '0')

    p.locator('#ck-clocks svg').scroll_into_view_if_needed(); p.wait_for_timeout(150)
    svg = p.locator('#ck-clocks svg').bounding_box()
    sc = svg['width'] / 340.0
    cx, cy = svg['x'] + 170 * sc, svg['y'] + 170 * sc
    kb = p.locator(knob).bounding_box()
    p.mouse.move(kb['x'] + kb['width'] / 2, kb['y'] + kb['height'] / 2)
    p.mouse.down()
    import math
    for a in range(0, 95, 5):                          # sweep clockwise to 3 o'clock (12 h)
        r = math.radians(a - 90)
        p.mouse.move(cx + math.cos(r) * 110 * sc, cy + math.sin(r) * 110 * sc)
    p.mouse.up(); p.wait_for_timeout(100)
    v = int(p.get_attribute(knob, 'aria-valuenow'))
    check("dragging the knob to 3 o'clock looks 12 h ahead", 11 <= v <= 13, 'v=%s' % v)
    p.keyboard.press('ArrowRight')
    check("…and the knob keeps focus after the drag, so keys carry on from there",
          int(p.get_attribute(knob, 'aria-valuenow')) == v + 1, p.get_attribute(knob, 'aria-valuenow'))
    lab = p.evaluate("""[...document.querySelectorAll('#ck-rd text.ck-rd-st, #ck-rd text.ck-rd-nm')].map(e => { const b = e.getBBox();
        const nx = Math.max(b.x, Math.min(170, b.x + b.width)), ny = Math.max(b.y, Math.min(170, b.y + b.height));
        return [e.textContent, Math.hypot(nx - 170, ny - 170), b.x, b.x + b.width]; })""")
    check("B83: no group label touches a bezel arc (all clear of r 119) or leaves the 340 box",
          len(lab) == 12 and all(d >= 119 and x0 >= 0 and x1 <= 340 for _, d, x0, x1 in lab), [(t, round(d), round(x0), round(x1)) for t, d, x0, x1 in lab])
    order = p.evaluate("(s => { const k = [...s.children].findIndex(e => e.tagName === 'circle' && e.getAttribute('r') === '127'); "
                       "const t = [...s.children].findIndex(e => e.classList && e.classList.contains('ck-rd-st')); return [k, t]; })(document.getElementById('ck-rd'))")
    check("B83: the look-ahead track is drawn under the labels (it used to erase their edges)", 0 <= order[0] < order[1], order)
    p.focus(knob); p.keyboard.press('End'); p.keyboard.press('ArrowLeft'); p.keyboard.press('ArrowLeft')
    check("set-up: the knob sits at +46 h", p.get_attribute(knob, 'aria-valuenow') == '46', p.get_attribute(knob, 'aria-valuenow'))
    kb = p.locator(knob).bounding_box()
    p.mouse.move(kb['x'] + kb['width'] / 2, kb['y'] + kb['height'] / 2)
    p.mouse.down()
    for a in (350, 355, 0, 5, 10, 20):                 # through 12 o'clock: pins at 48, no wrap to 0
        r = math.radians(a - 90)
        p.mouse.move(cx + math.cos(r) * 110 * sc, cy + math.sin(r) * 110 * sc)
    p.mouse.up(); p.wait_for_timeout(100)
    check("dragging through 12 o'clock pins at +48 h (no wrap)", p.get_attribute(knob, 'aria-valuenow') == '48', p.get_attribute(knob, 'aria-valuenow'))

    p.mouse.click(cx, cy); p.wait_for_timeout(900)
    check("a tap on the radar (not the knob) opens the load sheet", p.evaluate("!!document.getElementById('cy-fzs')"))
    check("…which loads the series", 'Could not' not in (p.text_content('#cy-fzs-c') or '') and p.evaluate("!!document.querySelector('#cy-fzs-c svg')"))
    check("no console errors", not h.console_errors, h.console_errors[:3])


def picker_chips(h):
    print("\n[train] check-in chips in the T1 group picker")
    reset_gym(); _clear_checkins()
    h.new_context()
    p = h.open('/train?ui=cockpit')
    p.evaluate("cySkTap('g0')")
    p.wait_for_selector('#cy-sks .cy-feel3', timeout=3000)
    n = p.evaluate("[document.querySelectorAll('#cy-sks .cy-sks-row').length, document.querySelectorAll('#cy-sks .cy-sks-row .cy-feel3').length]")
    check("every group row has fresh / normal / sore", n[0] >= 4 and n[0] == n[1], n)
    sore = "#cy-sks button[onclick^=\"cyFeel('legs','sore'\"]"
    p.click(sore); p.wait_for_timeout(900)
    check("SORE on legs saves the check-in", fz.checkins().get('legs') == 'sore', fz.checkins())
    check("…without picking legs or closing the sheet",
          p.evaluate("!!document.getElementById('cy-sks')") and not p.evaluate(
              "[...document.querySelectorAll('#cy-sks .cy-sks-row.on')].some(r => r.querySelector(\"button[onclick^=\\\"cyFeel('legs'\\\"]\"))"))
    check("…and the chip shows pressed after the refresh", p.get_attribute(sore, 'aria-pressed') == 'true')
    p.click(sore); p.wait_for_timeout(900)
    check("tapping it again clears it", 'legs' not in fz.checkins(), fz.checkins())
    check("no console errors", not h.console_errors, h.console_errors[:3])


def bank_editor(h):
    print("\n[bank] per-exercise scheme editor")
    reset_gym()
    ohp = ex_id('BB Overhead Press')
    c = db()
    c.execute("UPDATE gym_exercises SET engagement = json_remove(engagement, '$.schemes') WHERE id = ?", (ohp,))
    c.commit(); c.close()
    h.new_context()
    p = h.open('/exercise-db')
    thumb = '.ex-sc[data-sc="%d"]' % ohp
    tag = '[data-custom="%d"]' % ohp
    check("each ladder row has a scheme thumb; no 'Own ladder' tag yet",
          p.locator(thumb).count() == 1 and p.evaluate("s => document.querySelector(s).hidden", tag))
    p.evaluate("s => { const g = document.querySelector(s).closest('.g-group'); if (!g.classList.contains('open')) g.querySelector('.g-head').click(); }", thumb)
    p.wait_for_timeout(250)
    p.click(thumb); p.wait_for_timeout(450)
    check("the thumb opens the editor sheet", p.evaluate("document.getElementById('sc-sheet').classList.contains('on')")
          and p.get_attribute('#sc-sheet', 'aria-hidden') == 'false')
    check("…showing the 13 T1 rungs on", p.locator('#sc-in .sc-c.on').count() == 13, p.locator('#sc-in .sc-c.on').count())
    check("…with Save off until something changes", p.is_disabled('#sc-save'))
    p.click('#sc-in .sc-c[aria-label^="2×10"]'); p.wait_for_timeout(100)
    imp = p.text_content('#sc-in .sc-imp')
    check("adding 2×10 says what changes", '+ 2×10' in imp and not p.is_disabled('#sc-save'), imp)
    p.click('#sc-save'); p.wait_for_timeout(700)
    eng = json.loads(db().execute("SELECT engagement FROM gym_exercises WHERE id = ?", (ohp,)).fetchone()[0])
    check("Save stores the exercise's own ladder", '2×10' in (eng.get('schemes') or []) and len(eng['schemes']) == 14, eng)
    check("…closes the sheet and shows the 'Own ladder' tag",
          not p.evaluate("document.getElementById('sc-sheet').classList.contains('on')") and not p.evaluate("s => document.querySelector(s).hidden", tag))
    check("…returning focus to the thumb", p.evaluate("s => document.activeElement === document.querySelector(s)", thumb))

    p.click(thumb); p.wait_for_timeout(450)
    check("reopened, the header says own ladder", 'own ladder' in p.text_content('#sc-in .sc-hd'))
    p.evaluate("scDraft = new Set(['3×5', '4×5']); scRender()")
    check("under 3 rungs: Save is off, with the reason",
          p.is_disabled('#sc-save') and 'Keep at least 3' in p.text_content('#sc-in .sc-imp'))
    p.click('#sc-in .sc-btns button:not(.pri)'); p.wait_for_timeout(100)
    check("Reset puts back the T1 default", p.locator('#sc-in .sc-c.on').count() == 13 and not p.is_disabled('#sc-save'))
    p.click('#sc-save'); p.wait_for_timeout(700)
    eng = json.loads(db().execute("SELECT engagement FROM gym_exercises WHERE id = ?", (ohp,)).fetchone()[0])
    check("…and saving it removes the override", 'schemes' not in eng and p.evaluate("s => document.querySelector(s).hidden", tag), eng)

    p.click(thumb); p.wait_for_timeout(450)
    p.keyboard.press('Escape'); p.wait_for_timeout(300)
    check("Esc closes the editor", not p.evaluate("document.getElementById('sc-sheet').classList.contains('on')"))

    p.evaluate("id => { const s = document.getElementById('ed-tier-' + id); s.value = '2'; s.dispatchEvent(new Event('change')); }", ohp)
    w = p.evaluate("id => (e => [e.hidden, e.textContent])(document.getElementById('ed-warn-' + id))", ohp)
    check("changing tier warns before Save (default ladder, and mastery 3 → 5)", not w[0] and 'T1 → T2' in w[1] and 'mastery (3 → 5' in w[1], w)
    p.evaluate("id => { const s = document.getElementById('ed-tier-' + id); s.value = '4'; s.dispatchEvent(new Event('change')); }", ohp)
    w = p.evaluate("id => document.getElementById('ed-warn-' + id).textContent", ohp)
    check("…and T4 says it has no ladder", 'no scheme ladder' in w, w)
    p.evaluate("id => { const s = document.getElementById('ed-tier-' + id); s.value = '1'; s.dispatchEvent(new Event('change')); }", ohp)
    check("…and setting it back hides the warning", p.evaluate("id => document.getElementById('ed-warn-' + id).hidden", ohp))
    check("no console errors", not h.console_errors, h.console_errors[:3])


def main():
    with Harness() as h:
        for f in (home_strips, radar, picker_chips, bank_editor):
            try:
                f(h)
            except Exception as e:                       # one broken section shouldn't hide the rest
                check("%s ran to the end" % f.__name__, False, repr(e)[:300])
    done()


if __name__ == '__main__':
    main()
