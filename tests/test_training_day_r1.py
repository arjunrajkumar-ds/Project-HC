"""
test_training_day_r1.py — /train's ACTUAL_TODAY is the 4 AM training day (R1)
============================================================================
Bug (fixed 16 Dec 2026, resume contract R1): /train and /train/past rendered
ACTUAL_TODAY from date.today() — the calendar date — while every server path
(sessions, log-set, prefill) uses the training day, which rolls over at 4 AM
(ROLLOVER_HOUR). Between midnight and 4 AM the page therefore thought "today"
was tomorrow: the date header offered a day with no session, back-dating
clamped against the wrong day, and the resume state (keyed by ACTUAL_TODAY)
was thrown away mid-session.

This suite runs the process in a timezone where the local time is ~2 AM right
now, so calendar date and training day differ, and renders both pages through
the real app (Flask test client, profile in the session, throwaway database).

Run:
    python3 -m tests.test_training_day_r1
"""
import datetime as _dt
import os
import re
import sys
import time

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

# A fixed-offset zone where it is 02:xx now (POSIX Etc/GMT signs are inverted).
_utc = _dt.datetime.now(_dt.timezone.utc)
_off = ((2 - _utc.hour + 12) % 24) - 12            # local = UTC + _off, in [-12, 11]
os.environ['TRAIN_TEST_TZ'] = 'Etc/GMT%+d' % (-_off) if _off else 'Etc/GMT'

from tests.browser.harness import build_db, check, done   # noqa: E402  (sets TZ, temp DB)
from gymtracker import gym_bank                            # noqa: E402
from gymtracker.app import app                             # noqa: E402


def main():
    build_db()
    lt = time.localtime()
    print("\n[R1] local time %02d:%02d in %s" % (lt.tm_hour, lt.tm_min, os.environ['TZ']))
    if not (0 <= lt.tm_hour < gym_bank.ROLLOVER_HOUR):
        check("set-up: local time is before the 4 AM rollover", False, lt)
        done()
    calendar = time.strftime('%Y-%m-%d', lt)
    training = gym_bank.training_today()
    check("set-up: training day is the day before the calendar date",
          training == (_dt.date.fromisoformat(calendar) - _dt.timedelta(days=1)).isoformat(), (training, calendar))

    c = app.test_client()
    with c.session_transaction() as s:
        s['profile_id'] = 1
    for path in ('/train', '/train?ui=cockpit', '/train/past'):
        r = c.get(path)
        m = re.search(r'const ACTUAL_TODAY = "(\d{4}-\d\d-\d\d)"', r.get_data(as_text=True))
        check("%s renders (200)" % path, r.status_code == 200, r.status_code)
        check("%s: ACTUAL_TODAY is the training day, not the calendar date" % path,
              bool(m) and m.group(1) == training, m and m.group(1))
    done()


if __name__ == '__main__':
    main()
