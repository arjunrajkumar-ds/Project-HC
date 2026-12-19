"""
test_replan.py — back to planning after Start (19 Dec 2026)
===========================================================
Once "Start warm-up" saved the plan there was no way back to the plan
screen: the T1 groups, lifts and primers could only be changed piecemeal
from the hub (and the cockpit rarely shows the hub in phase 1).

  * the cockpit's skeleton header has "↺ Plan"; classic's hub has
    "↺ Back to planning"
  * it reopens the plan screen seeded from the saved plan; Save queues the
    new plan like Start, Cancel drops the edits
  * a T1 that already has sets (or was Finished) can't be changed there: its
    sets belong to it
  * changing the other T1 shows at once, before the server answers (the
    phone's copy used to wait until no slot had sets)
  * in phase 2 "↺ Plan" opens phase 2's own planner instead

Run:
    python3 -m tests.browser.test_replan
"""
from gymtracker import programs

from tests.browser.harness import Harness, check, done, ex_id, ex_where, reset_gym

COCKPIT = '/train?ui=cockpit'
NODE = "#cov-root g.cy-sk-n[onclick*=\"'%s'\"]"
# The plan screen's skeleton text (SVG <text>), and the program as the phone holds it.
SK_TEXT = "[...document.querySelectorAll('#cov-root svg.cy-sk text')].map(t => t.textContent).join(' | ')"


def ids():
    X = {k: ex_id(n) for k, n in {'ohp': 'BB Overhead Press', 'tbar': 'T-Bar Row', 'rdf': 'Rear Delt Fly'}.items()}
    X['legs'] = ex_where("tier = 1 AND muscle_group = 'legs'")
    X['back2'] = ex_where("tier = 1 AND muscle_group = 'back' AND id != ?", (X['tbar'],))
    return X


def plan(X, closed=(), p2=None):
    programs.save_plan({'groups': ['shoulders', 'back'], 'lifts': {'shoulders': X['ohp'], 'back': X['tbar']},
                        'fj': {}, 'skips': [], 'short': [], 'closed': list(closed), 'p2': p2 or {}})


def tuck(p):
    """Tuck the exercise deck away the way a thumb does: tap the dimmed dashboard."""
    if 'ck-deck-on' in (p.get_attribute('body', 'class') or ''):
        p.click('#ck-scrim', position={'x': 12, 'y': 12}); p.wait_for_timeout(500)


def pick(p, node, row):
    """Tap a skeleton node, then a row in the sheet it opens (the real UI path)."""
    p.click(NODE % node); p.wait_for_timeout(250)
    p.click("#cy-sks .cy-sks-row[onclick*=\"%s\"]" % row); p.wait_for_timeout(250)


def fresh_plan(h, X):
    print("\n[cockpit · plan saved, nothing logged yet]")
    reset_gym(); plan(X)
    h.new_context()
    p = h.open(COCKPIT)
    tuck(p)
    check("↺ Plan shows in the skeleton header", p.is_visible('#ck-replan'))
    p.click('#ck-replan'); p.wait_for_timeout(300)
    check("it opens the plan screen", p.evaluate("VIEW") == 'plan' and p.is_visible('#cov-root .cy-skp'), p.evaluate("VIEW"))
    txt = p.inner_text('#cov-root')
    check("…as an edit of today's plan, with Save and Cancel", 'Change today' in txt and 'SAVE PLAN' in txt.upper() and 'CANCEL' in txt.upper(), txt[:160])
    sk = p.evaluate(SK_TEXT)
    check("…seeded from the saved plan", 'SHOULDERS' in sk and 'BACK' in sk and 'T-Bar Row' in sk, sk)
    check("nothing logged: both T1 groups can be changed", p.is_visible(NODE % 'g0') and p.is_visible(NODE % 'g1'))

    pick(p, 'g1', "'g',1,'legs'")
    pick(p, 'l1', "'l',1,%d" % X['legs'])
    check("nothing is saved until Save", programs.get_plan()['groups'] == ['shoulders', 'back'])
    p.click("#cov-root button:has-text('Save plan')"); p.wait_for_timeout(900)
    pl = programs.get_plan()
    check("Save stores the new plan", pl['groups'] == ['shoulders', 'legs'] and pl['lifts'].get('legs') == X['legs'], pl)
    check("…and goes back to the session, on the next step", p.evaluate("VIEW") == 'card' and p.evaluate("CURRENT") == X['ohp'],
          (p.evaluate("VIEW"), p.evaluate("CURRENT")))

    print("\n[cockpit · Cancel drops the edits]")
    tuck(p); p.click('#ck-replan'); p.wait_for_timeout(300)
    pick(p, 'g1', "'g',1,'chest'")
    p.click("#cov-root button:has-text('Cancel')"); p.wait_for_timeout(400)
    check("Cancel saves nothing", programs.get_plan()['groups'] == ['shoulders', 'legs'], programs.get_plan()['groups'])
    check("…and returns to the session", p.evaluate("VIEW") == 'card')
    tuck(p); p.click('#ck-replan'); p.wait_for_timeout(300)
    sk = p.evaluate(SK_TEXT)
    check("reopening shows the saved plan, not the cancelled edit", 'LEGS' in sk and 'CHEST' not in sk, sk)

    print("\n[cockpit · leaving the edit screen another way drops the edits]")
    pick(p, 'g1', "'g',1,'chest'")
    p.evaluate("id => openExercise(id)", X['ohp']); p.wait_for_timeout(300)     # as Change exercise does
    p.evaluate("id => cySkPick('l', 1, id)", X['legs']); p.wait_for_timeout(900)  # a later hub pick queues the plan
    check("a later hub pick doesn't save the abandoned edit", programs.get_plan()['groups'] == ['shoulders', 'legs'],
          programs.get_plan()['groups'])
    check("no console errors", not h.console_errors, h.console_errors[:3])
    p.close()


