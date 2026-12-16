"""
test_classic_regressions.py — past /train, /train/past and home bugs, in a real browser
=====================================================================================
Each check names the bug it guards (B-numbers from the bug catalogue built on
17 Dec 2026). Every section runs on its own: one that throws is recorded as a
failure and the next section still runs.

Pure helpers (run against the real functions loaded in /train):
  B33 a dropped connection froze Log on "Saving…" (apiFetch must resolve offline)
  B34 free text went raw into innerHTML (esc / jsStr)
  B35 setLabel double-escaped: &quot; showed in the PREV column
  B36 "Log without timer" did nothing (parseDuration)
  B37 the progression nudge suggested LESS than last time after a back-off set
  B38 cardio leaked into the lifting picker
  B58 picker tile read "1 functions"

The page:
  B41 a double tap on ✓ logged the set 2–4 times
  B42 the sheet's primary button sat under the bottom nav
  B43 the rest bar appearing grew the footer over the Log button
  B44 timer state leaked between exercises
  B45 a running timer was orphaned by a card re-render
  B46 stopping a Target timer early logged the full target
  B47 typing was wiped 550 ms after every save
  B48 values carried across the prefill boundary logged 0 kg sets
  B49 the rep stepper used the float path (+1 on 2.5 gave 3.5 reps)
  B50 a corrupt train_rest wedged the rest bar on GO
  B51 the PR badge stacked on every set that beat the load-time best
  B52 the rest countdown's cue flashed the work timer's digits
  B53 delete toasted success when nothing was removed; no in-flight guard; Undo
  B54 the page never re-read live state (locked phone, second device)
  B56 pillars and rings were rebuilt on every render
  B57 the composer inferred `replace` from existing sets and would wipe a day
Home:
  B55 the home page overflowed horizontally (.wb-stat fixed at 492 px)
  B75 the calorie ring with no goal (NaN dash offset)

Run:
    python3 -m tests.browser.test_classic_regressions
"""
import time
import traceback
from datetime import datetime, timedelta

from gymtracker import programs
from gymtracker.gym_bank import training_today

from tests.browser.harness import Harness, check, db, done, ex_id, ex_where, reset_gym

URL = '/train?ui=classic'
SECTIONS = []


def section(fn):
    SECTIONS.append(fn)
    return fn


def rows(ex):
    c = db()
    r = [dict(x) for x in c.execute("SELECT * FROM gym_progression WHERE exercise_id = ? ORDER BY id", (ex,))]
    c.close()
    return r


def yday_utc_noon(days=1):
    d = datetime.strptime(training_today(), '%Y-%m-%d') - timedelta(days=days)
    local = d.replace(hour=12)
    return datetime.utcfromtimestamp(time.mktime(local.timetuple())).strftime('%Y-%m-%d %H:%M:%S')


def past_session(ex, sets, days=1):
    """Log (weight, reps) sets on a finished session `days` training days ago."""
    c = db()
    at = yday_utc_noon(days)
    sid = c.execute("INSERT INTO gym_sessions (performed_at, finished) VALUES (?, 1)", (at,)).lastrowid
    for i, (w, r) in enumerate(sets):
        c.execute("INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, recorded_at, session_id) "
                  "VALUES (?, ?, 1, ?, datetime(?, ?), ?)", (ex, w, r, at, '+%d seconds' % i, sid))
    c.commit()
    c.close()
    return sid


def visible(p, sel):
    return p.evaluate("s => { const e = document.querySelector(s); return !!e && !e.classList.contains('hidden') "
                      "&& getComputedStyle(e).display !== 'none'; }", sel)


def open_ex(p, ex, ms=500):
    p.evaluate("id => openExercise(id)", ex)
    p.wait_for_timeout(ms)


def set_inputs(p, w=None, r=None):
    p.evaluate("""([w, r]) => {
        const set = (id, v) => { const e = document.getElementById(id); if(e && v != null){ e.value = v;
            e.dispatchEvent(new Event('input', {bubbles: true})); } };
        set('ws-w', w); set('ws-r', r); }""", [w, r])


