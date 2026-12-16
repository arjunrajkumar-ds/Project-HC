"""
test_service_worker.py — /train opens with no signal (D54), across updates
=========================================================================
  * review finding 2 (17 Dec): bumping the cache version (gt-train-v1 → v2)
    made `activate` delete every other cache — including the one holding the
    kept /train page — so the first offline open after an update showed
    "No connection". The kept page must be carried into the new cache.
  * D54 end to end: once the worker has a kept page, an offline navigation to
    /train is served from it, tagged data-sw-cache, with ACTUAL_TODAY moved to
    today's training day.
  * the cockpit files are precached (v2), so the cockpit skin works offline.

Run:
    python3 -m tests.browser.test_service_worker
"""
import re

from tests.browser.harness import Harness, check, done

OLD_PAGE = ('<!doctype html><html><head><title>Train</title></head><body>'
            '<script>const ACTUAL_TODAY = "2000-01-01";</script><p id="kept">kept copy</p></body></html>')


def main():
    with Harness() as h:
        ctx = h.browser.new_context(viewport={'width': 390, 'height': 844}, service_workers='allow')
        ctx.add_cookies([h.session_cookie()])
        p = ctx.new_page()
        p.goto(h.base + '/no-such-page')                    # a same-origin document that doesn't register the worker
        # The phone as it was before the update: v1 holds the kept /train.
        p.evaluate("""async page => { const c = await caches.open('gt-train-v1');
            await c.put('/train', new Response(page, {headers: {'Content-Type': 'text/html; charset=utf-8', 'X-Gymtracker': '1'}})); }""",
                   OLD_PAGE)
        state = p.evaluate("""async () => {
            const reg = await navigator.serviceWorker.register('/sw.js', {scope: '/'});
            await navigator.serviceWorker.ready;
            for(let i = 0; i < 50 && !(reg.active && reg.active.state === 'activated'); i++) await new Promise(r => setTimeout(r, 100));
            const keys = await caches.keys();
            const v = keys.find(k => k !== 'gt-train-v1') || null;
            const kept = v ? await (await caches.open(v)).match('/train') : null;
            const pre = v ? (await (await caches.open(v)).keys()).map(r => new URL(r.url).pathname) : [];
            return {keys, v, kept: kept ? await kept.text() : null, pre};
        }""")
        print("\n[update]")
        check("the new worker activates with its own cache", bool(state['v']) and state['v'] != 'gt-train-v1', state['keys'])
        check("the old cache is deleted", 'gt-train-v1' not in state['keys'], state['keys'])
        check("the kept /train page is carried into the new cache (review 2)", bool(state['kept']) and 'kept copy' in state['kept'],
              state['kept'] and state['kept'][:80])
        check("the cockpit files are precached",
              {'/static/js/train_cockpit.js', '/static/css/train_cockpit.css'} <= set(state['pre']), state['pre'])

        print("\n[offline open, D54]")
        ctx.set_offline(True)
        p2 = ctx.new_page()
        try:
            p2.goto(h.base + '/train', timeout=15000)
            html = p2.content()
        except Exception as e:                               # the worker served nothing
            html = 'ERROR ' + str(e)
        check("offline /train is served from the kept copy", 'kept copy' in html, html[:120])
        check("…tagged as a cached copy", 'data-sw-cache' in html, re.findall(r'<html[^>]*>', html)[:1])
        m = re.search(r'const ACTUAL_TODAY = "(\d{4}-\d\d-\d\d)"', html)
        check("…with ACTUAL_TODAY moved off the stale day", bool(m) and m.group(1) != '2000-01-01', m and m.group(1))
        ctx.close()
    done()


if __name__ == '__main__':
    main()
