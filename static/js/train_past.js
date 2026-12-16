/* train_past.js — the past-session composer (D57).
 *
 * Spec: docs/PLAN-past-session-composer.md, logic/DECISIONS.md D56-D58.
 *
 * THE TEXT IS THE DOCUMENT. The receipt on the right is a pure render of the
 * textarea on the left, and the tap spine appends a formatted line to that
 * same textarea. One buffer, one parse, one render — so there is never a
 * question of which editor wins when you tap after typing.
 *
 * The client parses, and the client posts STRUCTURED LINES. A server-side
 * re-parse would be a second grammar that could drift from this preview, and
 * the whole point of showing a live receipt is that it tells the truth about
 * what will be saved. /api/import-history keeps its own parser for the bulk
 * path; this never sends prose.
 *
 * Grammar:
 *     BB Squat - 3x5 @ 100          3 sets x 5 reps @ 100 kg
 *     BB Squat - 3 x 5 @ 100kg      spaces, 'x' or '×', a kg suffix
 *     Pull Up - 3x8                 bodyweight (weight 0)
 *     Plank - 3x45s                 3 sets x 45 s, for timed exercises
 *     1 2 3 - 3x5:00                timed work in minutes: 3 rounds x 5:00 (also 3x5min)
 *     Treadmill - 30min @ Incline 5 cardio: a duration (mm:ss or Nmin), then an optional
 *     Rowing - 2x2:00 500m @ 1:50     distance (m / km) and an optional setting after @.
 *                                     A leading Nx means N separate sets of that.
 *     # anything                    a comment, ignored
 */
