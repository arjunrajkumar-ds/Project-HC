"""
test_mt_engine.py — runs tests/js/mt_engine.test.js (the Muay Thai practice
engine, static/mt/engine.js) under node so tests.run_all picks it up.

Bugs pinned there: B84 B85 B87 B88 B89 B90 B93 (see the JS file's header).

Run:
    python -m tests.test_mt_engine
"""
import os
import shutil
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(REPO, 'tests', 'js', 'mt_engine.test.js')


def main():
    node = shutil.which('node')
    if not node:
        print("  ok  — node not installed; engine checks skipped (install Node.js to run tests/js/mt_engine.test.js)")
        print("\n0 failure(s)")
        sys.exit(0)
    p = subprocess.run([node, JS], cwd=REPO, capture_output=True, text=True, timeout=120)
    fails = 0
    for line in (p.stdout + p.stderr).splitlines():
        if line.startswith('PASS - '):
            print("  ok  — " + line[7:].strip())
        elif line.startswith('FAIL - '):
            fails += 1
            print("  FAIL — " + line[7:].strip())
        elif line.strip():
            print("        " + line.strip())
    if p.returncode and not fails:
        fails = 1
        print("  FAIL — node exited %d" % p.returncode)
    print("\n%d failure(s)" % fails)
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
