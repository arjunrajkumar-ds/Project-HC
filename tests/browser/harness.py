"""
Real-browser test harness for /train (classic and cockpit).

Each test module gets:
  * a throwaway SQLite database built from tests/fixtures/schema.sql (the
    production schema, no rows) and seeded with tests/fixtures/bank.json
    (the exercise catalogue) and one profile;
  * the real Flask app (gymtracker.app) on a random localhost port, in a
    background thread;
  * Google Chrome (headless, through Playwright's channel="chrome", so nothing
    is downloaded) at an iPhone-sized viewport, signed in through a Flask
    session cookie the harness signs itself.

tracker.db is never opened: both module-level DB paths are pointed at the
temp file before anything connects, and the harness refuses to start if
either still names tracker.db.

Use:
    from tests.browser.harness import Harness, check, done
    with Harness() as h:
        page = h.open('/train?ui=cockpit')
        ...
    done()

Run every browser module:  python3 -m tests.run_all --browser
"""
import json
import os
import socket
import sqlite3
import sys
import tempfile
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURES = os.path.join(REPO, 'tests', 'fixtures')
if REPO not in sys.path:
    sys.path.insert(0, REPO)

os.environ['TZ'] = os.environ.get('TRAIN_TEST_TZ', 'Australia/Melbourne')
try:
    time.tzset()
except AttributeError:
    pass

_fd, DB = tempfile.mkstemp(suffix='.db', prefix='gt-browser-')
os.close(_fd)
os.environ['GYMTRACKER_DB'] = DB

from gymtracker import database, gym_bank   # noqa: E402
database.DB_PATH = DB
gym_bank.DB_PATH = DB
for _m in (database, gym_bank):
    assert os.path.abspath(_m.DB_PATH) == os.path.abspath(DB), 'refusing to run: a DB path still points elsewhere'
    assert not _m.DB_PATH.endswith('tracker.db')

FAILS = []
VIEWPORT = {'width': 390, 'height': 844}


def check(label, cond, detail=''):
    print(("  ok  — " if cond else "  FAIL — ") + label + ('' if cond or not detail else '  [' + str(detail)[:300] + ']'))
    if not cond:
        FAILS.append(label)
    return cond


def done():
    try:
        os.unlink(DB)
    except OSError:
        pass
    print("\n%d failure(s)" % len(FAILS))
    sys.exit(1 if FAILS else 0)


def build_db(path=DB):
    """Schema + exercise catalogue + profile 1 ('scheme' engine, which /train runs on)."""
    conn = sqlite3.connect(path)
    conn.executescript(open(os.path.join(FIXTURES, 'schema.sql')).read())
    bank = json.load(open(os.path.join(FIXTURES, 'bank.json')))
    for f in bank['functions']:
        conn.execute("INSERT INTO gym_functions (muscle_group, key, label, sort_order) VALUES (?,?,?,?)",
                     (f['muscle_group'], f['key'], f['label'], f['sort_order']))
    cols = [c for c in bank['exercises'][0].keys()]
    for e in bank['exercises']:
        conn.execute("INSERT INTO gym_exercises (%s) VALUES (%s)" % (', '.join(cols), ', '.join('?' * len(cols))),
                     [e[c] for c in cols])
    conn.execute("INSERT INTO profiles (id, name, workout_engine) VALUES (1, 'Test', 'scheme')")
    conn.execute("INSERT INTO gym_meta (key, value) VALUES ('d59_t1_warm_frozen', '1')")
    conn.commit()
    conn.close()


def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def ex_id(name):
    c = db()
    r = c.execute("SELECT id FROM gym_exercises WHERE name = ?", (name,)).fetchone()
    c.close()
    assert r, 'no exercise named %r in the fixture bank' % name
    return r['id']


def ex_where(sql, params=()):
    """First exercise id matching a WHERE clause (for picking by tier/group)."""
    c = db()
    r = c.execute("SELECT id FROM gym_exercises WHERE is_enabled = 1 AND " + sql + " ORDER BY sort_order, id LIMIT 1", params).fetchone()
    c.close()
    assert r, 'no exercise matches ' + sql
    return r['id']


def reset_gym():
    """Wipe everything a session writes, keeping the bank."""
    c = db()
    for t in ('gym_progression', 'gym_sessions', 'gym_day_plans', 'gym_recovery_events'):
        c.execute("DELETE FROM %s" % t)
    c.commit()
    c.close()


