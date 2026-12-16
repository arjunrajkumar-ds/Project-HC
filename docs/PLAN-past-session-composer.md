# Plan — Past-session composer, 48 h cycle, 2 PM back-dating

**Status:** ✅ implemented 7 Nov 2026 · **Date:** 7 Nov 2026

> Built. `CYCLE_HOURS = 48` and the program renamed to `cycle` (D55,
> `migrations/migrate_cycle_48h.py`); back-dated sets at `14:00:00 + n s` (D56,
> `migrations/migrate_backdate_2pm.py`); `/train/past` with the two-pane composer (D57,
> `templates/train_past.html`, `static/js/train_past.js`); `POST|GET /api/gym/session/backfill`
> and `programs.restamp_from()` (D58). The scorer moved to `static/js/name_match.js`, shared with
> the food pages. Tests: `tests/test_backfill_composer.py` (new), plus threshold and stamp checks
> added to `tests/test_cycle.py` and `tests/test_train_backdate_endpoints.py`.
>
> Deviations from the plan: see §9. · **Supersedes:** the Train date header as the primary
way to log a past day (it stays for corrections)

Three changes, one branch. They're bundled because the composer writes back-dated sets and the
back-date stamp and the clock threshold both decide what those sets mean.

---

## 0. Where things actually stand

| | |
|---|---|
| **The parser** | `gymtracker/import_history.py` — alive and working. `parse_history()` reads `DD/M/YY` date lines and `Name - 3x9 @ 30` / `Name - 10min @ 7` entries. |
| **Its endpoint** | `/api/import-history` (`app.py:2554`) — alive. |
| **Its UI** | A widget at the **bottom of `/analytics`**. ~~Nothing in the nav links there.~~ **Correction (7 Nov):** `/analytics` *is* the **Stats** tab — the nav is built from `_SCHEME_NAV` in `app.py`, not in a template, which is why a template grep missed it. So the importer was never unreachable, only buried below a long Stats page with nothing naming it. Nothing was deleted and nothing needs re-linking. |
| **Back-dating** | Already plumbed end to end: `/api/gym/log-set`, `/api/gym/set/delete` and `/api/gym/session/finish` all take `date`; `get_or_create_today_gym_session(day)` and `get_live_session_state(day)` handle a past day. Covered by `tests/test_train_backdate_endpoints.py`. |
| **Its UI** | The date header on `/train` — step back a day, then log normally. This is what the composer replaces as the *primary* route. |

### The row-shape problem

The parser and the live app write **different rows for the same thing**:

| | `session_id` | `recorded_at` | one set = |
|---|---|---|---|
| Live / back-dated logging | the day's session | `YYYY-MM-DD HH:MM:SS` | one row |
| `import_history.py` | **NULL** | bare `YYYY-MM-DD` | `sets = 3` collapsed into **one** row |

There are 33 legacy rows and 22 bare-date ones in the live database, and `gym_bank` carries
permanent special cases for them — `COALESCE(sets, 1)` in the accumulation query, the
`length(recorded_at) <= 10` arm in `_training_day()`, the `session_id IS NULL` arm in recency.

**The composer writes the modern shape: one row per set.** Otherwise every past workout logged from
now on lands in the legacy bucket, and the rung-pass logic has to keep guessing how a `3×5` row
should count.

---

## 1. The composer

A full-screen sheet. Not a `/train` mode — `/train` is "working out right now", and this is
transcription.

### 1.1 The document model

**The text is the document.** The receipt is a pure render of it. Tapping appends a formatted line
to the text.

That one decision removes most of the state. The alternative — a receipt model with two editors
writing into it — needs conflict rules the moment you tap after typing. Here there is one buffer,
one parse, one render, and tap-vs-type is just two ways to produce the same line.

```
┌─ Fri 30 Oct ──────────────────────────────┐   date spine
├──────────────────┬────────────────────────┤
│ BB Squat - 3x5 @ │  ① BB Squat            │   left: textarea
│ 100              │     3×5 @ 100kg   T1   │   right: live receipt
│ DB Row - 3x8 @ 30│  ② DB Row              │
│ Plank - 3x45s    │     3×8 @ 30kg    T1   │
│ ▌                │  ③ Plank               │
│                  │     3×45s         T3   │
├──────────────────┴────────────────────────┤
│  [+ Add exercise]          [Save session] │
└───────────────────────────────────────────┘
```

- **Phone** (≤ 600 px): the two panes stack, receipt on top, text below, so the receipt stays
  visible above the keyboard. The split is desktop/tablet only.
- The receipt re-renders on every keystroke (debounced ~80 ms). Each line shows **✓ matched**,
  **⚠ no such exercise** (with the closest suggestion) or **⚠ can't read this line**, so a typo is
  visible where you typed it rather than at save.
