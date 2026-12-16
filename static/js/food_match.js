/* food_match.js — food-name autofill + fuzzy matching.
 *
 * Used by the TODAY page meal columns (home.html) and the /food page (food.html).
 * Pure functions, no DOM. Exposed as window.FoodMatch (and module.exports for
 * tests; behaviour is checked by tests/test_food_autofill.py).
 *
 * The SCORER lives in name_match.js and is shared with the past-session
 * composer — the tiering, the edit distance and the per-word claiming are not
 * food-specific. What stays here is what is: plural rules, the quantity
 * grammar ("100g", "2x", "1/2 cup of"), and the ranking that prefers defined
 * foods you use often. The public API is unchanged.
 *
 * Matching rules:
 *   - Quantity prefixes/suffixes ("78g", "2x", "x2", "1/2 cup", "2 slices of")
 *     are split off and never matched; only the food-name part is.
 *   - Suggestions start at MIN_CHARS letters of the food name.
 *   - Every word is singularised (same rules as gymtracker/database.py
 *     _singularize) so egg/eggs, berry/berries collide.
 *   - Tiers: exact > name prefix > word prefix > substring > strict typo.
 *   - Strict typos: query words >= 4 letters only; 1 edit for 4-7, 2 for 8+;
 *     adjacent transposition counts as one edit; first letter must match.
 *   - Ties: defined foods first, then uses, then most recent, then shorter name.
 */
(function (root) {
    'use strict';

    var MIN_CHARS = 3;

    // ── Plurals — KEEP IN SYNC with database.py _PLURAL_OVERRIDES / _NO_SINGULAR
    // (tests/test_food_autofill.py checks parity).
    var PLURAL_OVERRIDES = {
        'leaves': 'leaf', 'loaves': 'loaf', 'halves': 'half', 'calves': 'calf',
        'potatoes': 'potato', 'tomatoes': 'tomato', 'mangoes': 'mango', 'mangos': 'mango',
        'avocados': 'avocado', 'burritos': 'burrito', 'tacos': 'taco',
        'chillies': 'chilli', 'chilies': 'chili', 'berries': 'berry',
        'wraps': 'wrap', 'oats': 'oats'
    };
    var NO_SINGULAR = {
        'oats': 1, 'hummus': 1, 'asparagus': 1, 'couscous': 1, 'molasses': 1, 'watercress': 1,
        'swiss': 1, 'bass': 1, 'gas': 1, 'lentils': 1
    };

    function singularize(token) {
        var low = String(token || '').toLowerCase();
        if (Object.prototype.hasOwnProperty.call(PLURAL_OVERRIDES, low)) return PLURAL_OVERRIDES[low];
        if (NO_SINGULAR[low] || low.length <= 3) return low;
        if (/(ss|us|is)$/.test(low)) return low;
        if (/ies$/.test(low)) return low.slice(0, -3) + 'y';
        if (/(ches|shes|xes|zes|ses)$/.test(low)) return low.slice(0, -2);
        if (/s$/.test(low)) return low.slice(0, -1);
        return low;
    }

    function words(s) {
        return String(s || '').toLowerCase().replace(/[^a-z0-9&'\- ]+/g, ' ')
            .split(/\s+/).filter(Boolean);
    }

    // All-words singular key (matching only).
    function fullKey(s) { return words(s).map(singularize).join(' '); }

    // ── Quantity split ───────────────────────────────────────────────────────
    var NUM      = '(?:\\d+\\s*\\/\\s*\\d+|\\d*\\.?\\d+)';
    var UNIT     = '(?:g|gm|gms|gram|grams|ml|kg|l|oz|lb|lbs|x)';
    var SIZE     = '(?:small|medium|large|big|mini|regular)';
    var MEASURE  = '(?:cups?|spoons?|tbsps?|tsps?|tablespoons?|teaspoons?|bowls?|slices?|pieces?|scoops?|handfuls?|glass(?:es)?|serves?|servings?)';
    var PREFIX_RE = new RegExp('^(' + NUM + '\\s*' + UNIT + '?\\s+(?:' + SIZE + '\\s+)?(?:' + MEASURE + '\\s+(?:of\\s+)?)?)(.*)$', 'i');
    var SUFFIX_RE = new RegExp('^(.*?)(\\s+x\\s*' + NUM + '|\\s+' + NUM + '\\s*' + UNIT + ')\\s*$', 'i');

    // Returns { prefix, base, suffix } where prefix+base+suffix === raw (trimmed left).
    function splitQty(raw) {
        var s = String(raw || '').replace(/^\s+/, '');
        var prefix = '', suffix = '', m;
        if ((m = PREFIX_RE.exec(s))) { prefix = m[1]; s = m[2]; }
        if ((m = SUFFIX_RE.exec(s)) && m[1].trim()) { suffix = m[2]; s = m[1]; }
        return { prefix: prefix, base: s, suffix: suffix };
    }

    // ── The matcher ──────────────────────────────────────────────────────────
    var NM = (typeof require !== 'undefined' && typeof module !== 'undefined')
        ? require('./name_match.js') : root.NameMatch;

    var M = NM.create({
        normalize: singularize,
        splitQty: splitQty,
        minChars: MIN_CHARS,
        // `defined` is a food notion (does it have calories on it?), so the
        // index entry carries it and the ranking reads it.
        decorate: function (e, it) {
            e.defined = it.defined != null ? !!it.defined : (it.kcal || 0) > 0;
        },
        annotate: function (hit, e) { hit.defined = e.defined; },
        // Ties: defined foods first, then uses, then most recent, then shorter.
        rank: function (a, b) {
            return ((b.defined ? 1 : 0) - (a.defined ? 1 : 0))
                || ((b.item.uses || 0) - (a.item.uses || 0))
                || String(b.item.last || '').localeCompare(String(a.item.last || ''))
                || (a.item.name.length - b.item.name.length);
        }
    });

    var api = {
        MIN_CHARS: MIN_CHARS, singularize: singularize, fullKey: M.fullKey, splitQty: splitQty,
        osa: NM.osa, typoMatch: NM.typoMatch, buildIndex: M.buildIndex, search: M.search,
        findExact: M.findExact, closest: M.closest, withName: M.withName,
        highlight: NM.highlight,
        PLURAL_OVERRIDES: PLURAL_OVERRIDES, NO_SINGULAR: NO_SINGULAR
    };
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
    root.FoodMatch = api;
})(typeof window !== 'undefined' ? window : this);