# ── pure helpers ──────────────────────────────────────────────────────────────
@section
def pure(h, X):
    print("\n[pure helpers]")
    reset_gym(); h.new_context()
    p = h.open(URL)
    r = p.evaluate("""async () => { const f = window.fetch;
        window.fetch = () => Promise.reject(new TypeError('net'));
        try { return await apiFetch('/x'); } finally { window.fetch = f; } }""")
    check("B33 a network failure resolves {ok:false, offline:true} (never rejects)",
          r == {'ok': False, 'status': 0, 'data': {}, 'offline': True}, r)
    r = p.evaluate("""async () => { const f = window.fetch, t0 = Date.now();
        window.fetch = (u, o) => new Promise((_, rej) => o.signal.addEventListener('abort', () => rej(new Error('aborted'))));
        try { const r = await apiFetch('/x', {timeout: 80}); return [r.offline, Date.now() - t0]; } finally { window.fetch = f; } }""")
    check("B33 a request that never answers gives up as offline at its timeout", r[0] is True and r[1] < 1500, r)
    r = p.evaluate("""async () => { const f = window.fetch;
        window.fetch = () => Promise.resolve(new Response('<html>', {status: 200}));
        try { const r = await apiFetch('/x'); return [r.ok, r.json]; } finally { window.fetch = f; } }""")
    check("B33 a non-JSON 200 is ok with json:false (not a throw)", r == [True, False], r)

    evil = "<img src=x onerror=alert(1)> \"Evil\" O'Brien"
    out = p.evaluate("s => esc(s)", evil)
    check("B34 esc() leaves no raw < \" or '", not any(ch in out for ch in '<"\''), out)
    out = p.evaluate("""s => { const d = document.createElement('div');
        d.innerHTML = '<button onclick="window.__js=\\'' + jsStr(s) + '\\'">x</button>';
        d.firstChild.click(); return window.__js; }""", "a\"b'c</script>")
    check("B34 jsStr() round-trips quotes through an inline onclick", out == "a\"b'c</script>", out)

    lab = p.evaluate("setLabel({tracking_type: 'cardio', duration_s: 600, setting: 'Level \"8\"'})")
    check("B35 setLabel returns raw text (callers escape): no &quot;", 'Level "8"' in lab and '&quot;' not in lab, lab)

    cases = {'90': 90, '1:30': 90, '1:00:00': 3600, '': 0}
    got = {k: p.evaluate("s => parseDuration(s)", k) for k in cases}
    check("B36 parseDuration reads 90, 1:30, 1:00:00 and blank", got == cases, got)
    check("B36 parseDuration rejects 1:3x and 1:123",
          p.evaluate("[isNaN(parseDuration('1:3x')), isNaN(parseDuration('1:123'))]") == [True, True])

    r = p.evaluate("""() => { const keep = PREFILL;
        try {
          PREFILL = {previous_session: {sets: [{weight_kg: 40, reps: 10}, {weight_kg: 60, reps: 8}]}};
          const a = progression({id: -1, bar_kg: null}, 'weight_reps');
          const b = progression({id: -1, bar_kg: 20}, 'weight_reps');
          PREFILL = {previous_session: {sets: [{weight_kg: 40, reps: 10}, {weight_kg: 60, reps: 6}]}};
          const c = progression({id: -1, bar_kg: null}, 'weight_reps');
          return [a, b, c];
        } finally { PREFILL = keep; } }""")
    check("B37 the nudge builds on the heaviest set (60→62), not the first (40)", r[0] == 62, r)
    check("B37 a barbell steps by 2.5 (62.5)", r[1] == 62.5, r)
    check("B37 no nudge when the top set missed 8 reps", r[2] is None, r)

    r = p.evaluate("""() => { const keep = PICK_SCOPE;
        try {
          PICK_SCOPE = null;
          const lift = [pickPool().some(e => e.muscle_group === 'cardio'), pickGroups().some(g => g.key === 'cardio'), pickPool().length];
          PICK_SCOPE = 'cardio';
          const car = [pickPool().every(e => e.muscle_group === 'cardio'), pickGroups().every(g => g.key === 'cardio'), pickPool().length];
          return [lift, car];
        } finally { PICK_SCOPE = keep; } }""")
    check("B38 the lifting picker holds no cardio (pool or groups)", r[0][0] is False and r[0][1] is False and r[0][2] > 0, r)
    check("B38 the cardio picker holds only cardio", r[1][0] is True and r[1][1] is True and r[1][2] > 0, r)

    html = p.evaluate("""() => { const g = BANK.find(b => b.key !== 'cardio'), keep = g.functions;
        try { g.functions = keep.slice(0, 1); PICK_SCOPE = null; PICK_Q = ''; PICK_BROWSE = null; return pickResults(); }
        finally { g.functions = keep; } }""")
    check("B58 a group with one function reads '1 function'", '>1 function<' in html and '1 functions' not in html)
    p.close()


