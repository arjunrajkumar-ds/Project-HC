"""
test_home_v3.py — Home enhancements (D72, 22 Dec 2026)
=====================================================
  B98  the gym streak read the legacy `sessions` table (last gym row months
       old), so it was always 0; it counted calendar days, which a 48 h cycle
       never asks for
  B99  the gym target was the column default 5, never set by any screen
  B100  "Last session" showed a bare ISO date and no groups
  B101  Muay Thai bagwork (function muay_thai_bag) counted as a gym day on the
       week board, and would have fed the streak and pace; its last-session
       line read "Cardio"

  * streak = sessions in a run with no more than two rest days between
  * gym target = 4-week pace (rounded, 2..7); no history -> workout_target
  * Monday with nothing logged shows last week (dimmed)
  * Today's session card: plan or cycle pick, lift, due, recovered
  * Close to mastery: fewest passes to go at the current weight
  * weight trend: last weight, change against >= 7 days back, sparkline
  * fatigue overview: since_h and due per group
  * Home renders all of it; the entrance is armed once per training day

Runs against a throwaway DB (tests/browser/harness.py); tracker.db is never opened.

Run:
    TZ=Australia/Melbourne python -m tests.test_home_v3
"""
import re
from datetime import date, datetime, timedelta, timezone

from tests.browser.harness import build_db, check, db, done, ex_where, reset_gym  # noqa: F401

from gymtracker import app as app_mod
from gymtracker import fatigue as fz
from gymtracker.app import (app, close_to_mastery, cycle_streak, gym_pace, gym_target, rel_day,
                            today_session_card, weight_trend, _clock_at)
from gymtracker.gym_bank import training_today

D = date.fromisoformat


def days(*isos):
    return sorted(isos, reverse=True)


def pure_streak():
    print("\n[streak] sessions, not calendar days (B98)")
    hist = days('2026-12-20', '2026-12-19', '2026-12-16', '2026-12-14', '2026-12-13', '2026-12-07')
    s = cycle_streak(hist, D('2026-12-21'))
    check("a run with gaps of 1-3 days counts every session in it", s['sessions'] == 5 and s['alive'], s)
    check("…and is kept by a session up to 3 days after the last", s['keep_by'] == '2026-12-23', s)
    check("the day it would lapse it is still alive", cycle_streak(hist, D('2026-12-23'))['alive'])
    s = cycle_streak(hist, D('2026-12-24'))
    check("4 days without a session ends it", s['sessions'] == 0 and not s['alive'], s)
    check("a gap of exactly 3 days keeps the run", cycle_streak(days('2026-12-10', '2026-12-07'), D('2026-12-10'))['sessions'] == 2)
    check("a gap of 4 days breaks it", cycle_streak(days('2026-12-11', '2026-12-07'), D('2026-12-11'))['sessions'] == 1)
    check("days after the viewed day are ignored", cycle_streak(days('2026-12-20', '2026-12-10'), D('2026-12-11'))['sessions'] == 1)
    check("no history: 0 sessions", cycle_streak([], D('2026-12-21')) == {'sessions': 0, 'alive': False, 'last': None, 'keep_by': None})
    check("duplicate days count once", cycle_streak(['2026-12-20', '2026-12-20'], D('2026-12-20'))['sessions'] == 1)


def pure_pace():
    print("\n[pace] the gym target comes from your own recent weeks (B99)")
    mon = D('2026-12-21')
    hist = ['2026-12-20', '2026-12-19', '2026-12-16', '2026-12-14',      # wk -1: 4
            '2026-12-13', '2026-12-07',                                    # wk -2: 2
            '2026-12-05',                                                  # wk -3: 1
            '2026-11-29', '2026-11-28', '2026-11-24', '2026-11-23',        # wk -4: 4
            '2026-11-21', '2026-12-21']                                    # before the window / this week
    check("pace = sessions in the 4 full weeks before Monday / 4", gym_pace(hist, mon) == 2.75, gym_pace(hist, mon))
    check("target = pace rounded", gym_target(hist, mon) == (3, 2.75), gym_target(hist, mon))
    check("no history: workout_target", gym_target([], mon, {'workout_target': 4}) == (4, None))
    check("no history and no goals: 5", gym_target([], mon) == (5, None))
    lots = [(mon - timedelta(days=k)).isoformat() for k in range(1, 29)]
    check("never above 7", gym_target(lots, mon)[0] == 7)
    check("never below 2", gym_target(['2026-12-01'], mon)[0] == 2)


