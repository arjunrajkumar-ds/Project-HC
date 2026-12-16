"""
test_cockpit.py — the cockpit skin: layout bugs, supersets, review findings
===========================================================================
Regression tests for every bug found while building and reviewing the
cockpit (/train?ui=cockpit, D65–D67, 16–17 Dec 2026):

layout (found on a 390×844 iPhone viewport)
  * the deck stopped 42 px short of the footer: body.ck re-declared --ck-foot
    and shadowed the value the ResizeObserver sets on <html>
  * classic hides the idle rest bar with visibility:hidden, so it still took
    space and pushed the deck up
  * dashboard text showed through the transparent top of the footer while the
    deck was open (the footer fades in from transparent)
  * the shoulders clock and bus segment read "SHOUL" (truncated)
  * the Log key showed "· CLINCHES 3×12" but wasn't gold until you typed
    (classic toggles .cy-clinching only on input)
  * recorder-tape phase labels overlapped (they need ≥ 16 px between them)
  * toasts kept classic's red, reading as errors
supersets (D65, D66)
  * locked before phase 2, with the reason; unlocked once both T1s are Finished
  * logging moves to the next channel with a 15 s switch rest; the last channel
    ends the round with the longest rest; RND counts up
  * the channels survive a reload (train_resume_v1.ch)
  * Finished on a channel removes it and opens the next one without dropping
    the deck (it used to fall to the hub for a frame, then rise again)
review findings (17 Dec)
  1 switching channel / Up next / + CH while a stopwatch ran threw it away
  4 a set the server rejected still counted for the round
  5 channels outlived the phase-2 gate
  8 the ✕ on a channel was a span inside the channel's button (not focusable)

Run:
    python3 -m tests.browser.test_cockpit
"""
from gymtracker import programs

from tests.browser.harness import Harness, check, done, ex_id, reset_gym

URL = '/train?ui=cockpit'
RS = "(typeof rsLoad === 'function' ? rsLoad() : {})"


def ids():
    return {k: ex_id(n) for k, n in {
        'ohp': 'BB Overhead Press', 'tbar': 'T-Bar Row', 'rdf': 'Rear Delt Fly',
        'lat': 'DB Lateral Raise (heavy)', 'plank': 'Plank (30s, 60s)', 'curl': 'DB Curl'}.items()}


def seed(h, X, phase2=True, rdf_sets=2):
    """Shoulders × Back: both T1s logged; phase 2 open (both Finished) unless phase2=False."""
    reset_gym()
    h.log(X['ohp'], 50, 5, minutes_ago=50); h.log(X['ohp'], 50, 5, minutes_ago=47)
    h.log(X['tbar'], 42, 11, minutes_ago=40); h.log(X['tbar'], 42, 11, minutes_ago=37)
    for i in range(rdf_sets):
        h.log(X['rdf'], 6, 12, minutes_ago=30 - i * 3)
    programs.save_plan({'groups': ['shoulders', 'back'], 'lifts': {'shoulders': X['ohp'], 'back': X['tbar']},
                        'fj': {}, 'skips': [], 'short': [], 'closed': ['t1a', 't1b'] if phase2 else ['t1a'],
                        'p2': {'t2': X['rdf']} if phase2 else {}})


def rect(p, sel):
    return p.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect(); return {top: r.top, bottom: r.bottom, h: r.height}; }", sel)