# ── logging ──────────────────────────────────────────────────────────────────
@section
def double_tap(h, X):
    print("\n[B41 double tap]")
    reset_gym(); h.new_context()
    p = h.open(URL)
    open_ex(p, X['t2'])
    set_inputs(p, 20, 10)
    p.evaluate("() => { const b = document.getElementById('log-tick'); for(let i = 0; i < 4; i++) b.click(); }")
    p.wait_for_timeout(1500)
    n = len(rows(X['t2']))
    check("B41 four taps inside 200 ms store exactly one set", n == 1, n)
    check("B41 …and leave nothing queued", p.evaluate("OB.length") == 0, p.evaluate("OB.length"))
    p.close()


@section
def footer_and_sheet(h, X):
    print("\n[B42/B43 layout]")
    reset_gym(); h.new_context()
    p = h.open(URL)
    p.evaluate("openPicker()"); p.wait_for_timeout(400)
    r = p.evaluate("""() => { const nav = document.querySelector('.bottom-nav');
        const panel = document.getElementById('pick-panel'); panel.scrollTop = panel.scrollHeight;
        const btns = panel.querySelectorAll('button'); const last = btns[btns.length - 1];
        const b = last.getBoundingClientRect(), n = nav ? nav.getBoundingClientRect().top : innerHeight;
        const hit = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
        return {bottom: b.bottom, nav: n, onTop: !!hit && (hit === last || last.contains(hit))}; }""")
    check("B42 the picker's last button ends above the bottom nav", r['bottom'] <= r['nav'] + 0.5, r)
    check("B42 …and a tap on it lands on it, not the nav", r['onTop'], r)
    p.evaluate("closePicker()")

    # The rest bar is always laid out in the fixed footer (visibility, not
    # display), so a rest starting must not grow the footer up over the card.
    open_ex(p, X['t2'])
    set_inputs(p, 20, 10)
    FOOT = "(r => [Math.round(r.top), Math.round(r.height)])(document.querySelector('.tr-foot').getBoundingClientRect())"
    before = p.evaluate(FOOT)
    p.click('#log-tick'); p.wait_for_timeout(1200)
    after = p.evaluate(FOOT)
    check("B43 a rest is running after the log", p.evaluate("document.getElementById('rest-bar').classList.contains('on')"))
    check("B43 the footer did not grow when the rest bar appeared", before == after, (before, after))
    p.evaluate("document.getElementById('log-tick').scrollIntoView({block: 'center'})"); p.wait_for_timeout(150)
    hit = p.evaluate("""() => { const b = document.getElementById('log-tick'), r = b.getBoundingClientRect();
        const e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!e && (e === b || b.contains(e)); }""")
    check("B43 …and nothing covers it", hit)
    p.close()