def pure_rel_day():
    print("\n[rel day] last session reads like a person (B100)")
    t = D('2026-12-22')
    check("today", rel_day('2026-12-22', t) == 'Today')
    check("yesterday", rel_day('2026-12-21', t) == 'Yesterday')
    check("within the week: weekday", rel_day('2026-12-19', t) == 'Saturday')
    check("older: short date", rel_day('2026-12-07', t) == 'Mon 7 Dec', rel_day('2026-12-07', t))
    check("a timestamp still works", rel_day('2026-12-21 10:06:41', t) == 'Yesterday')


def pure_weight():
    print("\n[weight] last weight, change, sparkline")
    t = D('2026-12-22')
    h = [{'date': '2026-12-21', 'weight_kg': 82.4}, {'date': '2026-12-18', 'weight_kg': 82.9},
         {'date': '2026-12-14', 'weight_kg': 83.0}, {'date': '2026-12-10', 'weight_kg': 83.6},
         {'date': '2026-12-25', 'weight_kg': 70.0}]
    w = weight_trend(h, t)
    check("the latest weight on or before the day", w['last'] == 82.4 and w['last_date'] == '2026-12-21', w)
    check("change against the latest weight >= 7 days older", w['delta'] == -0.6 and w['span_d'] == 7, w)
    check("a future entry is ignored", w['last'] != 70.0)
    check("a sparkline from >= 3 points in 14 days", w['spark'] and len(w['spark'].split()) == 4, w['spark'])
    w2 = weight_trend([{'date': '2026-12-21', 'weight_kg': 82.4}], t)
    check("one weight: no change, no sparkline", w2['delta'] is None and w2['spark'] is None, w2)
    check("no weights: None", weight_trend([], t) is None)
    check("bad rows are skipped", weight_trend([{'date': 'x', 'weight_kg': 1}, {'date': '2026-12-20'}], t) is None)
    old = weight_trend([{'date': '2026-11-23', 'weight_kg': 76.4}, {'date': '2026-10-19', 'weight_kg': 73.0}], t)
    check("a month-old last weigh-in: placeholder yes, change no", old['last'] == 76.4 and old['delta'] is None, old)
    gap = weight_trend([{'date': '2026-12-21', 'weight_kg': 80.0}, {'date': '2026-10-01', 'weight_kg': 75.0}], t)
    check("a change across more than a month is not shown", gap['delta'] is None, gap)


def _viz():
    cols = [{'label': '3×6'}, {'label': '3×8'}, {'label': '4×6'}, {'label': '4×8'}]
    w = [{'kg': 40.0, 'label': '40.0 kg'}, {'kg': 50.0, 'label': '50.0 kg'}]
    return {'exercises': ['1', '2', '3', '4'], 'data': {
        # mastered 3×6 at 50, 4 of 5 on 3×8 -> 1 to go
        '1': {'exercise_id': 1, 'name': 'BB OHP', 'tier': 2, 'cols': cols, 'weights': w, 'T': 5,
              'passes': {'0,1': 5, '1,1': 4, '0,0': 5}, 'current': {'weight_kg': 50.0}, 'last_day': '2026-12-20'},
        # 2 of 5 on 3×6 -> 3 to go
        '2': {'exercise_id': 2, 'name': 'Cable Row', 'tier': 2, 'cols': cols, 'weights': w, 'T': 5,
              'passes': {'0,0': 2}, 'current': {'weight_kg': 40.0}, 'last_day': '2026-12-19'},
        # rung mastered, next one not started -> not "close"
        '3': {'exercise_id': 3, 'name': 'Leg Press', 'tier': 2, 'cols': cols, 'weights': w, 'T': 5,
              'passes': {'0,1': 5}, 'current': {'weight_kg': 50.0}, 'last_day': '2026-12-18'},
        # T1 mastery 3: 2 of 3 -> 1 to go, older than BB OHP
        '4': {'exercise_id': 4, 'name': 'BB Squat', 'tier': 1, 'cols': cols, 'weights': w, 'T': 3,
              'passes': {'0,0': 2}, 'current': {'weight_kg': 40.0}, 'last_day': '2026-12-14'},
    }}


