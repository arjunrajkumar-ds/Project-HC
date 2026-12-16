/* name_match.js — generic fuzzy name matching, shared by the food pages and
 * the past-session composer.
 *
 * This is the scorer that was inside food_match.js, lifted out unchanged. The
 * tiering, the edit distance and the per-word claiming are domain-agnostic;
 * what differs between domains is only:
 *
 *   normalize(word)  how a word is reduced before comparison (food
 *                    singularises "berries" -> "berry"; exercises do not)
 *   splitQty(raw)    which part of the typed string is the NAME, and what
 *                    sits either side of it ("100g chicken" -> "chicken";
 *                    "BB Squat - 3x5 @ 100" -> "BB Squat")
 *   rank(a, b)       the tie-break once tiers are equal
 *
 * So `create()` takes those three and returns a matcher. FoodMatch supplies
 * the food ones and re-exports the result; ExerciseMatch (the composer) does
 * the same with its own.
 *
 * Tiers, highest first:
 *   5  exact (whole normalised string)
 *   4  the candidate starts with the query
 *   3  every query word claims a distinct candidate word (prefix or whole)
 *   2  the query appears somewhere inside the candidate
 *   1  as tier 3, but at least one word only matched through a typo
 *   0.5 as tier 1, where a typo matched a PREFIX of a candidate word
 *
 * Typo budget: query words of 4-7 letters get 1 edit, 8+ get 2, under 4 get
 * none. The first letter must match. An adjacent transposition counts as one
 * edit (optimal string alignment), so "chikcen" is one away from "chicken".
 *
 * Pure functions, no DOM. module.exports for tests, window.NameMatch for the
 * page.
 */