(function () {
'use strict';

const E = s => String(s == null ? '' : s).replace(/[&<>"']/g, c =>
    ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

// ── Exercise matching ──────────────────────────────────────────────────────
// The scorer is name_match.js, shared with the food pages. What differs is the
// grammar either side of the name: there, quantities ("100g chicken"); here,
// the "- 3x5 @ 100" tail. Exercise names are not pluralised, so `normalize` is
// identity — "DB Rows" must not quietly become "DB Row".
const TAIL_RE = /\s*[-–—]\s*((?:\d+\s*[x×]\s*)?\d.*)$/i;

const EXM = window.NameMatch.create({
    splitQty(raw) {
        const s = String(raw || '').replace(/^\s+/, '');
        const m = TAIL_RE.exec(s);
        return m ? {prefix: '', base: s.slice(0, m.index), suffix: s.slice(m.index)}
                 : {prefix: '', base: s, suffix: ''};
    },
    minChars: 2,
    decorate(e, it) { e.tier = it.tier; },
    // Ties: the lower tier first (a T1 is the likelier thing to have been
    // doing), then the shorter name.
    rank(a, b) { return (a.item.tier - b.item.tier) || (a.item.name.length - b.item.name.length); }
});
const INDEX = EXM.buildIndex(EXERCISES);
const BY_ID = {};
EXERCISES.forEach(e => { BY_ID[e.id] = e; });

// ── Line grammar ───────────────────────────────────────────────────────────
// name - SETS x REPS [@ WEIGHT] | name - SETS x SECONDSs
const LINE_RE = /^(.+?)\s*[-–—]\s*(\d+)\s*[x×]\s*(\d+)\s*(s|sec|secs)?\s*(?:@\s*([\d.]+)\s*(?:kg)?)?\s*$/i;

// name - [SETSx]DURATION [DISTANCE m|km] [@ SETTING]   (cardio, and minute-timed work)
// DURATION is mm:ss, h:mm:ss or "20min". "20m" is NOT minutes — it reads as metres.
const DUR_RE = /^(.+?)\s*[-–—]\s*(?:(\d+)\s*[x×]\s*)?(\d+:\d{1,2}(?::\d{1,2})?|\d+(?:\.\d+)?\s*min(?:s|utes?)?)(?:\s+(\d+(?:\.\d+)?)\s*(km|m)\b)?\s*(?:@\s*(.+?))?\s*$/i;

function durSecs(tok) {
    const t = String(tok).trim().toLowerCase();
    if (t.indexOf(':') >= 0) {
        const p = t.split(':').map(Number);
        return p.length === 2 ? p[0] * 60 + p[1] : p[0] * 3600 + p[1] * 60 + p[2];
    }
    return Math.round(parseFloat(t) * 60);
}
function fmtClock(sec) {
    sec = Math.round(sec || 0);
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), x = String(sec % 60).padStart(2, '0');
    return h ? h + ':' + String(m).padStart(2, '0') + ':' + x : m + ':' + x;
}
function findEx(typedName) {
    return EXM.findExact(INDEX, typedName) || (EXM.search(INDEX, typedName, {limit: 1})[0] || {}).item;
}
const isTimed = tt => tt === 'time' || tt === 'weight_time';

function parseDurLine(t, lineNo) {
    const d = DUR_RE.exec(t);
    if (!d) return null;
    const typedName = d[1].trim(), hit = findEx(typedName);
    if (!hit) return null;
    const tt = hit.tracking_type;
    const hasExtras = d[4] != null || d[6] != null;
    if (tt !== 'cardio' && !(isTimed(tt) && !hasExtras)) return null;   // not ours: try the lift grammar
    const sets = d[2] != null ? parseInt(d[2], 10) : 1;
    const out = {lineNo, text: t, exercise_id: hit.id, name: hit.name, tier: hit.tier,
                 group: hit.group, tracking_type: tt, sets, duration_s: durSecs(d[3]),
                 fuzzy: hit.name.toLowerCase() !== typedName.toLowerCase()};
    if (tt === 'cardio') {
        if (d[4] != null) out.distance_m = Math.round(parseFloat(d[4]) * (d[5].toLowerCase() === 'km' ? 1000 : 1));
        if (d[6] != null) out.setting = d[6].trim().slice(0, 60);
    } else if (tt === 'weight_time') out.weight_kg = 0;
    if (!(sets > 0 && sets <= 20)) out.error = 'sets must be 1–20';
    else if (!(out.duration_s > 0)) out.error = 'duration must be above zero';
    else if (out.duration_s > 86400) out.error = 'that duration looks wrong';
    else if (out.distance_m != null && !(out.distance_m > 0 && out.distance_m <= 1e6)) out.error = 'distance out of range';
    return out;
}

function parseLine(raw, lineNo) {
    const text = String(raw);
    const t = text.trim();
    if (!t || t.startsWith('#')) return null;                 // blank / comment
    const dl = parseDurLine(t, lineNo);
    if (dl) return dl;
    const m = LINE_RE.exec(t);
    if (!m) {
        // Name a cardio exercise in the error when that is what was typed at.
        const nm = (/^(.+?)\s*[-–—]/.exec(t) || [])[1];
        const h = nm && findEx(nm.trim());
        if (h && h.tracking_type === 'cardio')
            return {lineNo, text: t, error: h.name + ' takes a duration, e.g. ' + h.name + ' - 20:00'
                                            + (h.distance ? ' 4000m' : '') + (h.setting ? ' @ level 8' : '')};
        return {lineNo, text: t, error: "can't read this line"};
    }

    const typedName = m[1].trim();
    const sets = parseInt(m[2], 10);
    const second = parseInt(m[3], 10);
    const timedSuffix = !!m[4];
    const weight = m[5] != null ? parseFloat(m[5]) : null;

    const hit = findEx(typedName);
    if (!hit) return {lineNo, text: t, typedName, error: 'no exercise called "' + typedName + '"'};

    const tt = hit.tracking_type;
    if (tt === 'cardio') {
        // "Rowing - 2x120s" is a fair way to say two 2:00 pieces.
        if (!timedSuffix) return {lineNo, text: t, error: hit.name + ' takes a duration, e.g. ' + hit.name + ' - 20:00'};
        return parseDurLine(hit.name + ' - ' + sets + 'x' + fmtClock(second), lineNo)
            || {lineNo, text: t, error: "can't read this line"};
    }
    const timed = isTimed(tt);
    const out = {lineNo, text: t, exercise_id: hit.id, name: hit.name, tier: hit.tier,
                 group: hit.group, tracking_type: tt, sets,
                 fuzzy: hit.name.toLowerCase() !== typedName.toLowerCase()};

    if (timed) {
        out.duration_s = second;
        if (tt === 'weight_time') out.weight_kg = weight || 0;
    } else {
        if (timedSuffix) return Object.assign(out, {error: hit.name + ' is logged in reps, not seconds'});
        out.reps = second;
        out.weight_kg = weight || 0;
    }
    if (!(sets > 0 && sets <= 20)) out.error = 'sets must be 1–20';
    else if (!(second > 0)) out.error = timed ? 'duration must be above zero' : 'reps must be above zero';
    else if (out.weight_kg != null && (out.weight_kg < 0 || out.weight_kg > 1000)) out.error = 'weight out of range';
    return out;
}

function parseAll(text) {
    return String(text || '').split('\n')
        .map((l, i) => parseLine(l, i + 1))
        .filter(Boolean);
}

// ── State ──────────────────────────────────────────────────────────────────
// `replace` is deliberately NOT inferred from the day already having sets.
// Inferring it meant that typing a line onto a day you had already trained
// would WIPE that session on save — the button said "Replace", but you had
// never been shown what you were replacing. Replacing is now something you
// ask for, by loading the day for editing first.
const S = {day: null, existing: null, replace: false, saving: false, dirty: false};
const $ = id => document.getElementById(id);
const ta = () => $('pc-text');

function dayShift(iso, d) {
    const [y, m, dd] = iso.split('-').map(Number);
    const dt = new Date(Date.UTC(y, m - 1, dd));
    dt.setUTCDate(dt.getUTCDate() + d);
    return dt.toISOString().slice(0, 10);
}
function dayLabel(iso) {
    const [y, m, d] = iso.split('-').map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d));
    const dow = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'][dt.getUTCDay()];
    const mon = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][m - 1];
    const ago = Math.round((Date.parse(ACTUAL_TODAY) - Date.parse(iso)) / 86400000);
    return dow + ' ' + d + ' ' + mon + (ago === 1 ? ' · yesterday' : ' · ' + ago + ' days ago');
}