@section
def timers(h, X):
    print("\n[B44/B45/B46/B52 timers]")
    reset_gym(); h.new_context()
    p = h.open(URL)
    open_ex(p, X['plank'])
    p.click('#dur-start'); p.wait_for_timeout(1300)
    open_ex(p, X['hold2'])
    st = p.evaluate("[document.getElementById('dur-display').textContent, durT0, "
                    "document.getElementById('mode-endure').classList.contains('active')]")
    check("B44 a second timed exercise opens at 0:00 with no run and Endure active",
          st[0] == '0:00' and st[1] is None and st[2] is True, st)
    check("B44 its Start control is showing", visible(p, '#dur-start'))
    p.wait_for_timeout(1500)
    check("B44 …and nothing writes into its display", p.evaluate("document.getElementById('dur-display').textContent") == '0:00')

    if X.get('wt'):
        p.reload(); p.wait_for_load_state('networkidle'); p.wait_for_timeout(500)
        open_ex(p, X['wt'])
        p.click('#dur-start'); p.wait_for_timeout(600)
        p.evaluate("bump('ws-w', 2.5)"); p.wait_for_timeout(150)
        check("B45 after a re-render the running timer still shows Stop", visible(p, '#dur-stop'))
        check("B45 …and hides Start", not visible(p, '#dur-start'))
        a = p.evaluate("document.getElementById('dur-display').textContent"); p.wait_for_timeout(1200)
        b = p.evaluate("document.getElementById('dur-display').textContent")
        check("B45 …and keeps counting", a != b, (a, b))
        p.evaluate("durReset(); rsPut({dur: null})")
    else:
        check("B45 the fixture bank has a weight_time exercise to test with", False)

    open_ex(p, X['plank'])
    p.evaluate("setDurMode('target')"); p.wait_for_timeout(100)
    p.evaluate("() => { const t = document.getElementById('dur-target'); t.value = '60'; }")
    p.click('#dur-start'); p.wait_for_timeout(2300)
    p.evaluate("durStop(CURRENT, 'time')"); p.wait_for_timeout(1500)
    rr = rows(X['plank'])
    check("B46 stopping a 60 s target at ~2 s logs ~2 s, not 60",
          len(rr) == 1 and 1 <= (rr[0]['duration_s'] or 0) <= 5, [x['duration_s'] for x in rr])

    p.evaluate("stopRest(); startRest(15); restEnd = Date.now() + 300;"); p.wait_for_timeout(900)
    cue = p.evaluate("[document.getElementById('rest-time').classList.contains('fire'), "
                     "document.getElementById('dur-display').classList.contains('fire')]")
    check("B52 the rest cue flashes the rest time", cue[0] is True, cue)
    check("B52 …and not the work timer", cue[1] is False, cue)
    p.close()


@section
def typing_kept(h, X):
    print("\n[B47 typing survives the post-save render]")
    reset_gym(); h.new_context()
    p = h.open(URL)
    open_ex(p, X['t2'])
    set_inputs(p, 20, 10)
    p.click('#log-tick'); p.wait_for_timeout(80)
    p.focus('#ws-w'); p.fill('#ws-w', '42')
    p.wait_for_timeout(1100)
    st = p.evaluate("[document.getElementById('ws-w').value, (document.activeElement || {}).id]")
    check("B47 the next weight typed straight after a log is still 42", st[0] == '42', st)
    check("B47 …and the field still has focus", st[1] == 'ws-w', st)
    p.close()


@section
def prefill_boundary(h, X):
    print("\n[B48 slow prefill never primes 0 kg]")
    reset_gym(); h.new_context()
    past_session(X['t2'], [(60, 5)])
    p = h.open(URL)

    def slow(route):
        time.sleep(1.0)
        route.continue_()
    p.route('**/api/gym/exercise/*/prefill*', slow)
    open_ex(p, X['t2'], ms=50)
    early = p.evaluate("(document.getElementById('ws-w') || {}).value")
    p.wait_for_timeout(1800)
    w = p.evaluate("document.getElementById('ws-w').value")
    check("B48 after a slow prefill the weight primes from last time (60), not the fallback",
          w in ('60', '60.0'), (early, w))
    p.click('#log-tick'); p.wait_for_timeout(1500)
    rr = rows(X['t2'])                                     # yesterday's 60×5, then today's set (by id)
    check("B48 the logged set is 60 kg", len(rr) == 2 and rr[-1]['weight_kg'] == 60, [(x['weight_kg'], x['reps']) for x in rr])
    p.unroute('**/api/gym/exercise/*/prefill*')
    p.close()


@section
def rep_stepper(h, X):
    print("\n[B49 rep stepper]")
    reset_gym(); h.new_context()
    p = h.open(URL)
    open_ex(p, X['t2'])
    p.evaluate("document.getElementById('ws-r').value = '2.5'; bump('ws-r', 1)")
    v = p.evaluate("document.getElementById('ws-r').value")
    check("B49 +1 on 2.5 reps gives a whole number", v.isdigit(), v)
    p.close()