- Unparseable and unmatched lines **don't block typing**; they block **Save**, and Save names them.

### 1.2 `+ Add exercise` — the single spine

A single spine, repeated, not the twin spine from the plan screen:

> **① group → ② exercise → ③ sets × reps @ weight → Add**

Each node opens only its own list, same interaction grammar as `skSheetOpen`. "Add" appends
`Exercise Name - 3x5 @ 100` to the text, and the receipt grows.

**Why not mirror the twin spine.** The twin spine encodes *this session has exactly two T1 slots* —
a planning constraint for a session you're about to do. A past session already happened; forcing two
T1 columns fights an active-recovery day or a session that went sideways. And it buys nothing:
`classify()` already derives slots, phases, warm-ups and D41 ramp-ups from the logged order. **The
receipt order is the session order**, and that is the only structure the engine needs.

### 1.3 Parsing

Client-side, and **the client sends structured lines, not text**.

This is deliberate. Two parsers — JS for the preview, Python for the save — is a drift class: the
preview would eventually promise something the save doesn't do. The food pages hit exactly this and
solved it with a parity test (`static/js/food_match.js` ↔ `database.py`, checked by
`tests/test_food_autofill.py`). Here we can avoid the problem instead of testing it: the client
parses, the user sees the result, and **that result** is what is posted. The server validates ids
and numbers — which it must do regardless — but never re-parses prose.

`/api/import-history` stays as the bulk/CLI path and keeps its own parser.

**Grammar**, a superset of today's `LIFT_RE`:

| Input | Means |
|---|---|
| `BB Squat - 3x5 @ 100` | 3 sets × 5 reps @ 100 kg |
| `BB Squat - 3 x 5 @ 100kg` | same — spaces, `×`, and a `kg` suffix all tolerated |
| `Pull Up - 3x8` | 3 × 8, bodyweight (weight 0) |
| `Plank - 3x45s` | 3 sets × 45 s — `time` / `weight_time` exercises |
| `Rowing - 20min @ Level 8` | cardio: duration + setting |
| `30/10/26` or `Fri 30 Oct` | a date line (see 1.5) |

Today's regex requires `\d+x\d+` with no spaces and a mandatory `@ weight`, so `Pull Up - 3x8` and
`3 x 5` both fail silently. Worth fixing in `import_history.py` at the same time, so the two
grammars stay the same shape.

**Exercise matching** reuses the tiering in `food_match.js` — exact > name prefix > word prefix >
substring > strict typo. Extract the generic scorer into `static/js/name_match.js` and have
`food_match.js` keep the food-specific plural rules on top. Same matching behaviour in both places,
one implementation, and `test_food_autofill.py` keeps guarding it.

### 1.4 Save

**One endpoint, one transaction** — `POST /api/gym/session/backfill`:

```json
{ "date": "2026-10-30",
  "lines": [ {"exercise_id": 12, "sets": 3, "reps": 5, "weight_kg": 100},
             {"exercise_id": 31, "sets": 3, "duration_s": 45} ],
  "replace": false }
```

Not N× `/api/gym/log-set`, for two reasons: a half-written past session is worse than none, and N
calls means N `restamp_if_stamped()` passes instead of one `stamp_session()` at the end.

It then:

1. `_valid_training_day(date)` — reject future/garbage (existing helper).
2. `get_or_create_today_gym_session(day)` — reuses that day's session if there is one.
3. Expand each line into **`sets` individual rows**, `recorded_at = day 14:00:00 + n seconds`
   where `n` is the running set index across the whole receipt.
4. `end_gym_session(sid)` then `stamp_session(sid)`.
5. Re-stamp later sessions (§4).
6. Return the stamped live state so the receipt renders back exactly as saved.

**Editing an existing day.** If the day already has a session, the composer loads it into the text
pane as lines, and `replace: true` deletes that session's rows before inserting. Note
`get_or_create_today_gym_session` already re-opens a finished session (`SET finished = 0`), so the
re-finish in step 4 is the existing contract, not new behaviour.

### 1.5 Multi-day (optional, decide at build time)

The parser handles several days in one paste, and that's the fastest way to backfill a notebook. If
the text contains date lines, the right pane renders **one receipt card per day** and Save writes
them all, each its own session. With no date lines, the spine's date applies to everything. The
single-day case is unaffected, so this can land later without rework.

### 1.6 Entry points

- **Home week board** — tapping a day with no session opens the composer on that date. This is the
  natural gesture and the board already knows which days are empty.
- **`/train`** — a "Log a past workout" button near the date header.
- **`/analytics`** — the existing import widget stays where it is, already reachable from the **Stats** tab.

The `/train` **date header stays**. It's load-bearing for things the composer deliberately doesn't
do: deleting one set from a past day, flipping a receipt phase, correcting a single number. The
composer becomes the primary route for *entering* a past session; the header stays the route for
*amending* one.