function toast(msg, bad) {
    const t = $('pc-toast');
    t.textContent = msg;
    t.className = 'pc-toast on' + (bad ? ' bad' : '');
    clearTimeout(t._h); t._h = setTimeout(() => { t.className = 'pc-toast'; }, 3200);
}

// ── Date spine ─────────────────────────────────────────────────────────────
async function setDay(iso) {
    // Never today or later: today is the live path, and letting the composer
    // rewrite it would mean a `replace` that wipes a session in progress.
    const yday = dayShift(ACTUAL_TODAY, -1);
    if (iso >= ACTUAL_TODAY) iso = yday;
    S.day = iso;
    $('pc-day').textContent = dayLabel(iso);
    $('pc-next').disabled = (iso >= yday);
    await loadExisting();
    render();
}

async function loadExisting() {
    S.existing = null;
    S.replace = false;
    $('pc-existing').className = 'pc-existing hidden';
    try {
        const r = await fetch('/api/gym/session/backfill?date=' + encodeURIComponent(S.day));
        const d = await r.json();
        if (d.ok && d.lines && d.lines.length) {
            S.existing = d;
            const n = d.lines.reduce((a, l) => a + l.sets, 0);
            $('pc-existing').className = 'pc-existing';
            $('pc-existing').innerHTML =
                '<span>This day already has <b>' + n + ' set' + (n === 1 ? '' : 's') + '</b>. '
              + 'Saving adds to it.</span>'
              + '<button type="button" class="pc-mini" onclick="pcLoadExisting()">Load &amp; replace instead</button>';
        }
    } catch (e) { /* offline: treat as empty, the save will say so */ }
}

window.pcLoadExisting = function () {
    if (!S.existing) return;
    ta().value = S.existing.lines.map(l => {
        if (l.tracking_type === 'cardio')
            return l.name + ' - ' + (l.sets > 1 ? l.sets + 'x' : '') + fmtClock(l.duration_s)
                 + (l.distance_m ? ' ' + l.distance_m + 'm' : '') + (l.setting ? ' @ ' + l.setting : '');
        const timed = isTimed(l.tracking_type), ex = BY_ID[l.exercise_id];
        // Rounds (timed cardio work) read back in minutes, the way they're entered.
        const n = timed ? (ex && ex.group === 'cardio' ? fmtClock(l.duration_s) : l.duration_s + 's') : l.reps;
        const w = (l.weight_kg || 0) > 0 ? ' @ ' + (l.weight_kg % 1 ? l.weight_kg : l.weight_kg | 0) : '';
        return l.name + ' - ' + l.sets + 'x' + n + w;
    }).join('\n') + '\n';
    S.dirty = true;
    S.replace = true;      // only now: you can see what you are replacing
    render();
    toast('Loaded. Saving now REPLACES that day.');
};