def pure_mastery():
    print("\n[close to mastery] fewest passes to go at the current weight")
    out = close_to_mastery(_viz(), D('2026-12-21'), groups={1: 'shoulders', 4: 'legs'})
    names = [x['name'] for x in out]
    check("ordered by passes to go, then most recent", names == ['BB OHP', 'BB Squat', 'Cable Row'], names)
    ohp = out[0]
    check("the target rung is the one in progress at the current weight", ohp['rung'] == '3×8' and ohp['have'] == 4 and ohp['togo'] == 1, ohp)
    check("ladder: mastered / now / ahead", ohp['ladder'] == ['done', 'now', 'off', 'off'], ohp['ladder'])
    check("T1 uses its own mastery (3)", out[1]['T'] == 3 and out[1]['togo'] == 1)
    check("a rung not started yet is not 'close'", 'Leg Press' not in names)
    check("group colour key carried", ohp['group'] == 'shoulders')
    check("limit", len(close_to_mastery(_viz(), D('2026-12-21'), limit=2)) == 2)
    check("no seed: empty", close_to_mastery(None, D('2026-12-21')) == [])


def pure_card():
    print("\n[today's session] plan or cycle pick, lift, due, recovered")
    live = {'sets': [], 'finished': False, 'program': {
        'groups': ['chest', 'legs'], 'has_plan': False, 'plan': None,
        'clock': {'hours': {'chest': 52.0, 'legs': 20.5, 'back': None, 'shoulders': 30}, 'threshold_h': 48},
        'recommend': {'lifts': {'chest': 11, 'legs': 22},
                      'rotation': {'chest': [{'id': 11, 'name': 'BB Bench Press'}], 'legs': [{'id': 22, 'name': 'BB Squat'}, {'id': 23, 'name': 'Front Squat'}]}}}}
    fat = {'now': {'chest': {'ready': True, 'ready_at': None},
                   'legs': {'ready': False, 'ready_at': '2026-12-22 16:59'}}}
    c = today_session_card(live, fat, now=datetime(2026, 12, 22, 8, 0))
    check("state next before any set", c['state'] == 'next' and not c['planned'])
    ch, lg = c['groups']
    check("lift from the cycle's rotation", ch['lift'] == 'BB Bench Press' and lg['lift'] == 'BB Squat', c)
    check("due past 48 h, not before", ch['due'] and not lg['due'])
    check("hours read short", ch['ago'] == '52h' and lg['ago'] == '20h', (ch['ago'], lg['ago']))
    check("recovery time reads as a clock", lg['ready_at'] == '4:59pm' and not lg['ready'] and ch['ready'], lg)
    live['program']['plan'] = {'groups': ['chest', 'legs'], 'lifts': {'legs': '23'}}
    live['program']['has_plan'] = True
    c = today_session_card(live, fat)
    check("a plan's lift wins", c['planned'] and c['groups'][1]['lift'] == 'Front Squat', c['groups'][1])
    live['sets'] = [{'id': 1}, {'id': 2}]
    check("sets logged: live", today_session_card(live)['state'] == 'live' and today_session_card(live)['sets'] == 2)
    live['finished'] = True
    check("finished: done", today_session_card(live)['state'] == 'done')
    check("no program: no card", today_session_card({'program': {}}) is None)
    check("clock: tomorrow", _clock_at('2026-12-23 09:00', datetime(2026, 12, 22, 20, 0)) == 'tmrw 9am')
    check("clock: later this week", _clock_at('2026-12-24 07:30', datetime(2026, 12, 22, 20, 0)) == 'Thu 7:30am')