def _free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Harness:
    def __init__(self, ui='classic'):
        self.ui = ui
        self.server = None
        self.pw = None
        self.browser = None
        self.ctx = None
        self.console_errors = []

    # ── server ──────────────────────────────────────────────────────────────
    def __enter__(self):
        build_db()
        import logging
        logging.getLogger('werkzeug').setLevel(logging.ERROR)
        from werkzeug.serving import make_server
        from gymtracker.app import app
        self.app = app
        app.config['TESTING'] = True
        self.port = _free_port()
        self.server = make_server('127.0.0.1', self.port, app, threaded=True)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = 'http://127.0.0.1:%d' % self.port
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        try:
            self.browser = self.pw.chromium.launch(channel='chrome', headless=True)
        except Exception:                                  # no system Chrome: Playwright's own build, if installed
            self.browser = self.pw.chromium.launch(headless=True)
        self.new_context()
        return self

    def __exit__(self, *a):
        for x in (self.ctx, self.browser):
            try:
                x and x.close()
            except Exception:
                pass
        try:
            self.pw and self.pw.stop()
        except Exception:
            pass
        if self.server:
            self.server.shutdown()
        return False

    # ── browser ─────────────────────────────────────────────────────────────
    def session_cookie(self, **extra):
        data = {'profile_id': 1, 'csrf_token': 'test-csrf-token'}
        data.update(extra)
        ser = self.app.session_interface.get_signing_serializer(self.app)
        return {'name': self.app.config.get('SESSION_COOKIE_NAME', 'session'), 'value': ser.dumps(data),
                'url': self.base}

    def new_context(self, reduced_motion='reduce', offline=False):
        """A fresh browser profile: empty localStorage, signed in. Reduced motion
        by default so springs and folds settle at once; tests that need the
        motion path pass reduced_motion='no-preference'."""
        if self.ctx:
            self.ctx.close()
        self.ctx = self.browser.new_context(viewport=VIEWPORT, reduced_motion=reduced_motion,
                                            service_workers='block', has_touch=False)
        self.ctx.add_cookies([self.session_cookie()])
        if offline:
            self.ctx.set_offline(True)
        self.console_errors = []
        return self.ctx

    def open(self, path='/train', wait_ms=900):
        page = self.ctx.new_page()
        page.on('console', lambda m: m.type == 'error' and 'vibrate' not in m.text
                and 'Failed to load resource' not in m.text and self.console_errors.append(m.text))
        page.on('response', lambda r: r.status >= 400 and 'favicon' not in r.url
                and self.console_errors.append('HTTP %d %s' % (r.status, r.url)))
        page.on('pageerror', lambda e: self.console_errors.append('pageerror: ' + str(e)))
        page.goto(self.base + path)
        page.wait_for_load_state('networkidle')
        page.wait_for_timeout(wait_ms)
        return page

    # ── server-side state helpers (the same calls the endpoints make) ───────
    def start_session(self):
        return gym_bank.get_or_create_today_gym_session()

    def log(self, ex, weight=None, reps=None, duration_s=None, minutes_ago=0, session_id=None):
        """Log a set through gym_bank (as /api/gym/log-set does), back-stamped
        `minutes_ago` so tests can lay out a session in time."""
        sid = session_id or self.start_session()
        kw = {}
        if duration_s is not None:
            kw['duration_s'] = duration_s
        set_id = gym_bank.log_gym_set(ex, weight, reps, session_id=sid, **kw)
        if minutes_ago:
            c = db()
            c.execute("UPDATE gym_progression SET recorded_at = datetime('now', ?) WHERE id = ?",
                      ('-%d minutes' % minutes_ago, set_id))
            c.commit()
            c.close()
        return set_id

    def api(self, page, method, url, body=None):
        """Call an endpoint from inside the page (cookies + CSRF as the app does)."""
        return page.evaluate("""async ([m, u, b]) => {
            const r = await fetch(u, {method: m, headers: {'Content-Type': 'application/json',
                'X-CSRF-Token': document.querySelector('meta[name=csrf-token]').content},
                body: b == null ? undefined : JSON.stringify(b)});
            let d = null; try { d = await r.json(); } catch(e) {}
            return {status: r.status, data: d};
        }""", [method, url, body])