// ── Render ─────────────────────────────────────────────────────────────────
function render() {
    const lines = parseAll(ta().value);
    const good = lines.filter(l => !l.error);
    const bad = lines.filter(l => l.error);
    const totalSets = good.reduce((a, l) => a + l.sets, 0);

    $('pc-receipt').innerHTML = lines.length ? lines.map(renderLine).join('') :
        '<div class="pc-empty">Type a line, or tap <b>+ Add exercise</b>.'
      + '<div class="pc-eg"><code>BB Squat - 3x5 @ 100</code><code>Plank - 3x45s</code>'
      + '<code>Treadmill - 30min @ incline 5</code><code>1 2 3 - 3x5:00</code></div></div>';

    const groups = [...new Set(good.map(l => l.group))];
    $('pc-tally').textContent = lines.length
        ? totalSets + ' set' + (totalSets === 1 ? '' : 's') + ' · ' + good.length + ' line'
          + (good.length === 1 ? '' : 's') + (groups.length ? ' · ' + groups.join(' · ') : '')
        : '';

    const btn = $('pc-save');
    btn.disabled = S.saving || !good.length || !!bad.length;
    btn.textContent = S.saving ? 'Saving…'
        : bad.length ? (bad.length + ' line' + (bad.length === 1 ? '' : 's') + ' to fix')
        : S.replace ? ('Replace day · ' + totalSets + ' set' + (totalSets === 1 ? '' : 's'))
        : (S.existing ? 'Add ' : 'Save ') + totalSets + ' set' + (totalSets === 1 ? '' : 's');
    btn.classList.toggle('danger', S.replace);
}

function renderLine(l) {
    if (l.error) {
        return '<div class="pc-line bad"><div class="pc-ln">' + l.lineNo + '</div>'
             + '<div class="pc-body"><div class="pc-nm">' + E(l.text) + '</div>'
             + '<div class="pc-sub">⚠ ' + E(l.error) + '</div></div></div>';
    }
    const timed = isTimed(l.tracking_type);
    const w = (l.weight_kg || 0) > 0 ? ' @ ' + (l.weight_kg % 1 ? l.weight_kg : l.weight_kg | 0) + 'kg' : '';
    const clock = l.duration_s >= 60;
    let detail = l.sets + ' × ' + (timed ? (clock ? fmtClock(l.duration_s) : l.duration_s + 's') : l.reps) + w;
    if (l.tracking_type === 'cardio') {
        detail = (l.sets > 1 ? l.sets + ' × ' : '') + fmtClock(l.duration_s)
               + (l.distance_m ? ' · ' + l.distance_m + ' m' : '') + (l.setting ? ' · ' + l.setting : '');
    }
    return '<div class="pc-line" data-g="' + E(l.group) + '">'
         + '<div class="pc-ln">' + l.lineNo + '</div>'
         + '<div class="pc-body"><div class="pc-nm">' + E(l.name)
         + (l.fuzzy ? '<span class="pc-fz">matched</span>' : '') + '</div>'
         + '<div class="pc-sub">' + E(detail) + '</div></div>'
         + '<div class="pc-tier">' + (l.group === 'cardio' ? '' : 'T' + l.tier) + '</div></div>';
}

// ── Tap spine: ① group → ② exercise → ③ numbers ────────────────────────────
// A SINGLE spine, not /train's twin T1 spine. The twin spine encodes "this
// session has two T1 slots", which is a planning constraint for a session you
// are about to do. This one already happened, and classify() derives the slots
// from the logged order anyway.
//
// Cardio mirrors /train: the machines are listed, and the Muay Thai functions
// sit behind one Muay Thai button (SP.mt) rather than mixed into the list.
const SP = {step: 0, group: null, ex: null, mt: false};
const isMtFn = k => k === 'muay_thai' || k === 'muay_thai_bag';

window.pcOpenSpine = function () { SP.step = 0; SP.group = null; SP.ex = null; SP.mt = false; spineRender(); $('pc-sheet').className = 'pc-sheet on'; };
window.pcCloseSpine = function () { $('pc-sheet').className = 'pc-sheet'; };
window.pcPickGroup = function (k) { SP.group = k; SP.step = 1; SP.mt = false; spineRender(); };
window.pcOpenMt = function () { SP.mt = true; spineRender(); };
window.pcPickEx = function (id) { SP.ex = BY_ID[id]; SP.step = 2; spineRender(); };
window.pcSpineBack = function () {
    if (SP.step === 1 && SP.mt) SP.mt = false;          // Muay Thai list -> Cardio list
    else SP.step = Math.max(0, SP.step - 1);
    spineRender();
};
const exRow = e => '<button type="button" class="pc-row" onclick="pcPickEx(' + e.id + ')">'
    + '<span class="pc-rn">' + E(e.name) + '</span><span class="pc-rt">'
    + (e.group === 'cardio' ? '' : 'T' + e.tier) + '</span></button>';
