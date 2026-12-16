/* Service worker: /train opens with no signal (logic/shared/session-model.md, D54).

   Only two things are intercepted, and everything else goes straight to the network:
     /train navigations   network first (6 s); a good copy is kept; offline → the kept copy
     /static/*            network first (4 s), kept for offline; never stale when online

   The kept /train is rewritten as it is served offline: ACTUAL_TODAY is moved to
   today's training day (4 AM rollover), and <html> is tagged data-sw-cache /
   data-sw-from so the page restores its newest saved state, or starts today's
   empty session if the copy is from an earlier day.

   Browsers only allow service workers over https (or localhost): via ngrok it
   works; on plain http over the LAN it simply never registers. */
const V = 'gt-train-v2', PAGE = '/train';
// v2: the cockpit skin (train_cockpit.*). /train serves either skin from the
// train_ui cookie at the same URL, so the kept page is whichever was used last.
const STATIC_PRECACHE = ['/static/js/train_cycle.js', '/static/css/train_cycle.css',
                         '/static/js/name_match.js', '/static/js/train_past.js',
                         '/static/js/train_cockpit.js', '/static/css/train_cockpit.css'];

self.addEventListener('install', e => {
  self.skipWaiting();
  e.waitUntil(caches.open(V).then(c => c.addAll(STATIC_PRECACHE)).catch(() => {}));
});
self.addEventListener('activate', e => {
  e.waitUntil((async () => {
    // A version bump must not cost the phone its kept /train: carry the page
    // over from the old cache before deleting it, or the first offline open
    // after an update finds nothing and shows "No connection".
    const keys = await caches.keys(), cur = await caches.open(V);
    if(!(await cur.match(PAGE))) for(const k of keys){
      if(k === V) continue;
      const old = await (await caches.open(k)).match(PAGE);
      if(old){ await cur.put(PAGE, old); break; }
    }
    for(const k of keys) if(k !== V) await caches.delete(k);
    await self.clients.claim();
  })());
});

// Only cache what our own app served (not ngrok's interstitial, not a login redirect).
const ours = r => r && r.ok && !r.redirected && r.headers.get('X-Gymtracker') === '1';
const timeout = (p, ms) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), ms))]);
function trainingDay(d){
  const t = new Date(d.getTime() - 4 * 3600e3);
  return t.getFullYear() + '-' + String(t.getMonth() + 1).padStart(2, '0') + '-' + String(t.getDate()).padStart(2, '0');
}

self.addEventListener('fetch', e => {
  const req = e.request, url = new URL(req.url);
  if(url.origin !== self.location.origin || req.method !== 'GET') return;
  if(req.mode === 'navigate' && url.pathname === PAGE) return e.respondWith(page(req, url));
  if(url.pathname.startsWith('/static/')) return e.respondWith(stat(req));
});

async function page(req, url){
  const cache = await caches.open(V);
  try {
    // The header skips ngrok's browser warning page, so the copy we keep is ours.
    const r = await timeout(fetch(url.href, {headers: {'ngrok-skip-browser-warning': '1'}, credentials: 'same-origin'}), 6000);
    if(ours(r)){
      if(!url.searchParams.has('date')) cache.put(PAGE, r.clone());   // only today's view is kept
      return r;
    }
    return fetch(req);                     // a redirect (sign-in) or an error page: let the browser handle it
  } catch(err){
    const kept = await cache.match(PAGE);
    if(!kept) return fetch(req).catch(() => new Response(
      '<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><body style="background:#0a0b0d;color:#d5dae0;font:15px system-ui;padding:24px">'
      + '<h2>No connection</h2><p>Open Train once while you have signal, and it will be kept on this phone for next time.</p>',
      {headers: {'Content-Type': 'text/html; charset=utf-8'}}));
    let html = await kept.text();
    const m = html.match(/const ACTUAL_TODAY = "(\d{4}-\d{2}-\d{2})"/), from = m ? m[1] : '', today = trainingDay(new Date());
    html = html.replace(/const ACTUAL_TODAY = "\d{4}-\d{2}-\d{2}"/, 'const ACTUAL_TODAY = "' + today + '"')
               .replace('<html', '<html data-sw-cache="1" data-sw-from="' + from + '"');
    return new Response(html, {headers: {'Content-Type': 'text/html; charset=utf-8'}});
  }
}

async function stat(req){
  const cache = await caches.open(V);
  try {
    const r = await timeout(fetch(req), 4000);
    if(r.ok) cache.put(req, r.clone());
    return r;
  } catch(err){
    return (await cache.match(req)) || (await cache.match(req, {ignoreSearch: true})) || new Response('', {status: 504});
  }
}
