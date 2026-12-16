"""
test_home_v2.py — Home v2 status rules (docs/PLAN-home-redesign-v2.md)
=====================================================================
  * calories: within ±10% = hit, 10–25% off = partial, >25% off / nothing = missed
  * protein: >=100% hit, 70–99% partial, <70% missed
  * profile-1 capabilities gym_panels + food_goals are seeded by init_db

Run:
    python -m tests.test_home_v2
"""
import os
import sys

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

import tempfile  # noqa: E402

# Never touch the live tracker.db: every module that opens the DB is pointed at
# a throwaway file BEFORE gymtracker.app is imported, and init_db() builds it.
_fd, _DB = tempfile.mkstemp(suffix='.db')
os.close(_fd)
os.environ['GYMTRACKER_DB'] = _DB
from gymtracker import database, gym_bank  # noqa: E402
database.DB_PATH = gym_bank.DB_PATH = _DB
assert not database.DB_PATH.endswith('tracker.db')

from gymtracker.app import home_cal_status, home_prot_status  # noqa: E402

_FAILS = []


def check(cond, msg):
    print(('  ok   ' if cond else '  FAIL ') + msg)
    if not cond:
        _FAILS.append(msg)


def main():
    check(home_cal_status(2300, 2300) == 'hit', 'cal on goal = hit')
    check(home_cal_status(2530, 2300) == 'hit', 'cal +10% = hit')
    check(home_cal_status(2070, 2300) == 'hit', 'cal -10% = hit')
    check(home_cal_status(2600, 2300) == 'par', 'cal +13% = partial')
    check(home_cal_status(1600, 2300) == 'mis', 'cal -30% = missed')
    check(home_cal_status(0, 2300) == 'mis', 'nothing logged = missed')
    check(home_cal_status(2000, 0) == 'rest', 'no goal = rest')
    check(home_prot_status(180, 180) == 'hit', 'protein 100% = hit')
    check(home_prot_status(130, 180) == 'par', 'protein 72% = partial')
    check(home_prot_status(100, 180) == 'mis', 'protein 56% = missed')

    db = database
    db.init_db()
    caps = db.get_profile_capabilities(1)
    check({'gym_panels', 'food_goals', 'nicotine_counter'} <= caps, 'profile 1 holds home caps')
    for pid in (2, 3):
        c = db.get_profile_capabilities(pid)
        check(not ({'gym_panels', 'food_goals', 'nicotine_counter'} & c), 'profile %d holds none' % pid)

    try:
        os.unlink(_DB)
    except OSError:
        pass
    print('\n%d failure(s)' % len(_FAILS))
    sys.exit(1 if _FAILS else 0)


if __name__ == '__main__':
    main()