---

## 2. Back-dated stamp: noon → 2 PM

`day 12:00:00` becomes **`day 14:00:00 + n seconds`**, n being the set's index in the session.

Two changes in one:

- **2 PM** is a more plausible session time, so the 48 h clock reads closer to the truth. Noon
  against a 4 AM rollover was chosen only because it can't misfile the day; 2 PM is just as safe
  (14:00 − 4 h = 10:00, same day).
- **`+ n`** closes **open item O4** on D33 — *"give each one `12:00:00 + n s` so they
  stay strictly ordered"*. Chronological order is load-bearing: `classify()` reads the ordered list,
  and D17 makes order part of the logic rather than presentation. Right now back-dated sets share a
  timestamp and fall back to `id` order, which holds by luck rather than by design.

**Touches:** `app.py:2110` (the `day + " 12:00:00"` fallback), `gym_bank.py:761` (the back-dated
session's `performed_at`), and the `log_gym_set` docstring that spells out the noon rule.

**Existing data:** 3 progression rows and 1 session carry the noon stamp. Migrate them for
consistency — it's four rows and it keeps the "every back-dated set is at 2 PM" invariant true.

**New decision:** `D56 — back-dated sets carry `day 14:00:00 + n s`.` Supersedes **D33**.

---

## 3. 40 h → 48 h, and the rename

### 3.1 The threshold

`CYCLE_HOURS = 40` → `48`. It's one constant: `overdue()` divides by it, `evaluate()` and
`recommend()` ship it to the frontend as `threshold_h`, `week_summary()` uses it for the coverage
bands, and `fatigue.due_series()` imports it. Nothing else hard-codes 40.

**Knock-on, both intended:**

- The **cadence note** in `cycle-clock.md` recomputes: 4 groups within 48 h at 2 T1s per session
  needs a session every **24 h**, not 20 h. Materially more achievable — probably why you want it.
- The home week board's **coverage bands redraw for past weeks**, since each T1 set now covers
  `[t, t+48 h]`. Past weeks will look better covered than they did. That's a re-measurement, not a
  rewrite of history — the sets are untouched.

The stamped `program` value does **not** protect the old threshold: the module is looked up by key
and its constant is global, so old sessions already re-render at whatever `CYCLE_HOURS` currently
says. What the stamp protects is `phase` and `kind`, which are stored per row. So changing the
number is safe, and the clock is a "right now" reading by nature.

### 3.2 The rename to `cycle`

`cycle_40h` is also a module, a `logic/` directory, a migration, a test file, a JS/CSS pair, and the
value stamped on all 28 sessions. Rename to a **neutral `cycle`** with the hours as config, so the
next change to the number renames nothing.

| From | To |
|---|---|
| `gymtracker/programs/cycle_40h.py` | `gymtracker/programs/cycle.py` |
| `KEY = 'cycle_40h'` · `LABEL = '40-hour cycle'` | `KEY = 'cycle'` · `LABEL = '48-hour cycle'` (label from `CYCLE_HOURS`) |
| `logic/programs/cycle-40h/` | `logic/programs/cycle/` |
| `migrations/migrate_cycle_40h.py` | left in place — a migration is a dated historical record |
| `tests/test_cycle_40h.py` | `tests/test_cycle.py` |
| `static/js/train_cycle.js`, `train_cycle.css` | unchanged, already neutral |
| `gym_sessions.program = 'cycle_40h'` (28 rows) | `'cycle'`, by migration |

`PROGRAMS` should keep `'cycle_40h'` as an **alias** to the same module, so an un-migrated row, a
cached page or a stale service-worker copy resolves instead of falling back to the default. Cheap
insurance; one dict entry.

**New decision:** `D55 — the cycle is 48 h; the program key is `cycle`, hours are config.`
Supersedes **D7**.

### 3.3 Docs

`logic/` is the stated source of truth — *"When the code or a wireframe disagrees with them, either
fix the code or update the doc first."* So the doc edits are part of the change, not follow-up:
`README.md` (active program, glossary), `cycle-clock.md` (every threshold, the state table, the
cadence note, the snapshot), `session-flow.md`, `completion-and-goals.md`, `PROGRAM-INTERFACE.md`,
and `DECISIONS.md` (D55–D57 appended, D7/D33 marked superseded — per the file's own rule, appended
rather than edited in place).

---

## 4. Knock-on effects of a back-dated session

Most of this is free, because the engine derives from raw sets:

| Effect | How it updates |
|---|---|
| Rung passes, mastery, working weight | **Automatic** — `accumulation.history()` reads `gym_progression` each call |
| 48 h cycle clocks | **Automatic** — `MAX(recorded_at)` over T1 sets |
| Fatigue load, freshness, spike flags | **Automatic** — `fatigue._rows()` over a 120-day window |
| Home week board, coverage bands | **Automatic** |
| `phase` per set, session `kind` | **`stamp_session()`** — must be called by the save |
| This session's learned recovery (D47) | **`stamp_session()` → `learn_from_session()`** |
| **Later sessions' learned recovery** | ⚠️ **stale — see below** |

### The stale-learning problem

`gym_recovery_events` is the one piece of **persisted** derived state. D47 compares a T1's e1RM
against the fatigue model *as it stood at that session*. Insert a session into the past and every
later session's stored `perf` event was computed from a model that didn't know about it.

**Fix:** after a backfill, re-stamp every session from that day onward. `learn_from_session()`
already deletes and rewrites its own `(session_id, group)` row, so this replaces rather than stacks
— the function is built for it. With 28 sessions and 184 sets in total it is well under a second,
and it can simply re-stamp **all** sessions rather than reasoning about which are affected.

`ensure_stamped()` would eventually stamp the new session anyway (it's a past day with
`program IS NULL`), but it wouldn't touch the later ones. The explicit pass is the point.

---

## 5. Build order

1. **Rename + 48 h** — self-contained, lands first, nothing depends on it. Migration for the 28
   `program` values + the alias. Update `logic/`. `tests/test_cycle.py` green.
2. **2 PM + `n` seconds** — small, and the composer depends on it. Migrate the 4 noon rows. Extend
   `test_train_backdate_endpoints.py` with an ordering assertion.
3. **`/api/gym/session/backfill`** — server-side, testable headless, no UI yet.
4. **Re-stamp cascade** — on the backfill path, with a test that a later session's `perf` event
   changes when a past session is inserted.
5. **`static/js/name_match.js`** — extract from `food_match.js`; `test_food_autofill.py` must stay
   green, which is the proof the extraction was faithful.
6. **The composer** — receipt render, then the text pane, then the tap spine, then the entry points.
7. **`import_history.py` grammar** — widen to match §1.3 and keep `/api/import-history` working.
   (No nav link needed — see §0.)

Steps 1–4 are shippable on their own: back-dating gets better even with no new UI.

---

## 6. Open questions

- **Cardio in the tap spine.** The grammar handles `Rowing - 20min @ Level 8`, but a cardio node in
  the single spine means a different third step (duration + setting, no sets×reps). Worth it, or
  leave cardio to the text pane?
- **Multi-day** (§1.5) — in the first build, or later?
- **`sets`, `reps` ceilings.** `_MAX_REPS` is 1000 per set, but a receipt line saying `99x99` would
  silently write 99 rows. The backfill endpoint wants its own cap on sets-per-line (8?) and
  lines-per-session (40?), separate from the per-set ceilings.

---

## 9. Deviations from the plan, and what testing changed

**§0 was wrong about why the importer vanished.** The plan said nothing in the nav linked to
`/analytics`. It does — `/analytics` *is* the **Stats** tab, built from `_SCHEME_NAV` in `app.py`
rather than in a template, which is why grepping the templates found nothing. The importer was
never unreachable, just buried at the bottom of a long page. No nav change was made.

**Replace is explicit, never inferred.** The first build set `replace: true` whenever the day
already had sets, so typing onto a day you had already trained would have **wiped that session** on
save. The button said "Replace", but you had never been shown what you were replacing. Replacing
now requires loading the day for editing first (`Load & replace instead`), and the Save button
turns red when it will destroy something. Caught in the browser pass, against a real session.

**A sets-per-line cap was kept.** You said no 999-handling was needed, and there is no ceremony
around it — but a line expands to `sets` rows, so an unbounded value is an unbounded insert from a
typo. `_MAX_BACKFILL_SETS_PER_LINE = 20` and `_MAX_BACKFILL_LINES = 60`, both generous enough never
to be met in practice.

**`tests/test_scheme_accumulation.py` was missing a table** (`gym_functions`) and crashed outright.
That one line is fixed. Three of its checks still fail — they are from an unfinished D40 edit in the
working tree and were failing before any of this; they have been left alone.

**`CYCLE_HOURS` had no test.** The constant drives the arc, the due/overdue states, the
recommendation score and the week board's coverage bands, and nothing pinned it — it could have been
changed by accident with every test still green. `tests/test_cycle.py` now pins it, along with the
`overdue()` maths and the `cycle_40h` alias.

**Back-filling can reclassify later sessions.** See D58a: re-stamping re-runs D41 ramp detection,
whose reference is the lift's heaviest recent set. A back-fill heavier than a session that followed
it turns that later day's T1 work into `warm`. Correct on truthful data; surprising the first time
it happens. D58b records a related question about how `ramp_ids()` reads D41.
