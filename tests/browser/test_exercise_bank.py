"""
test_exercise_bank.py — the exercise bank page (/exercise-db), 19 Dec 2026
=========================================================================
The bank was rebuilt as muscle group → function → exercise with sorting and
filters. These checks pin what the layout promises:

  * every group lists its functions (chip row + proportion bar) and each
    function is a band with its own count
  * strength / bodyweight is a filter, so a group appears once
  * sorting reorders within a function and never moves an exercise to
    another function; "Your order" restores the hand order
  * ▲▼ hand-ordering is offered only in Your order with no filter, and saves
  * search opens the groups it matches; clearing it restores your open groups
  * the recency LED: this week / ≤ 3 weeks / older / never
  * no sideways scroll at 320–414 px; no console errors

Run:
    python3 -m tests.browser.test_exercise_bank
"""
from tests.browser.harness import Harness, check, db, done, ex_id, reset_gym

URL = '/exercise-db'


ARROWS = "[...document.querySelectorAll('.ex-arrow')].some(b => b.offsetParent !== null)"   # any ▲▼ on screen


def order_in(p, fn_id):
    return p.evaluate("id => [...document.querySelectorAll('#' + id + ' .ex-item')].map(n => +n.dataset.id)", fn_id)


def stamp(ex, days_ago):
    c = db()
    c.execute("UPDATE gym_progression SET recorded_at = datetime('now', ?) WHERE exercise_id = ?", ('-%d days' % days_ago, ex))
    c.commit(); c.close()


def layout(h):
    print("\n[layout]")
    reset_gym()
    p = h.open(URL)
    n_groups = p.evaluate("document.querySelectorAll('.g-group').length")
    keys = p.evaluate("[...document.querySelectorAll('.g-group')].map(g => g.dataset.group)")
    check("each muscle group appears once (class is a filter, not a split)", len(keys) == len(set(keys)) and n_groups > 3, keys)
    first = p.evaluate("""() => { const g = document.querySelector('.g-group'); return {
        fns: g.querySelectorAll('.fn').length, chips: g.querySelectorAll('.fn-chip').length, mix: g.querySelectorAll('.g-mix i').length,
        counted: [...g.querySelectorAll('.fn')].every(f => +f.querySelector('[data-fn-count]').textContent === f.querySelectorAll('.ex-item').length) }; }""")
    check("a group shows its functions as chips and a proportion bar", first['fns'] > 1 and first['chips'] == first['fns'] and first['mix'] == first['fns'], first)
    check("each function band carries its own count", first['counted'], first)
    total = p.evaluate("document.querySelectorAll('.ex-item').length")
    check("the header count is every active exercise", int(p.inner_text('#active-count')) == total, (p.inner_text('#active-count'), total))
    for w in (320, 360, 390, 414):
        p.set_viewport_size({'width': w, 'height': 800}); p.wait_for_timeout(120)
        p.click('.g-group .g-head'); p.wait_for_timeout(150)
        over = p.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        check("no sideways scroll at %d px (group open)" % w, over <= 0, over)
        p.click('.g-group .g-head'); p.wait_for_timeout(100)
    p.set_viewport_size({'width': 390, 'height': 844})
    check("no console errors", not h.console_errors, h.console_errors[:3])
    p.close()


def sorting(h):
    print("\n[sorting]")
    reset_gym()
    a, b = ex_id('BB Overhead Press'), ex_id('T-Bar Row')
    h.log(a, 50, 5); h.log(b, 40, 10); h.log(b, 40, 10); h.log(b, 40, 10)
    stamp(a, 30); stamp(b, 2)
    h.new_context()
    p = h.open(URL)
    fn_of = p.evaluate("""() => Object.fromEntries([...document.querySelectorAll('.ex-item')].map(n => [n.dataset.id, n.closest('.fn').id]))""")
    manual = {f: order_in(p, f) for f in set(fn_of.values())}
    leds = p.evaluate("ids => ids.map(id => document.querySelector('.ex-item[data-id=\"' + id + '\"] [data-led]').className)", [a, b])
    check("recency LED: 30 days ago reads 'older', 2 days 'this week'", 'cold' in leds[0] and 'fresh' in leds[1], leds)
    never = p.evaluate("document.querySelectorAll('.ex-item [data-led]:not(.fresh):not(.warm):not(.cold)').length")
    check("…and never-logged rows have a hollow LED", never == len(fn_of) - 2, never)
    for s in ('name', 'recent', 'cold', 'logged', 'tier'):
        p.select_option('#db-sort', s); p.wait_for_timeout(120)
        now = p.evaluate("""() => Object.fromEntries([...document.querySelectorAll('.ex-item')].map(n => [n.dataset.id, n.closest('.fn').id]))""")
        check("sort '%s' keeps every exercise in its function" % s, now == fn_of)
        if s == 'name':
            rows = p.evaluate("""() => [...document.querySelectorAll('.fn-list')].map(l =>
                [...l.querySelectorAll('.ex-item')].map(n => [+n.dataset.enabled, n.dataset.name]))""")
            ok = all(r == sorted(r, key=lambda x: (-x[0], x[1])) for r in rows)
            check("Name A–Z sorts each function alphabetically, off rows last", ok, [r for r in rows if r != sorted(r, key=lambda x: (-x[0], x[1]))][:1])
        if s == 'recent':
            fa = fn_of[str(b)]
            check("Last done puts the 2-days-ago lift first in its function", order_in(p, fa)[0] == b, order_in(p, fa)[:3])
    p.click('.g-group .g-head'); p.wait_for_timeout(150)
    check("▲▼ are hidden outside Your order", not p.evaluate(ARROWS))
    p.reload(); p.wait_for_load_state('networkidle'); p.wait_for_timeout(200)
    check("the sort choice is remembered across a reload", p.evaluate("document.getElementById('db-sort').value") == 'tier',
          p.evaluate("document.getElementById('db-sort').value"))
    p.select_option('#db-sort', 'manual'); p.wait_for_timeout(120)
    check("Your order restores the hand order", {f: order_in(p, f) for f in manual} == manual)
    p.close()


