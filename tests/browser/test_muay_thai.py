"""
test_muay_thai.py — the Muay Thai practice page (/train/muay-thai, "Yant"), in a real browser
==========================================================================================
Each check names the bug it guards (B-numbers continue the catalogue built on
17 Dec 2026). Every section runs on its own: one that throws is recorded as a
failure and the next section still runs. The throwaway DB is seeded with a
small combo bank (cardio / muay_thai_bag + mt_combos rows, levels 0–4), so
tracker.db is never opened.

From the first live session (20 Dec 2026):
  B84 bagwork skip credited a full 90 s half (6 s worked was logged as 90 s)
  B85 the clock froze while the phone slept: rAF stopped and the capped dt threw
      the time away, so rounds after the sleep never ended or logged
From the build review (20 Dec 2026):
  B86 the standalone page sent no X-CSRF-Token, so every logged round would 403
  B87 no bells on iPhone: the engine's AudioContext was first created ~7 s after
      the tap (outside a gesture) and stayed suspended
  B88 "practise this line": a round on one combo logged ONE 180 s row (the half
      never closed when both halves were the same combo) and rebuilt it twice
  B89 "skip this half" ended the whole round (the second half was lost)
  B90 halves at 2:00 / 5:00: the last half ran out of calls and showed 0:00 for
      30 s (2:00), and 5:00 gave three 90 s "halves" plus a stub
  B91 the outbox dropped rounds on any "...required" error, retried permanent
      failures every 8 s forever, and only flushed if the combo load succeeded
  B92 "end" was a one-tap, irreversible button next to skip
  B94 a double tap on Begin landed on Pause; a double tap on skip skipped twice
  B96 the mannequin kept the detail screen's ¼ speed into the live session
From the QoL pass (22 Dec 2026):
  B102 a combo added in the databank with a '·' name ("Jab · rear kick") was silently left off the page
  B103 a reload mid-practice (iOS drops background tabs) lost the plan, the round and the lines to rate
Plus the flow: home defaults (halves · 20 min · 3:00 · rest 1:30), minutes ±,
modes, settings sheet, swap, the halves clock, pause, rest timer, rating + seal
persisted, library, detail, inscribe (incl. a duplicate name), a full 2-round
run logging 4 × 90 s, and a reload mid-session.

Run:
    python3 -m tests.browser.test_muay_thai
"""
import json
import re
import time
import traceback

from gymtracker.gym_bank import training_today

from tests.browser.harness import Harness, check, db, done, reset_gym

URL = '/train/muay-thai'
SECTIONS = []
ALL_ERRORS = []          # console/page errors from every section except deliberate failures
GUARD_MS = 700           # taps on Begin/skip/seal/keep are ignored for 600 ms after a screen/phase change


def section(fn):
    SECTIONS.append(fn)
    return fn


# ── seed: a small combo bank in the throwaway DB ─────────────────────────────
SEED = [  # name, strikes, level
    ('1 2 3', ['1', '2', '3'], 2),
    ('1 2 rear roundhouse', ['1', '2', 'RK'], 3),
    ('Jab · rear kick', ['1', 'RK'], 0),
    ('Teep · jab · cross', ['LT', '1', '2'], 0),
    ('Check · rear kick', ['CHK', 'RK'], 1),
    ('Cross · hook · rear kick', ['2', '3', 'RK'], 3),
    ('Jab · cross', ['1', '2'], 4),
]


def seed_bank():
    from gymtracker.mt_routes import _SCHEMA
    today = training_today()
    c = db()
    c.execute(_SCHEMA)
    ids = {}
    for i, (name, codes, lvl) in enumerate(SEED):
        r = c.execute("SELECT id FROM gym_exercises WHERE name = ?", (name,)).fetchone()
        if r:
            eid = r['id']
        else:
            eid = c.execute("INSERT INTO gym_exercises (name, tier, muscle_group, function, is_enabled, engagement, "
                            "tracking_type, sort_order, is_weighted, exercise_class) "
                            "VALUES (?, 3, 'cardio', 'muay_thai_bag', 1, '{\"target_s\": 180}', 'time', ?, 0, 'strength')",
                            (name, 10 + i)).lastrowid
        c.execute("INSERT OR REPLACE INTO mt_combos (exercise_id, strikes, learned_at, source, tags, srs_level, srs_due, srs_interval_d) "
                  "VALUES (?, ?, ?, 'Test', '[]', ?, ?, ?)", (eid, json.dumps(codes), today, lvl, today, 2 if lvl else 0))
        ids[name] = eid
    assert c.execute("SELECT id FROM gym_exercises WHERE name = 'Freeflow' AND function = 'muay_thai_bag'").fetchone(), \
        'fixture bank lost Freeflow'
    c.commit()
    c.close()
    return ids


# ── db helpers ───────────────────────────────────────────────────────────────
def max_prog_id():
    c = db()
    r = c.execute('SELECT COALESCE(MAX(id), 0) FROM gym_progression').fetchone()[0]
    c.close()
    return r


def bag_rows_since(pid):
    c = db()
    r = [dict(x) for x in c.execute(
        "SELECT p.id, p.exercise_id, e.name, p.duration_s, p.setting FROM gym_progression p "
        "JOIN gym_exercises e ON e.id = p.exercise_id WHERE e.function = 'muay_thai_bag' AND p.id > ? ORDER BY p.id", (pid,))]
    c.close()
    return r


def srs_state():
    c = db()
    r = {x['exercise_id']: (x['srs_level'], x['srs_due'], x['srs_interval_d'])
         for x in c.execute('SELECT exercise_id, srs_level, srs_due, srs_interval_d FROM mt_combos')}
    c.close()
    return r


def combo_name(eid):
    c = db()
    r = c.execute('SELECT name FROM gym_exercises WHERE id = ?', (eid,)).fetchone()
    c.close()
    return r['name'] if r else None