def t1_logged(h, X):
    print("\n[cockpit · T1 #1 logged and Finished]")
    reset_gym()
    h.log(X['ohp'], 50, 5, minutes_ago=20); h.log(X['ohp'], 50, 5, minutes_ago=17)
    plan(X, closed=['t1a'])
    h.new_context()
    p = h.open(COCKPIT)
    tuck(p); p.click('#ck-replan'); p.wait_for_timeout(300)
    check("the plan screen opens mid-session", p.evaluate("VIEW") == 'plan')
    check("T1 #1 (logged) can't be changed: no group or lift tap",
          p.query_selector(NODE % 'g0') is None and p.query_selector(NODE % 'l0') is None)
    check("…and says why", 'logged · kept' in p.evaluate(SK_TEXT) and 'already logged' in p.inner_text('#cov-root'), p.evaluate(SK_TEXT))
    check("T1 #2 can still be changed", p.is_visible(NODE % 'g1') and p.is_visible(NODE % 'l1'))
    check("T1 #1's empty primer isn't offered as the next node to fill",
          p.query_selector(NODE % 'f0') is None and p.query_selector('#cov-root .cy-sk-next') is not None
          and p.evaluate("!!document.querySelector('#cov-root g.cy-sk-n[onclick*=\"\\'f1\\'\"] .cy-sk-next')"))

    # Hold the plan in the outbox: what follows has to come from the phone's copy.
    p.route('**/api/gym/plan', lambda r: r.abort())
    pick(p, 'l1', "'l',1,%d" % X['back2'])
    p.click("#cov-root button:has-text('Save plan')"); p.wait_for_timeout(500)
    check("the new T1 #2 lift shows at once, before the server answers",
          p.evaluate("LIVE.program.slots[1].exercise_id") == X['back2'], p.evaluate("LIVE.program.slots[1].exercise_id"))
    check("…T1 #1 keeps its logged lift", p.evaluate("[LIVE.program.slots[0].group, LIVE.program.slots[0].exercise_id]") == ['shoulders', X['ohp']])
    check("…and the next step is the new lift", p.evaluate("CURRENT") == X['back2'], p.evaluate("CURRENT"))
    p.unroute('**/api/gym/plan'); p.evaluate("obFlush()"); p.wait_for_timeout(900)
    pl = programs.get_plan()
    check("once synced the server has it, Finished on T1 #1 kept",
          pl['lifts'].get('back') == X['back2'] and pl['lifts'].get('shoulders') == X['ohp'] and 't1a' in (pl.get('closed') or []), pl)
    p.close()


def phase2(h, X):
    print("\n[cockpit · phase 2 open]")
    reset_gym()
    h.log(X['ohp'], 50, 5, minutes_ago=30); h.log(X['tbar'], 42, 11, minutes_ago=20)
    plan(X, closed=['t1a', 't1b'], p2={'t2': X['rdf']})
    h.new_context()
    p = h.open(COCKPIT)
    tuck(p)
    check("phase 1 can't be replanned once both T1s are Finished", p.evaluate("cyCanReplan()") is False)
    check("↺ Plan still shows", p.is_visible('#ck-replan'))
    p.click('#ck-replan'); p.wait_for_timeout(400)
    check("…and opens phase 2's planner on the hub", p.evaluate("VIEW") == 'card' and p.evaluate("CURRENT") is None
          and 'plan the rest' in p.inner_text('#ck-hub-slot').lower(), p.inner_text('#ck-hub-slot')[:120])
    check("no console errors", not h.console_errors, h.console_errors[:3])
    p.close()


def classic(h, X):
    print("\n[classic · the hub's Back to planning]")
    reset_gym(); plan(X)
    h.new_context()
    p = h.open('/train?ui=classic')
    p.evaluate("CURRENT = null; PREFILL = null; VIEW = 'card'; renderAll()"); p.wait_for_timeout(200)
    btn = "#card-root button:has-text('Back to planning')"
    check("the phase-1 hub offers Back to planning", p.is_visible(btn))
    p.click(btn); p.wait_for_timeout(300)
    check("…which opens the plan screen", p.evaluate("VIEW") == 'plan' and 'Change today' in p.inner_text('#cov-root'))
    p.click("#cov-root button:has-text('Cancel')"); p.wait_for_timeout(200)
    check("no console errors", not h.console_errors, h.console_errors[:3])
    p.close()


def main():
    with Harness() as h:
        X = ids()
        for f in (fresh_plan, t1_logged, phase2, classic):
            try:
                f(h, X)
            except Exception as e:                       # one broken section shouldn't hide the rest
                check("%s ran to the end" % f.__name__, False, repr(e)[:300])
    done()


if __name__ == '__main__':
    main()