(function (root) {
    'use strict';

    var MIN_CHARS = 3;

    function words(s) {
        return String(s || '').toLowerCase().replace(/[^a-z0-9&'\- ]+/g, ' ')
            .split(/\s+/).filter(Boolean);
    }

    // ── Edit distance (optimal string alignment = Damerau with adjacent swaps)
    function osa(a, b) {
        var m = a.length, n = b.length, i, j;
        if (!m) return n; if (!n) return m;
        var d = [];
        for (i = 0; i <= m; i++) { d[i] = [i]; }
        for (j = 0; j <= n; j++) { d[0][j] = j; }
        for (i = 1; i <= m; i++) {
            for (j = 1; j <= n; j++) {
                var cost = a[i - 1] === b[j - 1] ? 0 : 1;
                var v = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost);
                if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
                    v = Math.min(v, d[i - 2][j - 2] + 1);
                }
                d[i][j] = v;
            }
        }
        return d[m][n];
    }

    function typoBudget(len) { return len >= 8 ? 2 : (len >= 4 ? 1 : 0); }

    // Does query word q typo-match candidate word c? `partial` = q may be an
    // unfinished prefix (last word while typing) → also compare to c's prefix.
    // Returns 2 = whole-word typo, 1 = typo against c's prefix only, 0 = no match.
    function typoMatch(q, c, partial) {
        var budget = typoBudget(q.length);
        if (!budget || !c || q[0] !== c[0]) return 0;
        if (Math.abs(q.length - c.length) <= budget && osa(q, c) <= budget) return 2;
        if (partial && c.length > q.length) {
            for (var k = q.length - budget; k <= q.length + budget; k++) {
                if (k >= 1 && k <= c.length && osa(q, c.slice(0, k)) <= budget) return 1;
            }
        }
        return 0;
    }

    function countLetters(s) { return (String(s).match(/[a-z]/gi) || []).length; }

    // HTML with <mark> around matched ranges. `esc` = HTML-escape fn.
    function highlight(name, ranges, esc) {
        var rs = (ranges || []).slice().sort(function (a, b) { return a[0] - b[0]; });
        var out = '', pos = 0;
        rs.forEach(function (r) {
            if (r[0] < pos) return;
            out += esc(name.slice(pos, r[0])) + '<mark>' + esc(name.slice(r[0], r[1])) + '</mark>';
            pos = r[1];
        });
        return out + esc(name.slice(pos));
    }

    // ── Factory ──────────────────────────────────────────────────────────────
    // opts: {normalize, splitQty, rank, minChars}
    //   normalize(word) -> comparable form           (default: identity)
    //   splitQty(raw)   -> {prefix, base, suffix}     (default: the whole string)
    //   rank(a, b)      -> sort comparator for equal tiers (default: shorter name)
    function create(opts) {
        opts = opts || {};
        var normalize = opts.normalize || function (w) { return w; };
        var splitQty = opts.splitQty || function (raw) {
            return { prefix: '', base: String(raw || ''), suffix: '' };
        };
        var rank = opts.rank || function (a, b) { return a.item.name.length - b.item.name.length; };
        var minCharsDefault = opts.minChars != null ? opts.minChars : MIN_CHARS;

        // All-words normalised key (matching only).
        function fullKey(s) { return words(s).map(normalize).join(' '); }

        // items: [{name, ...}] — anything else on the item is passed through.
        function buildIndex(items) {
            return (items || []).map(function (it) {
                var raw = String(it.name || '');
                var spans = [], re = /\S+/g, m;
                while ((m = re.exec(raw))) spans.push({ start: m.index, text: m[0] });
                var ws = spans.map(function (sp) {
                    var low = sp.text.toLowerCase().replace(/[^a-z0-9&'\-]+/g, '');
                    return { raw: low, sing: normalize(low), start: sp.start, len: sp.text.length };
                }).filter(function (w) { return w.raw; });
                var e = {
                    item: it, lower: raw.toLowerCase(), key: fullKey(raw), words: ws
                };
                if (opts.decorate) opts.decorate(e, it);
                return e;
            });
        }

        // Score one entry. Returns null or { tier, exact, ranges }.
        function scoreEntry(e, qBase, qWords) {
            var qLower = qBase.toLowerCase();
            var qKey = qWords.map(normalize).join(' ');
            if (e.key === qKey || e.lower === qLower) return { tier: 5, exact: true, ranges: [[0, e.item.name.length]] };
            if (e.lower.indexOf(qLower) === 0 || e.key.indexOf(qKey) === 0) {
                return { tier: 4, ranges: [[0, Math.min(qLower.length, e.item.name.length)]] };
            }
            // Per-word: every query word must claim a distinct candidate word.
            var used = {}, ranges = [], anyTypo = false, weakTypo = false;
            for (var i = 0; i < qWords.length; i++) {
                var q = qWords[i], qs = normalize(q), last = (i === qWords.length - 1), hit = -1, typo = false, j;
                for (j = 0; j < e.words.length && hit < 0; j++) {
                    if (used[j]) continue;
                    var w = e.words[j];
                    if (w.raw === q || w.sing === qs || w.raw.indexOf(q) === 0 || w.sing.indexOf(qs) === 0) hit = j;
                }
                var bestQ = 0;
                if (hit < 0) {
                    for (j = 0; j < e.words.length; j++) {
                        if (used[j]) continue;
                        var tq = Math.max(typoMatch(qs, e.words[j].sing, last), typoMatch(q, e.words[j].raw, last));
                        if (tq > bestQ) { bestQ = tq; hit = j; typo = true; if (tq === 2) break; }
                    }
                }
                if (hit < 0) { ranges = null; break; }
                used[hit] = 1; anyTypo = anyTypo || typo; weakTypo = weakTypo || (typo && bestQ === 1);
                var hw = e.words[hit];
                ranges.push([hw.start, hw.start + (typo ? hw.len : Math.min(q.length, hw.len))]);
            }
            if (ranges) return { tier: anyTypo ? (weakTypo ? 0.5 : 1) : 3, ranges: ranges };
            var at = e.lower.indexOf(qLower);
            if (at > 0) return { tier: 2, ranges: [[at, at + qLower.length]] };
            return null;
        }

        // search(index, rawInput, {limit, minChars}) → [{item, tier, exact, ranges, ...}]
        function search(index, raw, o) {
            o = o || {};
            var limit = o.limit || 6, minChars = o.minChars != null ? o.minChars : minCharsDefault;
            var base = splitQty(raw).base.trim();
            if (countLetters(base) < minChars) return [];
            var qWords = words(base);
            if (!qWords.length) return [];
            var out = [];
            for (var i = 0; i < index.length; i++) {
                var s = scoreEntry(index[i], base, qWords);
                if (s) {
                    var hit = { item: index[i].item, tier: s.tier, exact: !!s.exact, ranges: s.ranges };
                    if (opts.annotate) opts.annotate(hit, index[i]);
                    out.push(hit);
                }
            }
            out.sort(function (a, b) { return (b.tier - a.tier) || rank(a, b); });
            return out.slice(0, limit);
        }

        // Exact (normalised, all words) match for the typed base, or null.
        function findExact(index, raw) {
            var k = fullKey(splitQty(raw).base);
            if (!k) return null;
            for (var i = 0; i < index.length; i++) if (index[i].key === k) return index[i].item;
            return null;
        }

        // Closest non-exact match for "did you mean?", or null.
        function closest(index, raw) {
            if (findExact(index, raw)) return null;
            var r = search(index, raw, { limit: 1 });
            return r.length ? r[0].item : null;
        }

        // Replace the name part of `raw` with `name`, keeping what was typed around it.
        function withName(raw, name) {
            var p = splitQty(raw);
            return p.prefix + name + p.suffix;
        }

        return {
            MIN_CHARS: minCharsDefault, fullKey: fullKey, splitQty: splitQty,
            buildIndex: buildIndex, search: search, findExact: findExact,
            closest: closest, withName: withName, scoreEntry: scoreEntry
        };
    }

    var api = { create: create, words: words, osa: osa, typoMatch: typoMatch,
                typoBudget: typoBudget, highlight: highlight, countLetters: countLetters,
                MIN_CHARS: MIN_CHARS };
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
    root.NameMatch = api;
})(typeof window !== 'undefined' ? window : this);
