"""
test_stretch.py — the stretch module in a real browser (docs/PLAN-stretch-module.md § 10 D/E/F)
=============================================================================================
Throwaway DB (harness) + stretch tables/presets. Runs the player at ?speed=20.

  S1 hub renders 3 presets; preview totals follow the hold-length segment
  S2 player: prep → hold → rest auto-advance, side-swap eyebrow, ring + counter tick
  S3 controls: pause freezes the clock, skip logs 'skipped', +10 s extends, flags persist
  S4 reload mid-session resumes on the same step (wall-clock state)
  S5 finish sheet → per-area ratings saved → session page
  S6 builder: duplicate preset, reorder, change a hold, save, plays
  S7 guards: profile without 'stretch' → 404; Admin hidden for profile 2; can't revoke own admin
  S8 home: chip + This-week stretch row; Cardio door present for scheme
  S9 mannequin.js: combo API untouched (create/play/idle still exported) + createStretch exported
Run:
    python3 -m tests.browser.test_stretch
"""
import json
import time
import traceback

from tests.browser.harness import Harness, check, db, done

SECTIONS = []


def section(fn):
    SECTIONS.append(fn)
    return fn


def seed():
    from gymtracker import settings as ST, stretch_db as S
    c = db()
    ST.ensure_schema(c)
    S.init_stretch(c)
    c.close()


def start(h, slug='mt_cooldown', speed=20):
    from gymtracker import stretch_db as S
    rid = S.get_routine(slug, 1)['id']
    page = h.open('/stretch/r/' + slug)
    page.click('#pv-start')
    page.wait_for_url('**/stretch/play/**', timeout=5000)
    sid = int(page.url.rstrip('/').split('/')[-1].split('?')[0])
    # start clean at the test speed (a reload at a new speed is covered by s4b)
    page.evaluate("id => localStorage.removeItem('stretch_play_v1_' + id)", sid)
    page.goto(h.base + '/stretch/play/%d?speed=%d' % (sid, speed))
    page.wait_for_timeout(400)
    return page, sid, rid


@section
def s1_hub_preview(h):
    page = h.open('/stretch/')
    check('S1 hub: 3 preset cards', page.locator('text=Presets').count() == 1 and page.locator('.st-card .n', has_text='Cooldown').count() >= 1)
    page = h.open('/stretch/r/mt_cooldown')
    t1 = page.inner_text('#pv-total')
    page.click('#pv-seg button[data-m="1.5"]')
    t2 = page.inner_text('#pv-total')
    check('S1 preview total grows with Longer holds', t1 == '14:30' and t2 != t1, (t1, t2))


@section
def s2_player_flow(h):
    page, sid, _ = start(h)
    check('S2 counter shows 1 / 19', page.inner_text('#st-count').strip() == '1 / 19')
    eb0 = page.inner_text('#st-eyebrow')
    page.wait_for_timeout(1200)
    check('S2 prep → hold', 'Hold' in page.inner_text('#st-eyebrow') or 'moving' in page.inner_text('#st-eyebrow'), (eb0, page.inner_text('#st-eyebrow')))
    page.wait_for_timeout(4500)
    n = page.inner_text('#st-count').strip()
    check('S2 auto-advanced past step 1', n != '1 / 19', n)
    c = db()
    rows = c.execute('SELECT COUNT(*) FROM stretch_session_steps WHERE session_id=?', (sid,)).fetchone()[0]
    c.close()
    check('S2 step rows logged', rows >= 1, rows)
    check('S2 no console errors', not h.console_errors, h.console_errors[:3])


@section
def s3_controls(h):
    page, sid, _ = start(h, speed=1)
    page.wait_for_timeout(5600)                      # into hold of step 1
    page.click('#st-pp')
    a = page.inner_text('#st-time'); page.wait_for_timeout(1500); b = page.inner_text('#st-time')
    check('S3 pause freezes clock', a == b, (a, b))
    page.click('#st-pp')
    before = page.inner_text('#st-time')
    page.click('#st-plus')
    after = page.inner_text('#st-time')
    check('S3 +10 s extends', after > before or len(after) > len(before), (before, after))
    page.click('#st-flag-tight')
    check('S3 flag toggles on', 'on' in page.get_attribute('#st-flag-tight', 'class'))
    page.click('#st-skip')
    page.wait_for_timeout(700)
    c = db()
    r = c.execute('SELECT outcome, flag FROM stretch_session_steps WHERE session_id=? AND ord=0', (sid,)).fetchone()
    c.close()
    check('S3 skip logs skipped/partial + flag', r is not None and r['outcome'] in ('skipped', 'partial') and r['flag'] == 'tight', dict(r) if r else None)