# ── page helpers ─────────────────────────────────────────────────────────────
def mmss(s):
    s = max(0, int(-(-s // 1)))
    return '%d:%02d' % (s // 60, s % 60)


def parse_mmss(txt):
    m = re.search(r'(\d+):(\d{2})', txt or '')
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def is_on(p, sel):
    return p.evaluate("s => { const e = document.querySelector(s); return !!e && e.classList.contains('on'); }", sel)


def wait_on(p, sel, timeout=8000):
    p.wait_for_function("s => { const e = document.querySelector(s); return !!e && e.classList.contains('on'); }",
                        arg=sel, timeout=timeout)


def text(p, sel):
    return (p.locator(sel).first.text_content() or '').strip()


def sess(p, expr='s'):
    return p.evaluate("() => { const s = window.YANT && YANT.sess(); if(!s) return null; return %s; }" % expr)


def sess_state(p):
    return sess(p, "({phase: s.phase, ri: s.ri, t: s.t, left: s.left, paused: s.paused})")


def wait_phase(p, phase, ri=None, timeout=20000):
    p.wait_for_function("([ph, ri]) => { const s = window.YANT && YANT.sess(); "
                        "return !!s && s.phase === ph && (ri === null || s.ri === ri); }", arg=[phase, ri], timeout=timeout)


def speed(p, x):
    p.evaluate('x => { MT.speed = x; }', x)


def tap(p, sel):
    """A deliberate tap: wait out the 600 ms double-tap guard first."""
    p.wait_for_timeout(GUARD_MS)
    p.click(sel)


def thumb(p, sel):
    """Raw tap at the element's centre (what a finger does — lands on whatever is there by then)."""
    b = p.locator(sel).bounding_box()
    p.mouse.click(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2)


def fresh(h, path=URL):
    reset_gym()
    h.new_context()
    p = h.open(path, wait_ms=600)
    wait_on(p, '#home', 10000)
    return p


def harvest(h, label, keep=lambda e: True):
    errs = [e for e in h.console_errors if keep(e)]
    ALL_ERRORS.extend('%s: %s' % (label, e) for e in errs)
    h.console_errors.clear()


def begin_to_round(p, ri=0, t_min=0.5, fast=20):
    tap(p, '#h-begin')
    wait_on(p, '#live', 5000)
    speed(p, fast)
    wait_phase(p, 'round', ri, 15000)
    if t_min:
        p.wait_for_function("x => YANT.sess().t >= x", arg=t_min, timeout=15000)
    speed(p, 1)
    p.wait_for_timeout(250)


def run_to(p, t, fast=20):
    speed(p, fast)
    p.wait_for_function("x => YANT.sess().t >= x", arg=t, timeout=20000)
    speed(p, 1)
    p.wait_for_timeout(150)


def end_session(p):
    """End whatever runs and land on #rate (End may open the pause sheet first — B92)."""
    if not is_on(p, '#live'):
        return
    if not is_on(p, '#lv-pz'):
        tap(p, '#lv-end')
        p.wait_for_timeout(300)
    if is_on(p, '#lv-pz') and not is_on(p, '#rate'):
        tap(p, '#pz-end')
    p.wait_for_timeout(600)


def expect_after(st, plan, dt):
    """Where the wall clock should land after dt seconds (the catch-up contract)."""
    phase, ri, t, rem, completed = st['phase'], st['ri'], st['t'], float(dt), 0
    while rem > 0 and phase != 'done':
        L = plan['roundS'] if phase == 'round' else plan['restS']
        take = min(rem, L - t)
        rem -= take
        t += take
        if t >= L - 1e-6:
            if phase == 'round':
                completed += 1
                if ri < plan['n'] - 1:
                    phase, t = 'rest', 0
                else:
                    phase = 'done'
            else:
                phase, ri, t = 'round', ri + 1, 0
    return phase, ri, t, completed


def plan_shape(p):
    return p.evaluate("() => { const p = YANT.plan(); return {n: p.rounds.length, roundS: p.roundS, restS: p.restS}; }")


# ── home ─────────────────────────────────────────────────────────────────────
@section
def home(h, X):
    print("\n[home: defaults, minutes, modes, settings, swap]")
    p = fresh(h)
    check("home: halves is the default mode", p.locator('#h-modes button[data-k=halves].on').count() == 1)
    check("home: 20 minutes by default", re.search(r'\b20\b', text(p, '#h-min')) is not None, text(p, '#h-min'))
    s = text(p, '#h-sum')
    check("home: summary reads 3:00 rounds with 1:30 rest", '3:00' in s and '1:30' in s, s)
    rays, lines = p.locator('#h-yant svg .ray').count(), p.locator('#h-lines .ln').count()
    check("home: the yant and the lines are drawn", rays > 0 and lines > 0, (rays, lines))
    check("home: 20 min of 3:00 + 1:30 is 4 rounds = 8 halves", p.evaluate("YANT.plan().rounds.length") == 4 and lines == 8, lines)

    n0, m0 = lines, text(p, '#h-min')
    p.click('#h-plus'); p.click('#h-plus'); p.wait_for_timeout(200)
    n1, m1 = p.locator('#h-lines .ln').count(), text(p, '#h-min')
    p.click('#h-minus'); p.click('#h-minus'); p.wait_for_timeout(200)
    n2, m2 = p.locator('#h-lines .ln').count(), text(p, '#h-min')
    check("home: + adds minutes and lines, − restores them", m1 != m0 and n1 > n0 and m2 == m0 and n2 == n0, (m0, m1, m2, n0, n1, n2))

    seen = {}
    for k in ('halves', 'auto', 'focus', 'callout', 'ladder', 'freeflow'):
        p.click('#h-modes button[data-k=%s]' % k); p.wait_for_timeout(120)
        seen[k] = (p.locator('#h-modes button.on').count(), p.locator('#h-modes button[data-k=%s].on' % k).count(),
                   p.locator('#h-lines .ln').count(), p.evaluate("YANT.plan().mode"))
    check("home: every mode selects alone and renders lines",
          all(v[0] == 1 and v[1] == 1 and v[2] > 0 for v in seen.values()), seen)
    check("home: halves plans in blocks; the others plan as themselves",
          seen['halves'][3] == 'blocks' and all(seen[k][3] == k for k in ('auto', 'focus', 'callout', 'ladder', 'freeflow')), seen)
    p.click('#h-modes button[data-k=halves]')
    ow = p.evaluate("() => { const r = document.querySelector('#h-modes').getBoundingClientRect(); "
                    "return [...document.querySelectorAll('#h-modes button')].every(b => b.getBoundingClientRect().right <= innerWidth + 0.5); }")
    check("home: the mode row fits on screen (no button past the edge)", ow)

    p.click('#h-set'); wait_on(p, '#sheet', 3000)
    p.click('#s-round button[data-v="120"]'); p.click('#s-rest button[data-v="60"]'); p.wait_for_timeout(200)
    s1 = text(p, '#h-sum')
    p.click('#s-round button[data-v="180"]'); p.click('#s-rest button[data-v="90"]'); p.wait_for_timeout(200)
    s2 = text(p, '#h-sum')
    p.click('#sheet-close'); p.wait_for_timeout(450)
    check("settings: round and rest change the summary, and restore", '2:00' in s1 and '1:00' in s1 and '3:00' in s2 and '1:30' in s2, (s1, s2))
    check("settings: the sheet closes", not is_on(p, '#sheet'))
    stored = p.evaluate("() => { try { return JSON.parse(localStorage.getItem('mt_yant_v1')) } catch(e) { return null } }")
    check("settings: remembered on this device", stored and stored.get('roundS') == 180 and stored.get('restS') == 90, stored)

    before = (p.locator('#h-lines .ln').first.locator('h4').text_content() or '').strip()
    p.locator('#h-lines .ln').first.locator('.sw').click(); p.wait_for_timeout(250)
    after = (p.locator('#h-lines .ln').first.locator('h4').text_content() or '').strip()
    check("swap: ↻ replaces that line", before != after, (before, after))
    harvest(h, 'home')
    p.close()


# ── B90 halves at 2:00 and 5:00 ──────────────────────────────────────────────
@section
def halves_lengths(h, X):
    print("\n[B90 halves at 2:00 and 5:00]")
    p = fresh(h)
    p.click('#h-set'); wait_on(p, '#sheet', 3000)
    p.click('#s-round button[data-v="120"]'); p.wait_for_timeout(200)
    r = p.evaluate("""() => { const r = YANT.plan().rounds[0];
        return {combos: r.combos.length, blocks: [...new Set(r.calls.map(c => c.block))], last: Math.max(...r.calls.map(c => c.t))}; }""")
    check("B90 a 2:00 round in halves is one 120 s half", r['combos'] == 1 and r['blocks'] == [0], r)
    check("B90 the 2:00 half keeps calling past 90 s", r['last'] >= 90, r)
    p.click('#s-round button[data-v="300"]'); p.wait_for_timeout(200)
    r5 = p.evaluate("""() => { const r = YANT.plan().rounds[0];
        const fresh = r.calls.filter(c => c.fresh).map(c => c.t);
        return {combos: r.combos.length, blocks: [...new Set(r.calls.map(c => c.block))].sort(), fresh, last: Math.max(...r.calls.map(c => c.t))}; }""")
    check("B90 a 5:00 round in halves is three halves (0, 90, 180)",
          r5['combos'] == 3 and r5['blocks'] == [0, 1, 2] and r5['fresh'][:3] == [0, 90, 180], r5)
    check("B90 the last 5:00 half runs 120 s (still calling after 270 s)", r5['last'] >= 270, r5)
    p.click('#s-round button[data-v="120"]'); p.wait_for_timeout(150)
    p.click('#sheet-close'); p.wait_for_timeout(450)
    try:
        begin_to_round(p, 0, 1)
        p.evaluate("YANT.sess().advance(99)"); p.wait_for_timeout(400)
        st = sess_state(p); shown = parse_mmss(text(p, '#lv-t'))
        check("B90 at 1:40 into a 2:00 half the clock shows the half's 0:20, not 0:00",
              st['phase'] == 'round' and shown is not None and abs(shown - (120 - st['t'])) <= 2, (st, text(p, '#lv-t')))
    finally:
        p.evaluate("() => { const s = YANT.sess(); if(s) s.stop(); }")
    harvest(h, 'halves_lengths')
    p.close()


# ── the live clock: ready, halves countdown, pause, rest ────────────────────
@section
def clock(h, X):
    print("\n[clock: prepare, halves countdown, pause, rest timer]")
    p = fresh(h)
    tap(p, '#h-begin'); wait_on(p, '#live', 5000)
    check("clock: the ready phase reads 'prepare'", 'prepare' in text(p, '#lv-ph').lower(), text(p, '#lv-ph'))
    speed(p, 20); wait_phase(p, 'round', 0, 10000)
    p.wait_for_function("() => YANT.sess().t > 15", timeout=10000); speed(p, 1); p.wait_for_timeout(400)
    st = p.evaluate("() => ({t: YANT.sess().t, txt: document.querySelector('#lv-t').textContent})")
    shown, want = parse_mmss(st['txt']), 90 - (st['t'] % 90)
    check("clock: the big time is what's left of the 90 s half", shown is not None and abs(shown - want) <= 2, (st, mmss(want)))
    check("clock: the round numeral is shown", bool(text(p, '#lv-n')))
    check("B86 the page carries a CSRF token for its POSTs",
          bool(p.evaluate("(document.querySelector('meta[name=csrf-token]') || {}).content || ''")))

    p.click('#lv-ring'); p.wait_for_timeout(250)
    on = is_on(p, '#lv-pz')
    t1 = sess(p, 's.t'); p.wait_for_timeout(1000); t2 = sess(p, 's.t')
    check("pause: a tap on the ring pauses and shows the sheet", on)
    check("pause: the clock stands still while paused", abs(t2 - t1) < .05, (t1, t2))
    tap(p, '#pz-res'); p.wait_for_timeout(1100); t3 = sess(p, 's.t')
    check("pause: resume hides the sheet and the clock moves again", not is_on(p, '#lv-pz') and t3 > t2 + .5, (t2, t3))

    speed(p, 60); wait_phase(p, 'rest', 0, 15000); speed(p, 1); p.wait_for_timeout(400)
    ph, tl, left = text(p, '#lv-ph').lower(), parse_mmss(text(p, '#lv-t')), sess(p, 's.left')
    check("rest: the label reads 'breathe'", 'breathe' in ph, ph)
    check("rest: the rest countdown is on screen (≤ 1:30) and matches the clock",
          tl is not None and 0 < tl <= 90 and abs(left - tl) <= 2, (tl, left))
    p.evaluate("YANT.sess().stop()")
    harvest(h, 'clock')
    p.close()


# ── B84 / B89 skip logs the real seconds; skip-this-half stays in the round ──
@section
def skips(h, X):
    print("\n[B84 skip logs the real seconds · B89 skip this half]")
    p = fresh(h)
    begin_to_round(p, 0, 1)
    run_to(p, 30)
    t_skip, pid = sess(p, 's.t'), max_prog_id()
    tap(p, '#lv-skip'); p.wait_for_timeout(1800)
    rows = bag_rows_since(pid)
    check("B84 a skip logs a row", bool(rows), t_skip)
    if rows:
        d = rows[0]['duration_s']
        check("B84 the skipped half is logged with the seconds worked, not 90", d < 90 and abs(d - t_skip) <= 3, (d, t_skip))
    p.evaluate("YANT.sess().stop()")
    p.close()

    p = fresh(h)
    begin_to_round(p, 0, 1)
    run_to(p, 25)
    before, pid = sess_state(p), max_prog_id()
    tap(p, '#lv-pause'); wait_on(p, '#lv-pz', 3000)
    tap(p, '#pz-skip'); p.wait_for_timeout(900)
    st, rows = sess_state(p), bag_rows_since(pid)
    word = text(p, '#lv-word').lower()
    check("B89 skip this half stays in the same round", st['phase'] == 'round' and st['ri'] == before['ri'], (before, st))
    check("B89 ... and jumps to the second half (t ≈ 90)", 89 <= st['t'] < 100, st)
    check("B89 the screen shows the second half", 'second half' in word, word[:80])
    check("B89 the first half is logged with its real seconds",
          len(rows) == 1 and abs(rows[0]['duration_s'] - before['t']) <= 3, (rows, before['t']))
    check("B89 the session is running again (not left paused)", not st['paused'] and not is_on(p, '#lv-pz'), st)
    p.evaluate("YANT.sess().stop()")
    harvest(h, 'skips')
    p.close()


# ── B85 the clock survives the phone sleeping ───────────────────────────────
@section
def sleep(h, X):
    print("\n[B85 sleep: catch-up by advance() and by the wall clock]")
    p = fresh(h)
    begin_to_round(p, 0, 1)
    plan, st, pid = plan_shape(p), sess_state(p), max_prog_id()
    phase, ri, t, completed = expect_after(st, plan, 400)
    p.evaluate('YANT.sess().advance(400)'); p.wait_for_timeout(1800)
    got, rows = sess_state(p), bag_rows_since(pid)
    check("B85 advance(400) lands where the wall clock says",
          got['phase'] == phase and got['ri'] == ri and abs(got['t'] - t) < 3, ((phase, ri, round(t)), got))
    check("B85 every half that ended during the sleep is logged (2 per round)", len(rows) >= 2 * completed, (completed, rows))
    check("B85 the halves logged during the sleep are full 90 s", all(85 <= r['duration_s'] <= 95 for r in rows[:2 * completed]), rows)
    check("B85 a toast says the clock caught up", 'caught up' in text(p, '#toast').lower(), text(p, '#toast'))
    p.evaluate("YANT.sess().stop()")
    p.close()

    p = fresh(h)
    begin_to_round(p, 0, 1)
    plan, st, pid = plan_shape(p), sess_state(p), max_prog_id()
    phase, ri, t, completed = expect_after(st, plan, 300)
    p.evaluate("() => { const real = Date.now.bind(Date); Date.now = () => real() + 300000; }")
    p.wait_for_timeout(1500)
    got, rows = sess_state(p), bag_rows_since(pid)
    check("B85 a 5-minute jump of the wall clock (screen asleep) is caught up",
          got['phase'] == phase and got['ri'] == ri and abs(got['t'] - t) < 4, ((phase, ri, round(t)), got))
    check("B85 ... and the halves it passed are logged", len(rows) >= 2 * completed, (completed, len(rows)))
    p.evaluate("YANT.sess().stop()")
    harvest(h, 'sleep')
    p.close()


# ── B87 audio unlock inside the tap ──────────────────────────────────────────
@section
def audio(h, X):
    print("\n[B87 the bell can sound on iPhone]")
    p = fresh(h)
    p.evaluate("() => { window.__before = !!MT.audioUnlocked; }")
    p.wait_for_timeout(GUARD_MS)
    p.click('#h-begin')
    r = p.evaluate("() => [window.__before, MT.audioUnlocked === true]")
    check("B87 audio is unlocked by the Begin tap itself", r == [False, True], r)
    p.evaluate("() => { const s = YANT.sess(); if(s) s.stop(); }")
    harvest(h, 'audio')
    p.close()


# ── B92 end goes through the pause sheet ─────────────────────────────────────
@section
def end_guard(h, X):
    print("\n[B92 end is not one tap]")
    p = fresh(h)
    begin_to_round(p, 0, 2)
    tap(p, '#lv-end'); p.wait_for_timeout(350)
    check("B92 'end' opens the pause sheet", is_on(p, '#lv-pz'))
    check("B92 ... and the session is still live", is_on(p, '#live') and not is_on(p, '#rate') and sess(p, 's.phase') == 'round')
    tap(p, '#pz-end')
    try:
        wait_on(p, '#rate', 4000)
        ok = True
    except Exception:
        ok = False
    check("B92 'end & rate' on the sheet ends and opens the rating", ok)
    harvest(h, 'end_guard')
    p.close()


# ── B94 double taps ──────────────────────────────────────────────────────────
@section
def double_taps(h, X):
    print("\n[B94 double taps]")
    p = fresh(h)
    p.wait_for_timeout(GUARD_MS)
    thumb(p, '#h-begin'); p.wait_for_timeout(90); thumb(p, '#h-begin')
    p.wait_for_timeout(1200)
    st = sess_state(p)
    check("B94 a double tap on Begin starts one running session (not paused)",
          st is not None and not st['paused'] and not is_on(p, '#lv-pz'), st)
    speed(p, 20); wait_phase(p, 'round', 0, 15000); run_to(p, 30)
    p.wait_for_timeout(GUARD_MS)
    before, pid = sess_state(p), max_prog_id()
    thumb(p, '#lv-skip'); p.wait_for_timeout(110); thumb(p, '#lv-skip')
    p.wait_for_timeout(1000)
    st, rows = sess_state(p), bag_rows_since(pid)
    one = (st['phase'] == 'round' and st['ri'] == before['ri'] and st['t'] >= 89) or (st['phase'] == 'rest' and st['ri'] == before['ri'])
    check("B94 a double tap on skip skips once", one, (before, st))
    check("B94 ... and logs one row", len(rows) == 1, rows)
    p.evaluate("YANT.sess().stop()")
    harvest(h, 'double_taps')
    p.close()


# ── rating + seal ────────────────────────────────────────────────────────────
@section
def rating(h, X):
    print("\n[rating: only drilled lines, seal persists]")
    p = fresh(h)
    begin_to_round(p, 0, 1)
    run_to(p, 100)                                    # into the second half of round 1
    snap = p.evaluate("""() => { const p = YANT.plan(), s = YANT.sess();
        return {ri: s.ri, t: s.t, phase: s.phase, rounds: p.rounds.map(r => ({combos: (r.combos || [r.combo]).map(c => c.id),
            calls: r.calls.map(c => [c.t, c.combo.id])}))}; }""")
    allowed, future = set(), set()
    for i, r in enumerate(snap['rounds']):
        if i < snap['ri']:
            allowed |= {cid for _, cid in r['calls']}
        elif i == snap['ri']:
            allowed |= {cid for ct, cid in r['calls'] if ct <= snap['t'] + 1}
        else:
            future |= set(r['combos'])
    before = srs_state()
    end_session(p)
    wait_on(p, '#rate', 6000)
    ids = [int(x) for x in p.eval_on_selector_all('#r-list .rl', 'els => els.map(e => e.dataset.id)')]
    check("rate: the rating lists the lines drilled", bool(ids) and set(ids) <= allowed, (ids, sorted(allowed)))
    check("rate: nothing from rounds not reached", not (set(ids) & (future - allowed)), ids)
    check("rate: seal is disabled before any answer", p.locator('#r-seal').is_disabled())
    rated, early = {}, []
    for k, eid in enumerate(ids):
        r = ['crisp', 'ok', 'sloppy', 'skip'][k % 4]
        p.click('#r-list .rl[data-id="%d"] [data-r=%s]' % (eid, r)); p.wait_for_timeout(120)
        rated[eid] = r
        if k < len(ids) - 1:
            early.append(p.locator('#r-seal').is_disabled())
    check("rate: seal stays disabled until every line is answered", all(early), early)
    check("rate: the yant re-inks below", p.locator('#r-yant svg').count() >= 1)
    tap(p, '#r-seal')
    try:
        wait_on(p, '#r-chop', 3000); wait_on(p, '#lib', 8000); landed = True
    except Exception:
        landed = False
    check("rate: seal stamps the chop and opens the yant", landed)
    after = srs_state()
    want = {e for e, r in rated.items() if r != 'skip'}
    changed = {e for e in want if after.get(e) != before.get(e)}
    check("rate: every answered line's mastery is saved", changed == want, (rated, before, after))
    check("rate: 'not today' leaves a line as it was",
          all(after.get(e) == before.get(e) for e, r in rated.items() if r == 'skip'), rated)
    harvest(h, 'rating')
    p.close()


# ── library + detail + B88/B96 practise this line ────────────────────────────
@section
def library_detail(h, X):
    print("\n[library, detail, B88 practise this line, B96 speed]")
    c = db()                       # the rating section may have raised it: B88 needs a New line
    c.execute("UPDATE mt_combos SET srs_level = 0 WHERE exercise_id = ?", (X['ids']['Teep · jab · cross'],))
    c.commit(); c.close()
    p = fresh(h)
    tap(p, '#h-lib'); wait_on(p, '#lib', 4000)
    ray = p.locator('#l-yant svg .ray[data-id]').first
    eid = int(ray.get_attribute('data-id'))
    ray.dispatch_event('click'); wait_on(p, '#detail', 4000)
    check("library: a ray opens that line", text(p, '#d-name') == combo_name(eid), (text(p, '#d-name'), combo_name(eid)))
    p.click('#d-back'); wait_on(p, '#lib', 4000)
    tid = X['ids']['Teep · jab · cross']
    p.locator('#l-idx .idx[data-id="%d"]' % tid).click(); wait_on(p, '#detail', 4000)
    check("library: an index row opens that line", text(p, '#d-name') == 'Teep · jab · cross', text(p, '#d-name'))
    ons = []
    for x in ('.25', '.5', '1', '.25'):
        p.click('#d-sp button[data-x="%s"]' % x); p.wait_for_timeout(120)
        ons.append(p.eval_on_selector_all('#d-sp button.on', 'els => els.map(e => e.dataset.x)'))
    check("detail: speed buttons select one at a time", ons == [['.25'], ['.5'], ['1'], ['.25']], ons)
    check("detail: strikes, rhythm and facts are drawn",
          all(p.locator(s).count() >= 1 for s in ('#d-script .s', '#d-brush ellipse', '#d-facts div')))
    pid = max_prog_id()
    p.click('#d-practise'); wait_on(p, '#live', 5000); p.wait_for_timeout(300)
    check("B96 the live figure runs at full speed after a ¼-speed study", p.evaluate("YANT.mq().speed") == 1,
          p.evaluate("YANT.mq().speed"))
    shape = p.evaluate("() => { const p = YANT.plan(); return {n: p.rounds.length, combos: p.rounds[0].combos.map(c => c.id), modes: p.rounds[0].blockModes}; }")
    check("B88 practise is one round, both halves this line", shape['n'] == 1 and shape['combos'] == [tid, tid], shape)
    check("B88 a new line is built in the first half and held in the second", shape['modes'] == ['ladder', 'focus'], shape)
    speed(p, 60)
    try:
        wait_on(p, '#rate', 30000); reached = True
    except Exception:
        reached = False
    p.wait_for_timeout(1800)
    rows = bag_rows_since(pid)
    check("B88 practise reaches the rating", reached)
    check("B88 practise logs two 90 s halves, not one 180 s row",
          len(rows) == 2 and all(r['exercise_id'] == tid and 88 <= r['duration_s'] <= 92 for r in rows), rows)
    harvest(h, 'library_detail')
    p.close()


# ── inscribe ─────────────────────────────────────────────────────────────────
@section
def inscribe(h, X):
    print("\n[inscribe a new line]")
    p = fresh(h)
    tap(p, '#h-lib'); wait_on(p, '#lib', 4000)
    p.click('#l-add'); wait_on(p, '#entry', 4000)
    check("entry: keep is disabled with no strikes", p.locator('#en-ok').is_disabled())
    for c in ('1', '2', 'RK'):
        p.click('#en-g button[data-c="%s"]' % c)
    n3 = p.locator('#en-line button').count()
    p.click('#en-g button[data-c="del"]'); n2 = p.locator('#en-line button').count()
    p.locator('#en-line button').first.click(); n1 = p.locator('#en-line button').count()
    check("entry: the pad builds, undo removes, tapping a strike removes it", (n3, n2, n1) == (3, 2, 1), (n3, n2, n1))
    p.fill('#en-sh', '1 2 zz'); bad = text(p, '#en-shs')
    check("entry: an unknown token is flagged", 'zz' in bad, bad)
    p.fill('#en-sh', '1 2 rk')
    check("entry: '1 2 rk' parses to three strikes", p.locator('#en-line button').count() == 3)
    name = 'Review combo %d' % (int(time.time()) % 100000)
    p.fill('#en-name', name)
    src, tag = p.locator('#en-src button').nth(1), p.locator('#en-tags button').first
    src.click(); tag.click()
    check("entry: source and tag toggles turn on", 'on' in (src.get_attribute('class') or '') and 'on' in (tag.get_attribute('class') or ''))
    p.fill('#en-vid', 'https://example.com/clip')
    tap(p, '#en-ok'); wait_on(p, '#lib', 6000)
    c = db()
    r = c.execute("SELECT e.id, e.function, e.tracking_type, m.strikes, m.timing_source FROM gym_exercises e "
                  "LEFT JOIN mt_combos m ON m.exercise_id = e.id WHERE e.name = ?", (name,)).fetchone()
    c.close()
    check("entry: saved as a timed bagwork exercise with its strikes",
          r and r['function'] == 'muay_thai_bag' and r['tracking_type'] == 'time' and json.loads(r['strikes']) == ['1', '2', 'RK'],
          dict(r) if r else None)
    check("entry: the new line is in the yant's index", p.locator('#l-idx .idx', has_text=name).count() == 1)
    p.click('#l-add'); wait_on(p, '#entry', 4000)
    p.fill('#en-sh', '1 2 rk'); p.fill('#en-name', name)
    tap(p, '#en-ok'); p.wait_for_timeout(1300)
    check("entry: a duplicate name stays on the screen with a message", is_on(p, '#entry') and bool(text(p, '#toast')), text(p, '#toast'))
    harvest(h, 'inscribe', keep=lambda e: not ('400' in e and '/api/mt/combo' in e))   # the duplicate's 400 is the point
    p.close()


# ── a full run ───────────────────────────────────────────────────────────────
@section
def full_run(h, X):
    print("\n[a full 2-round practice]")
    p = fresh(h)
    for _ in range(12):
        n = p.evaluate('YANT.plan() ? YANT.plan().rounds.length : -1')
        if n == 2:
            break
        p.click('#h-minus' if n > 2 else '#h-plus'); p.wait_for_timeout(120)
    check("full: 10 minutes is a 2-round plan", p.evaluate('YANT.plan().rounds.length') == 2)
    pid = max_prog_id()
    tap(p, '#h-begin'); wait_on(p, '#live', 5000)
    speed(p, 60)
    try:
        wait_on(p, '#rate', 40000); reached = True
    except Exception:
        reached = False
    p.wait_for_timeout(1800)
    durs = [r['duration_s'] for r in bag_rows_since(pid)]
    check("full: the practice ends on the rating by itself", reached)
    check("full: 4 halves of 90 s are logged", len(durs) == 4 and all(88 <= d <= 92 for d in durs), durs)
    check("full: the 'inked' line counts them", 'halves' in text(p, '#lv-logged') or '6:00' in text(p, '#r-eb'), (text(p, '#lv-logged'), text(p, '#r-eb')))
    harvest(h, 'full_run')
    p.close()


# ── B91 the outbox ───────────────────────────────────────────────────────────
@section
def outbox(h, X):
    print("\n[B91 the outbox keeps rounds through failures]")
    LOG = '**/api/gym/log-set'

    def one_logged_half(p):
        begin_to_round(p, 0, 1)
        run_to(p, 30)
        tap(p, '#lv-skip'); p.wait_for_timeout(900)

    # a) server down (500): queued, nothing dropped, syncs when it comes back
    p = fresh(h)
    p.route(LOG, lambda r: r.fulfill(status=500, content_type='application/json', body='{"ok":false,"error":"boom"}'))
    pid = max_prog_id()
    one_logged_half(p)
    p.wait_for_timeout(1500)
    q = p.evaluate("YANT.outbox().length")
    check("B91 a 500 keeps the half in the outbox", q >= 1, q)
    check("B91 the screen says it's waiting", 'waiting' in text(p, '#lv-logged'), text(p, '#lv-logged'))
    check("B91 nothing reached the DB while the server failed", not bag_rows_since(pid))
    p.unroute(LOG)
    p.evaluate("window.dispatchEvent(new Event('online'))")
    try:
        p.wait_for_function("YANT.outbox().length === 0", timeout=20000); synced = True
    except Exception:
        synced = False
    check("B91 once the server answers, the outbox syncs", synced and len(bag_rows_since(pid)) == 1, bag_rows_since(pid))
    p.evaluate("YANT.sess().stop()")
    p.close()

    # b) a validation 400 is dropped after one try
    p = fresh(h)
    hits = []
    p.route(LOG, lambda r: (hits.append(1), r.fulfill(status=400, content_type='application/json',
                                                      body='{"ok":false,"error":"reps out of range"}')))
    one_logged_half(p)
    p.wait_for_timeout(3000)
    check("B91 a validation 400 is dropped (not retried forever)", p.evaluate("YANT.outbox().length") == 0 and len(hits) == 1, len(hits))
    p.evaluate("YANT.sess().stop()")
    p.close()

    # c) a 403 (stale CSRF token) is kept, the token refreshed
    p = fresh(h)
    gets = []
    p.on('request', lambda r: r.method == 'GET' and r.url.rstrip('/').endswith('/train/muay-thai') and gets.append(r.url))
    p.route(LOG, lambda r: r.fulfill(status=403, content_type='text/html', body='<h1>Forbidden</h1>'))
    pid = max_prog_id()
    one_logged_half(p)
    p.wait_for_timeout(2500)
    check("B91 a 403 is kept for retry, not dropped", p.evaluate("YANT.outbox().length") >= 1)
    check("B91 a 403 refreshes the CSRF token (GET /train/muay-thai)", len(gets) >= 1, gets)
    p.unroute(LOG)
    p.evaluate("window.dispatchEvent(new Event('online'))")
    try:
        p.wait_for_function("YANT.outbox().length === 0", timeout=20000); synced = True
    except Exception:
        synced = False
    check("B91 the kept half syncs after the 403 clears", synced and len(bag_rows_since(pid)) == 1, bag_rows_since(pid))
    p.evaluate("YANT.sess().stop()")
    p.close()

    # d) a queued half flushes at boot even when the combo load fails
    reset_gym()
    h.new_context()
    ex = X['ids']['Jab · cross']
    entry = {'exercise_id': ex, 'duration_s': 77, 'setting': '90 s half', 'client_id': 'mytestboot0001', 'client_ts': int(time.time() * 1000)}
    h.ctx.add_init_script("try { if(!sessionStorage.getItem('__seeded')){ localStorage.setItem('mt_yant_outbox', JSON.stringify([%s])); "
                          "sessionStorage.setItem('__seeded', '1'); } } catch(e) {}" % json.dumps(entry))
    p = h.ctx.new_page()
    p.route('**/api/mt/combos', lambda r: r.fulfill(status=500, content_type='application/json', body='{"ok":false,"error":"down"}'))
    pid = max_prog_id()
    p.goto(h.base + URL)
    p.wait_for_timeout(3000)
    rows = bag_rows_since(pid)
    check("B91 the outbox flushes at boot even if the combos fail to load",
          len(rows) == 1 and rows[0]['duration_s'] == 77, rows)
    h.console_errors.clear()                          # every error in this section was forced
    p.close()


# ── reload mid-session (B103) ────────────────────────────────────────────────
def reload_to_prompt(p):
    p.reload(); p.wait_for_timeout(2500)
    wait_on(p, '#rs-pz', 8000)


@section
def reload(h, X):
    print("\n[B103 reload mid-session: resume]")
    p = fresh(h)
    pid = max_prog_id()
    begin_to_round(p, 0, 1)
    run_to(p, 40)
    t0 = sess(p, 's.t')
    reload_to_prompt(p)
    check("B103 reload: the resume prompt is offered", is_on(p, '#rs-pz'))
    sub = text(p, '#rs-sub')
    check("B103 reload: the prompt names the round and how far in", 'round ๑ of' in sub and '0:4' in sub, sub)
    tap(p, '#rs-go')
    wait_on(p, '#live', 5000)
    st = sess_state(p)
    check("B103 resume: back in round 1, paused at the saved second",
          st and st['phase'] == 'round' and st['ri'] == 0 and st['paused'] and abs(st['t'] - t0) < 3, (st, t0))
    check("B103 resume: the pause sheet says the page reloaded", is_on(p, '#lv-pz') and 'reloaded' in text(p, '#pz-sub'), text(p, '#pz-sub'))
    check("B103 resume: the current line is on screen", len(text(p, '#lv-word h3')) > 0, text(p, '#lv-word h3'))
    p.wait_for_timeout(1500)
    st2 = sess_state(p)
    check("B103 resume: no time passes while paused", abs(st2['t'] - st['t']) < .01, (st['t'], st2['t']))
    tap(p, '#pz-res')
    run_to(p, 110, fast=20)
    end_session(p)
    wait_on(p, '#rate', 5000)
    rows = bag_rows_since(pid)
    d = [r['duration_s'] for r in rows]
    check("B103 resume: the resumed half logs 90 s once, then the partial second half", len(d) == 2 and d[0] == 90 and 17 <= d[1] <= 23, rows)
    # the lines to rate survive a reload too
    saved = p.evaluate('() => YANT.saved()')
    check("B103 rate: the lines to rate are saved", bool(saved) and saved.get('stage') == 'rate' and len(saved.get('drilled') or []) == 2, saved)
    reload_to_prompt(p)
    check("B103 rate: the prompt offers to rate", text(p, '#rs-go') == 'rate the lines' and 'waiting to be rated' in text(p, '#rs-sub'),
          (text(p, '#rs-go'), text(p, '#rs-sub')))
    tap(p, '#rs-go')
    wait_on(p, '#rate', 5000)
    n = p.locator('#r-list .rl').count()
    check("B103 rate: both drilled lines come back to rate", n == 2, n)
    for i in range(n):
        p.locator('#r-list .rl').nth(i).locator('[data-r="ok"]').click()
    tap(p, '#r-seal')
    p.wait_for_timeout(1500)
    check("B103 rate: sealing clears the saved practice", p.evaluate('() => YANT.saved()') is None)
    check("B103 rate: nothing new was logged by the reloads", len(bag_rows_since(pid)) == 2, bag_rows_since(pid))
    harvest(h, 'reload')
    p.close()


@section
def reload_end(h, X):
    print("\n[B103 reload mid-session: end & rate / leave it]")
    p = fresh(h)
    pid = max_prog_id()
    begin_to_round(p, 0, 1)
    run_to(p, 50)
    reload_to_prompt(p)
    tap(p, '#rs-rate')
    wait_on(p, '#rate', 5000)
    d = [r['duration_s'] for r in bag_rows_since(pid)]
    check("B103 end & rate: the open half is logged up to the saved second", len(d) == 1 and 47 <= d[0] <= 51, d)
    check("B103 end & rate: the drilled line is up for rating", p.locator('#r-list .rl').count() == 1)
    harvest(h, 'reload_end')
    p.close()

    p = fresh(h)
    pid = max_prog_id()
    begin_to_round(p, 0, 1)
    run_to(p, 30)
    reload_to_prompt(p)
    tap(p, '#rs-drop')
    p.wait_for_timeout(500)
    check("B103 leave it: back on practice, the prompt is gone", is_on(p, '#home') and not is_on(p, '#rs-pz'))
    check("B103 leave it: the saved practice is cleared", p.evaluate('() => YANT.saved()') is None)
    check("B103 leave it: nothing is logged for the open half", bag_rows_since(pid) == [], bag_rows_since(pid))
    p.reload(); p.wait_for_timeout(2500)
    check("B103 leave it: a later reload doesn't ask again", not is_on(p, '#rs-pz'))
    harvest(h, 'reload_end')
    p.close()


@section
def reload_edges(h, X):
    print("\n[B103 reload just after a half switch / during rest]")
    p = fresh(h)
    pid = max_prog_id()
    begin_to_round(p, 0, 1)
    run_to(p, 95)                       # half 1 closed and logged at 90
    reload_to_prompt(p)
    tap(p, '#rs-go'); wait_on(p, '#live', 5000)
    tap(p, '#pz-res')
    run_to(p, 115)
    end_session(p); wait_on(p, '#rate', 5000)
    d = [r['duration_s'] for r in bag_rows_since(pid)]
    check("B103 a reload after the half switch doesn't log half 1 twice", len(d) == 2 and d[0] == 90 and 22 <= d[1] <= 27, d)
    harvest(h, 'reload_edges')
    p.close()

    p = fresh(h)
    begin_to_round(p, 0, 1)
    speed(p, 60); wait_phase(p, 'rest', 0, 15000); speed(p, 1)
    p.wait_for_timeout(500)
    reload_to_prompt(p)
    check("B103 rest: the prompt says resting before round 2", 'resting before round ๒' in text(p, '#rs-sub'), text(p, '#rs-sub'))
    tap(p, '#rs-go'); wait_on(p, '#live', 5000)
    st = sess_state(p)
    check("B103 rest: resumes in the rest, paused", st['phase'] == 'rest' and st['ri'] == 0 and st['paused'], st)
    check("B103 rest: shows what's next", 'next' in text(p, '#lv-word .md'), text(p, '#lv-word .md'))
    tap(p, '#pz-res')
    speed(p, 60); wait_phase(p, 'round', 1, 15000); speed(p, 1)
    check("B103 rest: round 2 starts after the resumed rest", sess(p, 's.phase') == 'round' and sess(p, 's.ri') == 1)
    harvest(h, 'reload_edges')
    p.close()


@section
def unreadable_names(h, X):
    print("\n[B102 combos named in the app's style]")
    c = db()
    ok_id = c.execute("INSERT INTO gym_exercises (name, tier, muscle_group, function, is_enabled, engagement, tracking_type, sort_order, is_weighted, exercise_class) "
                      "VALUES ('Lead roundhouse · cross', 3, 'cardio', 'muay_thai_bag', 1, '{}', 'time', 90, 0, 'strength')").lastrowid
    bad_id = c.execute("INSERT INTO gym_exercises (name, tier, muscle_group, function, is_enabled, engagement, tracking_type, sort_order, is_weighted, exercise_class) "
                       "VALUES ('Jab · spinning backfist', 3, 'cardio', 'muay_thai_bag', 1, '{}', 'time', 91, 0, 'strength')").lastrowid
    c.commit(); c.close()
    try:
        p = fresh(h)
        codes = p.evaluate('id => { const c = MT.byId(id); return c ? c.codes : null; }', ok_id)
        check("B102 a databank combo named 'Lead roundhouse · cross' is on the page", codes == ['LK', '2'], codes)
        p.wait_for_timeout(800)
        c = db(); r = c.execute('SELECT strikes FROM mt_combos WHERE exercise_id = ?', (ok_id,)).fetchone(); c.close()
        check("B102 its strikes are saved back to the server", bool(r) and json.loads(r['strikes']) == ['LK', '2'], r and r['strikes'])
        check("B102 an unreadable name is listed, not silently dropped", p.evaluate('() => YANT.skipped()') == ['Jab · spinning backfist'])
        tap(p, '#h-lib'); wait_on(p, '#lib', 5000)
        hint = text(p, '#l-skip')
        check("B102 the yant says which line is hidden and why", 'Jab · spinning backfist' in hint and 'databank' in hint, hint)
        harvest(h, 'unreadable_names')
        p.close()
    finally:
        c = db()
        c.execute('DELETE FROM mt_combos WHERE exercise_id IN (?, ?)', (ok_id, bad_id))
        c.execute('DELETE FROM gym_exercises WHERE id IN (?, ?)', (ok_id, bad_id))
        c.commit(); c.close()


def main():
    with Harness() as h:
        X = {'ids': seed_bank()}
        only = None
        import sys
        if len(sys.argv) > 1:
            only = set(sys.argv[1:])
        for fn in SECTIONS:
            if only and fn.__name__ not in only:
                continue
            try:
                fn(h, X)
            except Exception as e:
                traceback.print_exc()
                check("%s ran to the end" % fn.__name__, False, repr(e))
                harvest(h, fn.__name__)
        print("\n[errors]")
        check("no console or page errors across the page (forced failures excluded)", not ALL_ERRORS, ALL_ERRORS[:5])
    done()


if __name__ == '__main__':
    main()