def reorder(h):
    print("\n[reorder]")
    reset_gym(); h.new_context()
    p = h.open(URL)
    fid = p.evaluate("[...document.querySelectorAll('.fn')].find(f => f.querySelectorAll('.ex-item').length >= 2).id")
    gkey = fid.split('-')[1]
    p.click('#g-%s .g-head' % gkey); p.wait_for_timeout(200)
    before = order_in(p, fid)
    check("▲▼ show in Your order with no filter", p.is_visible('#%s .ex-arrow' % fid) and p.evaluate(ARROWS))
    p.click('#%s .ex-item:nth-child(2) .ex-arrow[aria-label="Move up"]' % fid); p.wait_for_timeout(600)
    after = order_in(p, fid)
    check("▲ swaps with the row above", after[:2] == [before[1], before[0]], (before[:2], after[:2]))
    c = db(); saved = [r['id'] for r in c.execute("SELECT id FROM gym_exercises WHERE id IN (%s) ORDER BY sort_order" % ','.join(map(str, after)))]; c.close()
    check("…and the new order is saved", saved == after, (saved, after))
    p.fill('#db-search', 'a'); p.wait_for_timeout(150)
    check("a search hides ▲▼ (you'd be swapping with a hidden row)", p.evaluate("document.querySelectorAll('.ex-item:not([hidden])').length") > 0
          and not p.evaluate(ARROWS))
    p.close()


def filters(h):
    print("\n[filters + search]")
    reset_gym(); h.new_context()
    p = h.open(URL)
    p.click('.g-group .g-head'); p.wait_for_timeout(150)
    mine = p.evaluate("[...document.querySelectorAll('.g-group.open')].map(g => g.dataset.group)")
    # an exercise from a group that is NOT open, so "opens the groups it matches" can fail
    name = p.evaluate("[...document.querySelectorAll('.g-group:not(.open) .ex-item')].pop().dataset.name")
    p.fill('#db-search', name); p.wait_for_timeout(200)
    vis = p.evaluate("[...document.querySelectorAll('.ex-item')].filter(n => !n.hidden).map(n => n.dataset.name)")
    check("search finds the exercise", name in vis, vis[:5])
    opened = p.evaluate("[...document.querySelectorAll('.g-group')].filter(g => !g.hidden).every(g => g.classList.contains('open'))")
    check("…and opens the groups it matches", opened)
    check("…and the counts follow the search", int(p.inner_text('#active-count')) == len(vis))
    p.fill('#db-search', ''); p.wait_for_timeout(200)
    check("clearing the search restores your open groups",
          p.evaluate("[...document.querySelectorAll('.g-group.open')].map(g => g.dataset.group)") == mine)
    p.click('#class-seg button[data-class="bodyweight"]'); p.wait_for_timeout(150)
    cls = p.evaluate("[...new Set([...document.querySelectorAll('.ex-item')].filter(n => !n.hidden).map(n => n.dataset.class))]")
    check("Bodyweight shows only bodyweight exercises", cls in (['bodyweight'], []), cls)
    p.click('#tier-seg button[data-tier="1"]'); p.wait_for_timeout(150)
    tiers = p.evaluate("[...new Set([...document.querySelectorAll('.ex-item')].filter(n => !n.hidden).map(n => n.dataset.tier))]")
    check("…and tier stacks with it", tiers in (['1'], []), tiers)
    p.fill('#db-search', 'zzzz-nothing'); p.wait_for_timeout(150)
    check("nothing matching shows the empty state", p.is_visible('#xb-empty'))
    p.click('#xb-empty button'); p.wait_for_timeout(150)
    check("Clear brings everything back", int(p.inner_text('#active-count')) == p.evaluate("document.querySelectorAll('.ex-item').length"))
    check("no console errors", not h.console_errors, h.console_errors[:3])
    p.close()


def main():
    with Harness() as h:
        for f in (layout, sorting, reorder, filters):
            try:
                f(h)
            except Exception as e:                       # one broken section shouldn't hide the rest
                check("%s ran to the end" % f.__name__, False, repr(e)[:300])
    done()


if __name__ == '__main__':
    main()