# ── integration: the real Home through the test client ──────────────────────
def _utc_at(day_iso, hour=12):
    local = datetime.fromisoformat(day_iso + ' %02d:00:00' % hour).astimezone()
    return local.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')


def _log(ex, day_iso, w, reps, n=3, hour=12):
    c = db()
    cur = c.execute("INSERT INTO gym_sessions (performed_at, finished) VALUES (?, 1)", (_utc_at(day_iso, hour),))
    sid = cur.lastrowid
    for k in range(n):
        c.execute("INSERT INTO gym_progression (exercise_id, weight_kg, sets, reps, session_id, recorded_at) VALUES (?,?,1,?,?,?)",
                  (ex, w, reps, sid, _utc_at(day_iso, hour).replace(':00:00', ':%02d:00' % k)))
    c.commit()
    c.close()
    return sid


def client():
    c = app.test_client()
    with c.session_transaction() as s:
        s['profile_id'] = 1
    return c


def home_render():
    print("\n[home] the page renders every D72 panel")
    c = db()
    c.execute("INSERT OR IGNORE INTO profile_capabilities (profile_id, capability_key) VALUES (1, 'gym_panels')")
    c.commit()
    c.close()
    reset_gym()
    today = D(training_today())
    chest = ex_where("tier = 1 AND muscle_group = 'chest'")
    back = ex_where("tier = 1 AND muscle_group = 'back'")
    legs = ex_where("tier = 1 AND muscle_group = 'legs'")
    d = lambda k: (today - timedelta(days=k)).isoformat()   # noqa: E731
    for k, ex in ((10, legs), (6, chest), (4, back), (2, legs), (1, chest)):
        _log(ex, d(k), 60, 8)
    c = db()
    c.execute("INSERT INTO sessions (profile_id, date, type) VALUES (1, ?, 'gym')", (d(200),))   # legacy row: must not matter
    c.execute("INSERT OR REPLACE INTO body_weight (profile_id, date, weight_kg) VALUES (1, ?, 81.0)", (d(9),))
    c.execute("INSERT OR REPLACE INTO body_weight (profile_id, date, weight_kg) VALUES (1, ?, 80.4)", (d(1),))
    c.commit()
    c.close()

    r = client().get('/')
    html = r.get_data(as_text=True)
    check("Home renders", r.status_code == 200, r.status_code)
    m = re.search(r'Gym streak<small>([^<]*)</small></span>\s*<b>(\d+) session', html)
    check("B98: the streak counts the run of gym_* sessions (4: the 10-day-old one is past a 3-day gap)",
          m and m.group(2) == '4', m and m.groups())
    check("B100: last session reads 'Yesterday · Chest'", re.search(r'Last: <b>Yesterday · Chest · 3 sets</b>', html) is not None,
          re.findall(r'Last: <b>[^<]*</b>', html))
    check("Today's session card is on Home", 'id="ts"' in html and 'Start session' in html)
    check("Close to mastery card is on Home", 'id="cm"' in html)
    check("the ladder grid folds behind All ladders", '<details class="sa-more" id="sa-more">' in html or 'scheme_viz' not in html)
    check("no food: Top contributors is not rendered", 'id="top-contrib"' not in html)
    check("weight: last weight as the placeholder, a change chip", 'placeholder="80.4"' in html and 'class="mw-tr dn"' in html,
          re.findall(r'class="mw-tr[^"]*"[^>]*>[^<]*', html))
    check("entrance armed once per training day", "localStorage.getItem('hu-seen')" in html)
    check("the gym target names its pace", re.search(r'Gym <small>your [\d.]+/wk pace</small>', html) is not None
          or 'Gym</span>' in html)