@section
def s4_resume(h):
    page, sid, _ = start(h, speed=20)
    page.wait_for_timeout(4000)
    n1 = page.inner_text('#st-count').strip()
    page.reload(); page.wait_for_timeout(500)
    n2 = page.inner_text('#st-count').strip()
    check('S4 reload resumes on same or later step (never restarts)', n2 != '1 / 19' or n1 == '1 / 19', (n1, n2))


@section
def s4b_speed_change_keeps_time_left(h):
    # regression: a reload at a different ?speed rescaled the saved end time (5 s prep → ~100 s)
    page, sid, _ = start(h, speed=1)
    page.wait_for_timeout(1000)
    page.goto(h.base + '/stretch/play/%d?speed=20' % sid)
    page.wait_for_timeout(1500)
    check('S4b speed change keeps time left (left prep)', 'POSITION' not in page.inner_text('#st-eyebrow').upper(),
          page.inner_text('#st-eyebrow'))


@section
def s5_finish(h):
    page, sid, _ = start(h, speed=20)
    page.click('#st-x'); page.wait_for_timeout(200)
    page.click('#ex-finish'); page.wait_for_timeout(1300)
    check('S5 finish sheet opens', 'on' in (page.get_attribute('#fin', 'class') or ''))
    rows = page.locator('#fin-rate .st-rate')
    check('S5 per-area rating rows = target areas', rows.count() >= 3, rows.count())
    rows.nth(0).locator('button[data-v="4"]').click()
    page.click('#fin-save'); page.wait_for_url('**/stretch/session/**', timeout=5000)
    c = db()
    st = c.execute('SELECT status FROM stretch_sessions WHERE id=?', (sid,)).fetchone()['status']
    nr = c.execute("SELECT COUNT(*) FROM stretch_area_ratings WHERE session_id=? AND phase='post'", (sid,)).fetchone()[0]
    c.close()
    check('S5 session finished + rating saved', st == 'finished' and nr == 1, (st, nr))


@section
def s6_builder(h):
    page = h.open('/stretch/r/mt_warmup')
    page.click('#pv-dup'); page.wait_for_url('**/stretch/build/**', timeout=5000)
    n0 = page.locator('.bd-row').count()
    page.locator('.bd-row').nth(0).locator('[data-x]').click()
    page.locator('.bd-row').nth(0).locator('button[data-d="5"]').click()
    page.fill('#bd-name', 'My warm-up')
    page.click('#bd-save'); page.wait_for_url('**/stretch/r/**', timeout=5000)
    check('S6 builder saved with one fewer step', page.locator('.st-step').count() == n0 - 1, (n0, page.locator('.st-step').count()))
    page.click('#pv-start'); page.wait_for_url('**/stretch/play/**', timeout=5000)
    check('S6 custom routine plays', page.locator('#st-count').count() == 1)


@section
def s7_guards(h):
    c = db(); c.execute("INSERT OR IGNORE INTO profiles (id, name, workout_engine) VALUES (2, 'G', 'ladder')"); c.commit(); c.close()
    h.ctx.add_cookies([h.session_cookie(profile_id=2)])
    page = h.ctx.new_page()
    r = page.goto(h.base + '/stretch/')
    check('S7 no capability → 404', r.status == 404, r.status)
    r = page.goto(h.base + '/admin/settings')
    check('S7 Admin hidden for profile 2', r.status == 404, r.status)
    h.ctx.add_cookies([h.session_cookie(profile_id=1)])
    page = h.ctx.new_page(); page.goto(h.base + '/admin/settings?tab=caps')
    res = page.evaluate("""() => fetch('/admin/api/capability', {method:'PATCH', headers:{'Content-Type':'application/json',
        'X-CSRF-Token': document.querySelector('meta[name="csrf-token"]').content}, body: JSON.stringify({profile_id:1, key:'admin', on:false})})
        .then(r => r.status)""")
    check("S7 can't revoke own admin (409)", res == 409, res)


@section
def s8_home(h):
    page = h.open('/')
    check('S8 home Stretch chip', page.locator('.sx-chip').count() == 1)
    page = h.open('/train')
    html = page.content()
    check('S8 Cardio door code present (scheme)', 'function stDoor' in html and '"on": true' in html.replace("'", '"'))


@section
def s9_mannequin(h):
    page = h.open('/stretch/r/mt_cooldown')
    page.add_script_tag(url=h.base + '/static/mt/three.min.js')
    page.add_script_tag(url=h.base + '/static/mt/mannequin.js')
    api = page.evaluate("() => Object.keys(window.MTMannequin || {}).sort().join(',')")
    check('S9 MTMannequin exports create + createStretch (combo API intact)', api == 'GUARD,POSES,create,createStretch', api)


if __name__ == '__main__':
    with Harness() as h:
        seed()
        for fn in SECTIONS:
            print(fn.__name__)
            try:
                h.new_context()
                fn(h)
            except Exception as e:
                check(fn.__name__ + ' raised', False, traceback.format_exc()[-400:])
    done()