// A spine step-③ field set: what the numbers mean depends on the exercise.
//   lifts     sets · reps · kg          plank-style timed   sets · seconds
//   cardio    sets · minutes · [m] · [setting]
//   Muay Thai timed work (rounds)       rounds · minutes per round
function spineKind(e) {
    if (e.tracking_type === 'cardio') return 'cardio';
    if (isTimed(e.tracking_type)) return e.group === 'cardio' ? 'rounds' : 'secs';
    return 'reps';
}

function spineRender() {
    const dots = [0, 1, 2].map(i =>
        '<span class="pc-dot' + (i === SP.step ? ' on' : i < SP.step ? ' done' : '') + '">'
        + '①②③'[i] + '</span>').join('');
    let body, title;
    if (SP.step === 0) {
        title = 'Muscle group';
        body = '<div class="pc-grid">' + GROUPS.map(g =>
            '<button type="button" class="pc-gbtn" data-g="' + E(g.key) + '" onclick="pcPickGroup(\'' + E(g.key) + '\')">'
            + '<b>' + E(g.label) + '</b><small>' + g.exercises.length + ' exercises</small></button>').join('') + '</div>';
    } else if (SP.step === 1) {
        const g = GROUPS.find(x => x.key === SP.group);
        const mtEx = g.key === 'cardio' ? g.exercises.filter(e => isMtFn(e.function)) : [];
        if (SP.mt) {
            title = 'Muay Thai';
            const fns = [];
            mtEx.forEach(e => { if (fns.indexOf(e.function_label) < 0) fns.push(e.function_label); });
            body = '<div class="pc-list">' + fns.map(fl =>
                '<div class="pc-fh">' + E(fl) + '</div>'
                + mtEx.filter(e => e.function_label === fl).map(exRow).join('')).join('') + '</div>';
        } else {
            title = g.label;
            const rest = g.exercises.filter(e => mtEx.indexOf(e) < 0);
            body = (mtEx.length
                    ? '<button type="button" class="pc-mt" onclick="pcOpenMt()"><b>Muay Thai</b>'
                      + '<small>Conditioning · Bagwork · ' + mtEx.length + ' exercises</small><span>&rsaquo;</span></button>'
                    : '')
                + '<div class="pc-list">' + rest.map(exRow).join('') + '</div>';
        }
    } else {
        const e = SP.ex, kind = spineKind(e);
        const weighted = (e.tracking_type === 'weight_reps' || e.tracking_type === 'weight_time');
        title = e.name;
        let fields;
        if (kind === 'cardio') {
            fields = numField('sets', 'Sets', 1, 1) + numField('n', 'Minutes', 20, 1)
                   + (e.distance ? numField('dist', 'Distance (m)', '', 100) : '')
                   + (e.setting ? '<label class="pc-nf"><span>Setting</span><span class="pc-step">'
                                + '<input type="text" id="pc-setting" class="pc-txt" placeholder="level / incline" maxlength="60"></span></label>' : '');
        } else if (kind === 'rounds') {
            fields = numField('sets', 'Rounds', 3, 1)
                   + numField('n', 'Minutes per round', e.target_s ? e.target_s / 60 : 5, 0.5);
        } else {
            fields = numField('sets', 'Sets', 3, 1)
                   + numField('n', kind === 'secs' ? 'Seconds' : 'Reps', kind === 'secs' ? 45 : 5, kind === 'secs' ? 5 : 1)
                   + (weighted ? numField('w', 'Weight (kg)', '', 2.5) : '');
        }
        body = '<div class="pc-nums">' + fields
          + '</div><button type="button" class="pc-add" onclick="pcAddLine()">Add to receipt</button>';
    }
    $('pc-sheet-body').innerHTML =
        '<div class="pc-sh"><div class="pc-steps">' + dots + '</div>'
      + '<b>' + E(title) + '</b>'
      + (SP.step ? '<button type="button" class="pc-mini" onclick="pcSpineBack()">Back</button>' : '')
      + '<button type="button" class="pc-x" onclick="pcCloseSpine()" aria-label="Close">✕</button></div>' + body;
}