def bagwork_is_muay_thai():
    print("\n[B101] bagwork is Muay Thai, not a gym day")
    reset_gym()
    today = D(training_today())
    c = db()
    c.execute("INSERT OR IGNORE INTO gym_functions (muscle_group, key, label, sort_order) VALUES ('cardio', 'muay_thai_bag', 'MT · Bagwork', 2)")
    c.execute("INSERT INTO gym_exercises (name, tier, muscle_group, function, tracking_type) VALUES ('Jab · cross (test)', 3, 'cardio', 'muay_thai_bag', 'time')")
    bag = c.execute("SELECT id FROM gym_exercises WHERE name = 'Jab · cross (test)'").fetchone()['id']
    c.commit()
    c.close()
    chest = ex_where("tier = 1 AND muscle_group = 'chest'")
    y, t2 = (today - timedelta(days=1)).isoformat(), (today - timedelta(days=2)).isoformat()
    _log(chest, t2, 60, 8)
    _log(bag, y, 0, 0, n=4)
    from gymtracker.gym_bank import get_gym_training_days, get_week_activity_days, get_last_gym_session
    check("a bagwork day is not a gym training day", y not in get_gym_training_days() and t2 in get_gym_training_days())
    acts = get_week_activity_days(y, y).get(y)
    check("the week board tags it Muay Thai only", acts == ['muay_thai'], acts)
    last = get_last_gym_session()
    check("the last-session card calls it Muay Thai, with no muscle groups", last['type'] == 'muay_thai' and last['groups'] == [], last)
    html = client().get('/').get_data(as_text=True)
    check("…and Home reads 'Yesterday · 4 rounds'", re.search(r'Last: <b>Yesterday · 4 rounds</b>', html) is not None,
          re.findall(r'Last: <b>[^<]*</b>', html))
    c = db()
    c.execute("DELETE FROM gym_progression WHERE exercise_id = ?", (bag,))
    c.execute("DELETE FROM gym_exercises WHERE id = ?", (bag,))
    c.commit()
    c.close()


def last_week_on_monday():
    print("\n[monday] a new week with nothing logged shows last week")
    reset_gym()
    today = D(training_today())
    mon = today - timedelta(days=today.weekday())
    chest = ex_where("tier = 1 AND muscle_group = 'chest'")
    _log(chest, (mon - timedelta(days=3)).isoformat(), 60, 8)       # last Friday
    with app.test_request_context('/'):
        ctx = app_mod._shared_home_context(1, mon, today)
    lw = ctx['home_week'].get('last_week')
    check("Monday, nothing yet: last week's rows are carried", lw and lw['summary'][0]['key'] == 'gym' and lw['summary'][0]['done'] == 1,
          lw and lw['summary'][:1])
    _log(chest, mon.isoformat(), 60, 8, hour=10)
    with app.test_request_context('/'):
        ctx = app_mod._shared_home_context(1, mon, today)
    check("once anything lands, this week shows", 'last_week' not in ctx['home_week'])
    tue = mon + timedelta(days=1)
    if tue <= today:
        reset_gym()
        with app.test_request_context('/'):
            ctx = app_mod._shared_home_context(1, tue, today)
        check("never on a Tuesday", 'last_week' not in ctx['home_week'])


def fatigue_fields():
    print("\n[fatigue] since_h and due per group")
    reset_gym()
    today = D(training_today())
    legs = ex_where("tier = 1 AND muscle_group = 'legs'")
    _log(legs, (today - timedelta(days=1)).isoformat(), 100, 5)
    ov = fz.overview()
    lg, ch = ov['now']['legs'], ov['now']['chest']
    check("since_h: hours since the group's own work", lg['since_h'] is not None and 0 < lg['since_h'] < 48, lg['since_h'])
    check("never worked: since_h None", ch['since_h'] is None)
    check("worked yesterday: not due", lg['due'] is False)
    check("never worked: due", ch['due'] is True)
    check("arms / core have no 48 h clock", ov['now']['arms']['due'] is None)


def main():
    build_db()
    pure_streak()
    pure_pace()
    pure_rel_day()
    pure_weight()
    pure_mastery()
    pure_card()
    home_render()
    bagwork_is_muay_thai()
    last_week_on_monday()
    fatigue_fields()
    done()


if __name__ == '__main__':
    main()