def layout(h, X):
    print("\n[layout]")
    seed(h, X); h.new_context()
    p = h.open(URL)
    p.evaluate("id => ckGo(id)", X['rdf']); p.wait_for_timeout(500)
    check("deck opens for the exercise", p.evaluate("CK.deckOpen"))
    check("idle rest bar takes no space (display:none, not visibility:hidden)",
          p.evaluate("getComputedStyle(document.getElementById('rest-bar')).display") == 'none')
    d, f = rect(p, '#ck-deck'), rect(p, '.tr-foot')
    check("deck sits on the footer (≤ 2 px), not 42 px above it", abs(d['bottom'] - f['top']) <= 2, (d, f))
    check("--ck-foot comes from the measured footer, not a body.ck default",
          p.evaluate("Math.round(document.querySelector('.tr-foot').getBoundingClientRect().height) + 'px'")
          == p.evaluate("getComputedStyle(document.body).getPropertyValue('--ck-foot').trim()"))
    bg = p.evaluate("(s => [s.backgroundImage, s.backgroundColor])(getComputedStyle(document.querySelector('.tr-foot')))")
    check("footer is solid while the deck is up (nothing shows through the seam)",
          bg[0] == 'none' and bg[1].startswith('rgb(') , bg)
    btn = p.evaluate("(b => [b.textContent, b.classList.contains('cy-clinching')])(document.getElementById('log-tick'))")
    check("set-up: the next set clinches a rung (label shown)", 'CLINCHES' in btn[0], btn)
    check("Log key is gold as soon as it says CLINCHES (no typing needed)", btn[1], btn)
    p.click('#log-tick'); p.wait_for_timeout(900)
    d, f = rect(p, '#ck-deck'), rect(p, '.tr-foot')
    check("rest bar on: the deck rises with the footer (≤ 2 px)", abs(d['bottom'] - f['top']) <= 2, (d, f))
    p.evaluate("ckDeck(false)"); p.wait_for_timeout(300)
    txt = p.evaluate("document.getElementById('ck-clocks').innerText + ' ' + document.getElementById('ck-bus').innerText")
    check("shoulders label reads SHLDR, never the truncated SHOUL", 'SHLDR' in txt and 'SHOUL' not in txt, txt[:200])
    p.evaluate("toast('hello')"); p.wait_for_timeout(100)
    r, g, b = p.evaluate("getComputedStyle(document.getElementById('toast')).backgroundColor.match(/\\d+/g).slice(0, 3).map(Number)")
    check("toast is the dark cockpit chip, not classic red", r < 80 and g < 80 and b < 80, (r, g, b))
    check("no console errors", not h.console_errors, h.console_errors)


def tape(h, X):
    print("\n[recorder tape]")
    reset_gym()
    programs.save_plan({'groups': ['shoulders', 'back'], 'lifts': {'shoulders': X['ohp'], 'back': X['tbar']},
                        'fj': {}, 'skips': [], 'short': [], 'closed': [], 'p2': {}})
    # T1 #1 and T1 #2 alternating: every set changes phase, so every set wants a
    # label. Four a minute apart (labels would collide), then three far apart.
    for e, ago in [(X['ohp'], 80), (X['tbar'], 79), (X['ohp'], 78), (X['tbar'], 77),
                   (X['ohp'], 50), (X['tbar'], 25), (X['ohp'], 2)]:
        h.log(e, 40, 8, minutes_ago=ago)
    h.new_context(); p = h.open(URL)
    phases = p.evaluate("LIVE.sets.map(s => s.phase)")
    xs = p.evaluate("[...document.querySelectorAll('#ck-tape .ck-today .tg')].map(e => parseFloat(e.style.left))")
    check("set-up: the sets alternate T1 #1 / T1 #2", phases[:4] == ['t1a', 't1b', 't1a', 't1b'], phases)
    check("set-up: the tape draws several phase labels", len(xs) >= 3, xs)
    gaps = [b - a for a, b in zip(xs, xs[1:])]
    check("tape phase labels are ≥ 16 px apart (the close ones are skipped)", all(g >= 16 for g in gaps), gaps)
    check("…but not every label is dropped (7 candidates)", 3 <= len(xs) < 7, xs)