function numField(id, label, val, step) {
    return '<label class="pc-nf"><span>' + E(label) + '</span><span class="pc-step">'
      + '<button type="button" onclick="pcBump(\'' + id + '\',-' + step + ')">−</button>'
      + '<input type="number" inputmode="decimal" id="pc-' + id + '" value="' + val + '" step="' + step + '">'
      + '<button type="button" onclick="pcBump(\'' + id + '\',' + step + ')">+</button></span></label>';
}
window.pcBump = function (id, d) {
    const el = $('pc-' + id); if (!el) return;
    let v = (parseFloat(el.value) || 0) + d;
    v = Math.max(0, Math.round(v * 100) / 100);
    el.value = (id === 'w' || String(d).indexOf('.') >= 0 || v % 1) ? v : Math.round(v);
};

window.pcAddLine = function () {
    const e = SP.ex, kind = spineKind(e), timed = isTimed(e.tracking_type);
    const sets = parseInt(($('pc-sets') || {}).value, 10) || 0;
    const nRaw = parseFloat(($('pc-n') || {}).value) || 0;
    const n = (kind === 'cardio' || kind === 'rounds') ? nRaw : Math.round(nRaw);
    const w = parseFloat((($('pc-w') || {}).value) || '') || 0;
    const unit = kind === 'cardio' ? 'minutes' : kind === 'rounds' ? 'minutes per round' : timed ? 'seconds' : 'reps';
    if (sets <= 0 || n <= 0) { toast((kind === 'rounds' ? 'Rounds' : 'Sets') + ' and ' + unit + ' are needed', true); return; }
    let line;
    if (kind === 'cardio' || kind === 'rounds') {
        const dist = parseInt((($('pc-dist') || {}).value) || '', 10) || 0;
        const setting = ((($('pc-setting') || {}).value) || '').trim();
        line = e.name + ' - ' + (sets > 1 || kind === 'rounds' ? sets + 'x' : '') + fmtClock(n * 60)
             + (dist > 0 ? ' ' + dist + 'm' : '') + (setting ? ' @ ' + setting : '');
    } else {
        line = e.name + ' - ' + sets + 'x' + n + (timed ? 's' : '') + (w > 0 ? ' @ ' + w : '');
    }
    const box = ta();
    const cur = box.value.replace(/\s*$/, '');
    box.value = (cur ? cur + '\n' : '') + line + '\n';
    S.dirty = true;
    pcCloseSpine();
    render();
    box.scrollTop = box.scrollHeight;
};

// ── Save ───────────────────────────────────────────────────────────────────
window.pcSave = async function () {
    if (S.saving) return;
    const lines = parseAll(ta().value);
    const bad = lines.filter(l => l.error);
    if (bad.length) { toast('Line ' + bad[0].lineNo + ': ' + bad[0].error, true); return; }
    const good = lines.filter(l => !l.error);
    if (!good.length) { toast('Nothing to save', true); return; }

    S.saving = true; render();
    try {
        const res = await fetch('/api/gym/session/backfill', {
            method: 'POST',
            headers: {'Content-Type': 'application/json', 'X-CSRF-Token': window._csrf || ''},
            body: JSON.stringify({
                date: S.day,
                replace: !!S.replace,
                lines: good.map(l => ({exercise_id: l.exercise_id, sets: l.sets,
                                       reps: l.reps, weight_kg: l.weight_kg,
                                       duration_s: l.duration_s,
                                       distance_m: l.distance_m, setting: l.setting}))
            })
        });
        const d = await res.json().catch(() => ({}));
        if (!res.ok || !d.ok) { toast(d.error || 'Save failed', true); return; }
        S.dirty = false;
        toast(d.sets_written + ' set' + (d.sets_written === 1 ? '' : 's')
              + (S.replace ? ' replaced ' : ' saved to ') + dayLabel(S.day).split(' · ')[0]);
        ta().value = '';
        await loadExisting();
        render();
    } catch (e) {
        toast('No connection — nothing was saved', true);
    } finally {
        S.saving = false; render();
    }
};

// ── Init ───────────────────────────────────────────────────────────────────
window.pcStep = d => setDay(dayShift(S.day, d));
ta().addEventListener('input', () => { S.dirty = true; render(); });
window.addEventListener('beforeunload', e => {
    if (S.dirty && ta().value.trim()) { e.preventDefault(); e.returnValue = ''; }
});
setDay(dayShift(ACTUAL_TODAY, -1));
})();
