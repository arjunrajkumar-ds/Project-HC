"""
Run every test suite and print one summary.

    python3 -m tests.run_all              # unit/endpoint suites + browser suites
    python3 -m tests.run_all --no-browser # skip the headless-Chrome suites
    python3 -m tests.run_all -k cockpit   # only suites whose name contains "cockpit"

Each suite is a plain script (no pytest) that builds its own throwaway
database, so they run one per process. A suite passes when it exits 0.
Browser suites need Google Chrome (or `python3 -m playwright install chromium`).
"""
import argparse
import glob
import os
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def suites(browser):
    out = sorted(glob.glob(os.path.join(REPO, 'tests', 'test_*.py')))
    if browser:
        out += sorted(glob.glob(os.path.join(REPO, 'tests', 'browser', 'test_*.py')))
    return [os.path.relpath(p, REPO)[:-3].replace(os.sep, '.') for p in out]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-browser', action='store_true')
    ap.add_argument('-k', default='')
    ap.add_argument('-v', action='store_true', help='print every suite\'s output')
    a = ap.parse_args()
    env = dict(os.environ, TZ=os.environ.get('TRAIN_TEST_TZ', 'Australia/Melbourne'), PYTHONDONTWRITEBYTECODE='1')
    results = []
    for mod in suites(not a.no_browser):
        if a.k and a.k not in mod:
            continue
        t0 = time.time()
        try:
            p = subprocess.run([sys.executable, '-m', mod], cwd=REPO, env=env, capture_output=True, text=True, timeout=600)
            code, out = p.returncode, p.stdout + p.stderr
        except subprocess.TimeoutExpired as e:
            code, out = 124, (e.stdout or '') + '\nTIMEOUT'
        fails = [l.strip() for l in out.splitlines() if 'FAIL' in l]
        results.append((mod, code, time.time() - t0, fails))
        print('%-48s %s  %5.1fs%s' % (mod, 'ok  ' if code == 0 else 'FAIL', time.time() - t0,
                                       '' if code == 0 else '  (%d check%s)' % (len(fails), '' if len(fails) == 1 else 's')))
        if a.v or code != 0:
            for l in (out.splitlines() if a.v else fails or out.splitlines()[-15:]):
                print('      ' + l)
    bad = [r for r in results if r[1] != 0]
    print('\n%d suite(s), %d failed' % (len(results), len(bad)))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