def supersets(h, X):
    print("\n[supersets: gate]")
    seed(h, X, phase2=False); h.new_context()
    p = h.open(URL)
    p.evaluate("id => ckGo(id)", X['tbar']); p.wait_for_timeout(400)
    chs = p.evaluate("document.getElementById('ck-chs').innerText")
    check("before phase 2 the strip is locked and says why", 'PHASE 2' in chs and 'FINISH BOTH T1' in chs, chs)
    p.evaluate("ckAddChannel()"); p.wait_for_timeout(200)
    check("…and + CH refuses (no picker)", not p.evaluate("document.getElementById('pick-sheet').classList.contains('on')"))

    print("\n[supersets: rounds]")
    seed(h, X); h.new_context()
    p = h.open(URL)
    p.evaluate("id => ckGo(id)", X['rdf']); p.wait_for_timeout(400)
    check("phase 2: the strip offers a channel", 'ADD A CHANNEL' in p.evaluate("document.getElementById('ck-chs').innerText"))
    p.evaluate("ckAddChannel()"); p.wait_for_timeout(300)
    check("picker opens titled for a channel", 'Add channel' in p.evaluate("document.querySelector('#pick-panel .sheet-title').textContent"))
    p.locator('#pick-results button', has_text='DB Lateral Raise (heavy)').first.click(); p.wait_for_timeout(500)
    ch = p.evaluate("rsLoad().ch")
    check("picking adds CH2 (the open lift becomes CH1)", ch and ch['ids'] == [X['rdf'], X['lat']] and p.evaluate("CURRENT") == X['lat'], ch)
    check("✕ is its own focusable button, not nested in the tab (review 8)",
          p.evaluate("[...document.querySelectorAll('#ck-chs .ck-ch')].every(t => t.tagName !== 'BUTTON' && t.querySelector('button.cx') && !t.querySelector('button button'))"))
    p.click('#log-tick'); p.wait_for_timeout(1000)
    check("logging CH2 switches to the next channel (CH1)", p.evaluate("CURRENT") == X['rdf'], p.evaluate("CURRENT"))
    check("…with a 15 s switch rest", p.evaluate("restTotal") == 15, p.evaluate("restTotal"))
    p.reload(); p.wait_for_load_state('networkidle'); p.wait_for_timeout(800)
    ch = p.evaluate("rsLoad().ch")
    check("a reload keeps the channels, the active one and the round's ticks (D66)",
          ch['ids'] == [X['rdf'], X['lat']] and ch['logged'] == [X['lat']] and p.evaluate("CURRENT") == X['rdf'], ch)
    longest = p.evaluate("ids => Math.max(...ids.map(i => EX_BY_ID[i].rest_s || 90))", [X['rdf'], X['lat']])
    p.click('#log-tick'); p.wait_for_timeout(1000)
    check("the last channel ends the round: RND 2", p.evaluate("rsLoad().ch.round") == 2, p.evaluate("rsLoad().ch"))
    check("…and the longest rest among the channels runs", p.evaluate("restTotal") == longest, (p.evaluate("restTotal"), longest))

    print("\n[supersets: review 1 — the stopwatch is never thrown away]")
    p.evaluate("ckAddChannel()"); p.wait_for_timeout(300)
    p.locator('#pick-results button', has_text='Plank (30s, 60s)').first.click(); p.wait_for_timeout(500)
    p.click('#dur-start'); t0 = p.evaluate("durT0"); p.wait_for_timeout(300)
    p.evaluate("ckChannel(0)"); p.wait_for_timeout(300)
    check("tapping another channel while the plank runs stays on the plank", p.evaluate("CURRENT") == X['plank'])
    check("…and the stopwatch keeps its start", p.evaluate("durT0") == t0)
    p.evaluate("id => ckGo(id)", X['ohp']); p.wait_for_timeout(300)
    check("Up next / a sequencer row can't take you away mid-timer either", p.evaluate("CURRENT") == X['plank'] and p.evaluate("durT0") == t0)
    p.evaluate("ckAddChannel()"); p.wait_for_timeout(200)
    check("+ CH waits for the timer too", not p.evaluate("document.getElementById('pick-sheet').classList.contains('on')"))
    p.evaluate("id => ckDropChannel(id, null)", X['plank']); p.wait_for_timeout(200)
    check("✕ on the running channel waits for the timer", X['plank'] in p.evaluate("rsLoad().ch.ids"))
    p.click('#dur-stop'); p.wait_for_timeout(1200)

    print("\n[supersets: review 4 — a rejected set gives the channel back]")
    ch = p.evaluate("rsLoad().ch"); cur = p.evaluate("CURRENT")
    p.route('**/api/gym/log-set', lambda r: r.fulfill(status=400, content_type='application/json',
                                                    body='{"ok": false, "error": "refused in test"}'))
    p.evaluate("id => openExercise(id)", ch['ids'][ch['active']]); p.wait_for_timeout(400)
    before = p.evaluate("rsLoad().ch")
    p.click('#log-tick'); p.wait_for_timeout(1500)
    after = p.evaluate("rsLoad().ch")
    check("the refused set is gone from the session", not p.evaluate("LIVE.sets.some(s => s.pending)"))
    check("…and its channel is not marked logged for the round",
          after['logged'] == before['logged'] and after['round'] == before['round'], (before, after))
    p.unroute('**/api/gym/log-set')

    print("\n[supersets: Finished keeps the deck up]")
    seed(h, X); h.new_context()
    p = h.open(URL)
    p.evaluate("ids => ckSuperset(ids)", [X['rdf'], X['lat'], X['curl']]); p.wait_for_timeout(500)
    p.evaluate("window.__s = []; window.__iv = setInterval(() => __s.push((CK.deckOpen ? 'O' : 'c') + (CURRENT || '-')), 20)")
    p.locator('#card-root .cy-fin').first.click(); p.wait_for_timeout(900)
    seq = p.evaluate("clearInterval(__iv); __s.filter((x, i, a) => x !== a[i - 1])")
    ch = p.evaluate("rsLoad().ch")
    check("Finished on CH1 removes it", ch['ids'] == [X['lat'], X['curl']], ch)
    check("…and opens the next channel", p.evaluate("CURRENT") == X['lat'], p.evaluate("CURRENT"))
    check("…without the deck dropping on the way", all(s[0] == 'O' for s in seq), seq)

    print("\n[supersets: review 5 — channels close with the phase-2 gate]")
    plan = programs.get_plan(); plan['closed'] = ['t1a']; programs.save_plan(plan)
    p.reload(); p.wait_for_load_state('networkidle'); p.wait_for_timeout(800)
    p.evaluate("id => ckGo(id)", X['lat']); p.wait_for_timeout(300)
    check("phase 2 closed again: the channels are gone", p.evaluate("rsLoad().ch") is None, p.evaluate("rsLoad().ch"))
    check("…and the strip is locked again", 'PHASE 2' in p.evaluate("document.getElementById('ck-chs').innerText"))
    check("no console errors", not [e for e in h.console_errors if 'log-set' not in e], h.console_errors)