@section
def corrupt_rest(h, X):
    print("\n[B50 corrupt rest state]")
    reset_gym(); h.new_context()
    p = h.open(URL)
    for label, val in (("a non-numeric end", '{"end":"abc","total":90}'),
                       ("an end 5 minutes past", None)):
        if val is None:
            val = '{"end":%d,"total":90}' % int((time.time() - 300) * 1000)
        p.evaluate("v => localStorage.setItem('train_rest', v)", val)
        p.reload(); p.wait_for_load_state('networkidle'); p.wait_for_timeout(500)
        st = p.evaluate("[document.getElementById('rest-bar').classList.contains('on'), localStorage.getItem('train_rest')]")
        check("B50 %s leaves the rest bar off" % label, st[0] is False, st)
        check("B50 …and clears the key", st[1] is None, st)
    p.close()


@section
def pr_badge(h, X):
    print("\n[B51 one PR badge]")
    reset_gym(); h.new_context()
    past_session(X['t2'], [(60, 10)])                      # e1RM 80
    p = h.open(URL)
    open_ex(p, X['t2'], ms=900)
    best = p.evaluate("id => EX_BY_ID[id].best_e1rm", X['t2'])
    for w in (62, 64, 66):
        set_inputs(p, w, 10)
        p.click('#log-tick'); p.wait_for_timeout(700)
    p.wait_for_timeout(800)
    n = p.evaluate("document.querySelectorAll('.prb').length")
    check("B51 three ever-better sets carry exactly one PR badge", n == 1, (best, n))
    last = p.evaluate("""() => { const b = document.querySelector('.prb'); if(!b) return null;
        const row = b.closest('[onclick]') || b.parentElement; return row ? row.textContent : null; }""")
    check("B51 …on the best set (66 × 10)", bool(last) and '66' in last, last)
    p.close()


@section
def delete_flow(h, X):
    print("\n[B53 delete]")
    reset_gym(); h.new_context()
    sid_set = h.log(X['t2'], 30, 8, minutes_ago=5)
    p = h.open(URL)
    posts = []
    p.on('request', lambda r: r.method == 'POST' and '/api/gym/set/delete' in r.url and posts.append(r.url))
    p.evaluate("([s, e]) => { removeSet(s, e); removeSet(s, e); }", [sid_set, X['t2']])
    p.wait_for_timeout(1200)
    check("B53 a double tap on delete sends one request", len(posts) == 1, len(posts))
    check("B53 …and the set is gone", len(rows(X['t2'])) == 0)

    sid2 = h.log(X['t2'], 31, 8, minutes_ago=4)
    p.reload(); p.wait_for_load_state('networkidle'); p.wait_for_timeout(600)
    h.api(p, 'POST', '/api/gym/set/delete', {'set_id': sid2})
    p.evaluate("([s, e]) => removeSet(s, e)", [sid2, X['t2']]); p.wait_for_timeout(900)
    msg = p.evaluate("document.querySelector('#toast .tmsg') && document.querySelector('#toast .tmsg').textContent")
    check("B53 deleting a set already gone says so (no false 'Set removed', no error)", msg == 'That set was already gone.', msg)
    check("B53 …and its stale row leaves the page", p.evaluate("s => !LIVE.sets.some(x => x.id === s)", sid2))

    sid3 = h.log(X['t2'], 32, 8, minutes_ago=3)
    p.reload(); p.wait_for_load_state('networkidle'); p.wait_for_timeout(600)
    p.evaluate("([s, e]) => removeSet(s, e)", [sid3, X['t2']]); p.wait_for_timeout(900)
    check("B53 the removal is real", len(rows(X['t2'])) == 0)
    p.evaluate("runToastAction()"); p.wait_for_timeout(1200)
    rr = rows(X['t2'])
    check("B53 Undo puts the set back", len(rr) == 1 and rr[0]['weight_kg'] == 32 and rr[0]['reps'] == 8, rr)
    p.close()


@section
def resync(h, X):
    print("\n[B54 the page re-reads live state on return]")
    reset_gym(); h.new_context()
    p = h.open(URL)
    n0 = p.evaluate("LIVE.sets.length")
    h.log(X['t2'], 25, 9)                                    # "another device"
    p.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); p.wait_for_timeout(1200)
    n1 = p.evaluate("LIVE.sets.length")
    check("B54 a set logged elsewhere appears without a reload", n1 == n0 + 1, (n0, n1))
    p.close()


