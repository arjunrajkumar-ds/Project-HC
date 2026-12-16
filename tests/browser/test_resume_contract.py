"""
test_resume_contract.py — what a refresh must bring back (R2–R6)
================================================================
Bugs found reviewing the save/continue path during a live session (16 Dec
2026, docs/PLAN-cockpit-train.md §5). Each was real: a reload, Safari evicting
the tab, or a home-screen relaunch lost state the outbox and server don't hold.

  R2  a running stopwatch (plank, dead hang) was lost on reload
  R3  the open exercise was lost on reload when it had no set yet
  R4  stepper values typed but not logged were lost — and the fix must never
      restore a fallback value (0 kg) from a render before the prefill landed
  R5  sets queued offline were ignored when choosing which card to reopen
  R6  the rest timer lived in sessionStorage, so a new tab / evicted tab lost it
  +   (review, 17 Dec) the R6 clean-up deleted back-dated days' stage state on
      every load; only keys older than two weeks may go

Both skins share this code (templates/_train_core.html), so each check runs on
classic and on the cockpit.

Run:
    python3 -m tests.browser.test_resume_contract
"""
import json
import time

from tests.browser.harness import Harness, check, done, ex_id, ex_where, reset_gym

# The saved resume state, read the way the page reads it (an empty object if the
# page predates it, so every check still runs and fails on its own).
RS = "(typeof rsLoad === 'function' ? rsLoad() : {dur: 'no rsLoad'})"


def run(h, ui):
    print("\n[%s]" % ui)
    plank = ex_id('Plank (30s, 60s)')
    t1 = ex_where("tier = 1 AND muscle_group = 'shoulders'")
    t2 = ex_where("tier = 2 AND muscle_group = 'shoulders' AND tracking_type = 'weight_reps'")
    url = '/train?ui=' + ui

    # ── R3: the open exercise comes back, even before its first set ──────────
    reset_gym(); h.new_context()
    h.log(t1, 50, 5, minutes_ago=10)                       # the server's newest set is the T1
    p = h.open(url)
    p.evaluate("id => openExercise(id)", t2); p.wait_for_timeout(400)
    p.reload(); p.wait_for_load_state('networkidle'); p.wait_for_timeout(700)
    check("R3 reload reopens the exercise that was open (no set on it yet)", p.evaluate("CURRENT") == t2, p.evaluate("CURRENT"))

    # ── R4: typed-but-unlogged values come back; untouched ones never restore 0 ──
    p.evaluate("""() => { const w = document.getElementById('ws-w'); w.value = '17.5';
                          w.dispatchEvent(new Event('input', {bubbles: true})); }""")
    p.evaluate("bump('ws-r', 1)"); p.wait_for_timeout(50)
    reps_typed = p.evaluate("document.getElementById('ws-r').value")
    p.reload(); p.wait_for_load_state('networkidle'); p.wait_for_timeout(700)
    check("R4 typed weight survives a reload", p.evaluate("document.getElementById('ws-w').value") == '17.5',
          p.evaluate("document.getElementById('ws-w').value"))
    check("R4 stepped reps survive a reload", p.evaluate("document.getElementById('ws-r').value") == reps_typed)
    drafts = p.evaluate(RS + ".drafts || {}")
    check("R4 only fields the user changed are kept (no dist/setting/duration)",
          str(t2) in drafts and set(drafts[str(t2)]) <= {'ws-w', 'ws-r'}, drafts)
    p.click('#log-tick'); p.wait_for_timeout(1200)
    check("R4 logging clears the draft", str(t2) not in p.evaluate(RS + ".drafts || {}"), p.evaluate(RS + ".drafts"))

    # ── R6: the rest timer outlives the tab (localStorage, not sessionStorage) ──
    rest = p.evaluate("JSON.parse(localStorage.getItem('train_rest') || 'null')")
    check("R6 the rest timer is kept in localStorage", bool(rest) and rest.get('end', 0) > time.time() * 1000, rest)
    p.close()
    p = h.open(url)                                          # a new tab: sessionStorage is empty, localStorage isn't
    check("R6 a new tab shows the running rest timer",
          p.evaluate("(el => !!el && el.classList.contains('on'))(document.getElementById('rest-bar'))"))

    # ── R2: a running stopwatch resumes from its original start ──────────────
    p.evaluate("id => openExercise(id)", plank); p.wait_for_timeout(400)
    p.click('#dur-start'); t0 = p.evaluate("durT0"); p.wait_for_timeout(1300)
    p.reload(); p.wait_for_load_state('networkidle'); p.wait_for_timeout(800)
    check("R2 the plank is still the open card", p.evaluate("CURRENT") == plank, p.evaluate("CURRENT"))
    check("R2 the stopwatch resumes from its original start (not 0)", p.evaluate("durT0") == t0, (p.evaluate("durT0"), t0))
    check("R2 the Stop control is showing", p.evaluate("(el => !!el && !el.classList.contains('hidden'))(document.getElementById('dur-stop'))"))
    p.evaluate("id => openExercise(id)", t2); p.wait_for_timeout(300)
    check("R2 opening another exercise abandons the saved stopwatch", p.evaluate(RS + ".dur") is None, p.evaluate(RS + ".dur"))

    # ── R5: a set queued offline counts when choosing the card to reopen ──────
    reset_gym(); h.new_context()
    h.log(t1, 50, 5, minutes_ago=5)                          # server: newest set is the T1
    p = h.open(url)
    day = p.evaluate("ACTUAL_TODAY")
    item = {'kind': 'set', 'tmp': -int(time.time() * 1e6), 'day': day,
            'body': {'exercise_id': t2, 'successful': True, 'weight_kg': 10, 'reps': 12,
                     'client_id': 'r5test%d' % int(time.time()), 'client_ts': int(time.time() * 1000)}}
    p.evaluate("""it => { localStorage.setItem('train_outbox_v1', JSON.stringify([it]));
                         localStorage.removeItem('train_resume_v1'); }""", item)
    p.route('**/api/gym/log-set', lambda r: r.abort())       # still offline for the flush after load
    p.reload(); p.wait_for_load_state('domcontentloaded'); p.wait_for_timeout(900)
    check("R5 the card reopens on the newest set, the queued one", p.evaluate("CURRENT") == t2, p.evaluate("CURRENT"))
    check("R5 the queued set is shown (pending)", p.evaluate("LIVE.sets.some(s => s.pending && s.exercise_id === %d)" % t2))
    p.unroute('**/api/gym/log-set')

    # ── review 17 Dec: R6 clean-up keeps back-dated days' stage state ─────────
    keys = p.evaluate("""() => { const d = n => new Date(Date.parse(ACTUAL_TODAY + 'T00:00:00Z') - n * 864e5).toISOString().slice(0, 10);
        localStorage.setItem('train_stage_' + d(1), '{"done":["x"]}');
        localStorage.setItem('train_stage_' + d(30), '{"done":["y"]}');
        return [d(1), d(30)]; }""")
    p.reload(); p.wait_for_load_state('networkidle'); p.wait_for_timeout(500)
    check("R6 clean-up keeps yesterday's stage state (back-dating)",
          p.evaluate("k => localStorage.getItem('train_stage_' + k) !== null", keys[0]))
    check("R6 clean-up drops stage state older than two weeks",
          p.evaluate("k => localStorage.getItem('train_stage_' + k) === null", keys[1]))
    check("no console errors", not h.console_errors, h.console_errors)


def main():
    with Harness() as h:
        for ui in ('classic', 'cockpit'):
            run(h, ui)
    done()


if __name__ == '__main__':
    main()