def extras(h, X):
    """Catalogue items found while building the cockpit (B69, B72–B74)."""
    print("\n[extras]")
    from tests.browser.test_classic_regressions import past_session
    seed(h, X)
    past_session(X['ohp'], [(50, 5)] * 3)                  # one banked 3×5 pass at 50 kg: earned, not mastered
    h.new_context()
    p = h.open(URL)
    p.evaluate("id => ckGo(id)", X['ohp']); p.wait_for_timeout(700)
    st = p.evaluate("""() => [...document.querySelectorAll('rect[data-step]')].map(r => ({
        fill: r.getAttribute('fill'), fo: r.getAttribute('fill-opacity'),
        stroke: r.getAttribute('stroke'), so: r.getAttribute('stroke-opacity')}))""")
    earned = [r for r in st if r['fill'] != '#0f1114']
    check("B69 the staircase draws an earned-but-unmastered step", bool(earned), st)
    check("B69 unmastered steps are faint group colour (fill .12, stroke .5), never read as gold",
          earned and all(r['fo'] == '0.12' and r['so'] == '0.5' for r in earned), earned)

    p.evaluate("ckAddChannel()"); p.wait_for_timeout(300)
    ch0 = p.evaluate(RS + ".ch || null")
    p.evaluate("document.getElementById('pick-sheet').classList.remove('on')")   # a swipe close skips closePicker()
    p.evaluate("id => openExercise(id)", X['curl']); p.wait_for_timeout(400)
    check("B72 a picker swiped shut does not leave 'add channel' armed", p.evaluate(RS + ".ch || null") == ch0,
          (ch0, p.evaluate(RS + ".ch || null")))

    p.evaluate("id => ckSuperset([id, %d])" % X['curl'], X['rdf']); p.wait_for_timeout(500)
    check("B73 no button is nested inside another button (pill, channels, deck)",
          p.evaluate("document.querySelectorAll('button button').length") == 0)

    h1 = p.evaluate("""async () => { toast('x'); await new Promise(r => setTimeout(r, 80));
        const a = document.getElementById('toast').getBoundingClientRect().height;
        toast('Round 3 done · rest 2:00'); await new Promise(r => setTimeout(r, 80));
        const b = document.getElementById('toast').getBoundingClientRect().height; return [a, b]; }""")
    check("B74 the round-end toast stays on one line at 390 px", abs(h1[0] - h1[1]) < 2, h1)
    check("no console errors on the extras path", not h.console_errors, h.console_errors[:3])
    p.close()


def main():
    with Harness() as h:
        X = ids()
        layout(h, X)
        tape(h, X)
        supersets(h, X)
        extras(h, X)
    done()


if __name__ == '__main__':
    main()