@section
def pillars(h, X):
    print("\n[B56 pillars are not rebuilt on every render]")
    reset_gym(); h.new_context()
    h.log(X['ohp'], 50, 5, minutes_ago=20)
    programs.save_plan({'groups': ['shoulders', 'back'], 'lifts': {'shoulders': X['ohp'], 'back': X['tbar']},
                        'fj': {}, 'skips': [], 'short': [], 'closed': []})
    p = h.open(URL)
    ok = p.evaluate("""async () => { const host = document.getElementById('pillars-root');
        if(!host || !host.firstElementChild) return 'no pillars';
        const node = host.firstElementChild, html = host.innerHTML;
        renderAll(); renderAll(); await new Promise(r => setTimeout(r, 300));
        return host.firstElementChild === node && host.innerHTML === html; }""")
    check("B56 two renders keep the same pillar nodes and markup", ok is True, ok)
    p.close()


@section
def composer(h, X):
    print("\n[B57 the composer never infers replace]")
    reset_gym(); h.new_context()
    past_session(X['t2'], [(30, 8), (30, 8), (30, 8)])
    name = db().execute("SELECT name FROM gym_exercises WHERE id = ?", (X['t2'],)).fetchone()['name']
    p = h.open('/train/past')
    bodies = []
    p.on('request', lambda r: r.method == 'POST' and '/api/gym/session/backfill' in r.url and bodies.append(r.post_data_json))
    check("B57 the composer opens on yesterday", 'yesterday' in p.inner_text('#pc-day'), p.inner_text('#pc-day'))
    check("B57 the day's existing sets are announced", visible(p, '#pc-existing'))
    p.fill('#pc-text', name + ' - 1x8 @ 35'); p.wait_for_timeout(200)
    p.click('#pc-save'); p.wait_for_timeout(1200)
    check("B57 saving a line onto a trained day posts replace:false", bodies and bodies[-1].get('replace') is False,
          bodies and bodies[-1].get('replace'))
    n = len(rows(X['t2']))
    check("B57 …and the day keeps its 3 sets plus the new one", n == 4, n)
    p.evaluate("pcStep(0)"); p.wait_for_timeout(700)           # re-read the day
    p.click('#pc-existing .pc-mini'); p.wait_for_timeout(200)  # "Load & replace instead"
    p.click('#pc-save'); p.wait_for_timeout(1200)
    check("B57 only after 'Load & replace' does the save carry replace:true",
          len(bodies) >= 2 and bodies[-1].get('replace') is True, [b.get('replace') for b in bodies])
    p.close()


@section
def home(h, X):
    print("\n[B55/B75 home]")
    reset_gym(); h.new_context()
    p = h.open('/', wait_ms=1200)
    for w in (320, 360, 414):
        p.set_viewport_size({'width': w, 'height': 844}); p.wait_for_timeout(250)
        sw = p.evaluate("[document.documentElement.scrollWidth, innerWidth]")
        check("B55 home has no sideways scroll at %d px" % w, sw[0] <= sw[1], sw)
    errs = [e for e in h.console_errors if 'NaN' in e or 'pageerror' in e]
    check("B75 home renders with no calorie goal and no script errors", not errs, errs)
    nan = p.evaluate("[...document.querySelectorAll('[stroke-dashoffset],[style*=\"dashoffset\"]')]"
                     ".some(e => /NaN/.test(e.getAttribute('stroke-dashoffset') || '') || /NaN/.test(e.getAttribute('style') || ''))")
    check("B75 no ring carries a NaN dash offset", nan is False)
    p.close()


def main():
    with Harness() as h:
        X = {'t2': ex_where("tier = 2 AND muscle_group = 'shoulders' AND tracking_type = 'weight_reps'"),
             'plank': ex_id('Plank (30s, 60s)'),
             'hold2': ex_where("tracking_type = 'time' AND name != 'Plank (30s, 60s)'"),
             'ohp': ex_id('BB Overhead Press'), 'tbar': ex_id('T-Bar Row')}
        c = db()                                          # the catalogue has no weight_time lift: add one
        X['wt'] = c.execute("INSERT INTO gym_exercises (name, tier, muscle_group, tracking_type, function) "
                            "VALUES ('Test Weighted Hold', 3, 'core', 'weight_time', NULL)").lastrowid
        c.commit()
        c.close()
        for fn in SECTIONS:
            try:
                fn(h, X)
            except Exception as e:
                traceback.print_exc()
                check("%s ran to the end" % fn.__name__, False, repr(e))
    done()


if __name__ == '__main__':
    main()
