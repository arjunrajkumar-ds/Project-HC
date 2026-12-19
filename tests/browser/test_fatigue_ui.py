"""
test_fatigue_ui.py — fatigue on /train (20 Dec 2026)
====================================================
  * B77  The group picker's clock was drawn on 40 h: clock() defaulted to 40
         and the picker passed no threshold, while the cycle is 48 h (D55). A
         group 44 h out showed "44h" (due) on the dial but was still 4 h short
         on the server, and the sheet's header said "40 H CLOCK".

Run:
    python3 -m tests.browser.test_fatigue_ui
"""
from tests.browser.harness import Harness, check, done, reset_gym

SHEET_TEXT = "[...document.querySelectorAll('#cy-sks svg text')].map(t => t.textContent).join(' | ')"


def b78_picker_clock(h):
    print("\n[B77] the group picker draws the 48 h clock")
    reset_gym()
    h.new_context()
    p = h.open('/train?ui=cockpit')
    th = p.evaluate("LIVE.program.clock.threshold_h")
    check("the server's cycle is 48 h", th == 48, th)
    # Chest 44 h since its T1 (4 h short), legs 52 h (due), as the phone holds them.
    p.evaluate("Object.assign(LIVE.program.clock.hours, {chest: 44, legs: 52, back: 10, shoulders: 20}); cySkTap('g0')")
    p.wait_for_selector('#cy-sks svg text', timeout=3000)
    txt = p.evaluate(SHEET_TEXT)
    check("B77: 44 h since chest's T1 is 'due in 4h', not due", 'due in 4h' in txt, txt)
    check("B77: 52 h legs is due (shows its age, not a countdown)", 'LEGS | 2d' in txt and 'due in -' not in txt, txt)
    head = p.text_content('#cy-sks') or ''
    check("B77: the sheet header names the 48 h clock", '48 H CLOCK' in head and '40 H' not in head, head[:80])
    check("no console errors", not h.console_errors, h.console_errors[:2])


def main():
    with Harness() as h:
        for f in (b78_picker_clock,):
            try:
                f(h)
            except Exception as e:                       # one broken section shouldn't hide the rest
                check("%s ran to the end" % f.__name__, False, repr(e)[:300])
    done()


if __name__ == '__main__':
    main()
