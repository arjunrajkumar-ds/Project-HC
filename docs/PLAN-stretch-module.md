# PLAN: Stretch module + Admin config panel

| | |
|---|---|
| **Status** | Spec v4 (26 Dec). All questions answered. Ready to build (no mock-up). No code yet. |
| **Owner** | Arjun · built with Quick |
| **Date** | 26 Dec 2026 |
| **Content source** | `muay-thai-stretch-research.md` (3 presets, JSON seed) |
| **Touches** | New: `gymtracker/stretch_routes.py`, `gymtracker/stretch_db.py`, `gymtracker/settings.py`, `gymtracker/admin_routes.py`, `templates/stretch/*`, `templates/admin/settings.html`, `static/js/stretch_player.js`, `static/js/stretch_builder.js`, `static/css/stretch.css`, `migrations/migrate_stretch_module.py`, `tests/test_stretch_*.py`, `tests/browser/test_stretch.py`. Edited: `gymtracker/app.py` (register blueprints, nav), `gymtracker/database.py` (init tables), `templates/base.html` (nav item only), `static/js/sw.js` (cache list). |

---

## 1 · Why

Muay Thai training has no mobility side in the app. The goal is a guided, timed stretch session you can follow with the phone on the mat: big countdown, the next stretch announced, sides swapped automatically. Sessions get logged, so stretching shows up next to training.

A second need comes up at the same time: per-profile flags (capabilities) are currently seeded in `database.py` code. An **Admin** panel, visible only to Arjun, lets you manage them, along with all the new stretch settings, without touching code.

## 2 · Decisions locked (26 Dec 2026)

| # | Question | Answer | Consequence |
|---|---|---|---|
| S1 | Who gets it | **Per-profile toggle** | New capability `stretch`, granted to profile 1 by default. Profiles 2/3 get it when it's toggled on in Admin. |
| S2 | Admin panel | **Arjun only.** Manages per-profile and global app settings | New capability `admin`, seeded to profile 1 and **impossible to revoke from profile 1** (lock-out guard). |
| S3 | Player mode | **Auto + manual**: auto-advance with pause / skip / back / +10 s | One player state machine (§ 6). |
| S4 | Stretch length | **Configurable in the panel** | Global hold multiplier and per-profile override (§ 8.2). The player can also nudge it at runtime (§ 6.4). |
| S5 | Routines | **Presets + custom builder** | Presets are read-only. "Duplicate to edit" makes a custom copy. |
| S6 | Warm-up length | **Keep as researched** (~11.5 min) | Seeded as-is. |
| S7 | Entry point | **Inside Train → Cardio**, next to the Muay Thai button | No top-level nav item. § 7.1 rewritten. |
| S8 | Home calendar | **Stretch icon on the home week-strip / tracker** | § 7.3 rewritten and § 14 added. |
| S9 | Visuals | **Enhanced Muay Thai mannequin (three.js) plus a high-fidelity SVG pose beside it** | § 15 added. Moves gain a `pose` definition. |
| S11 | Ladder profiles (2/3) | **Home icon only**, no Train button | The home week-strip icon / Today chip becomes a tappable entry point (§ 14). |
| S12 | Mannequin style | **`solid`**, the same as Muay Thai, with `kit:'stretch'` | M10 removes gloves only; lighting and materials are unchanged. |
| S13 | Training-logic settings | **Editable**, with ⚠ confirm dialogs | § 8.3 rule 4 applies. No read-only mode. |
| S14 | Accent | **New direction: tight and aesthetic.** No new hue. Stretch uses a monochrome "chalk" treatment: `--text-strong` lines on `--surface`, with target areas in a cool desaturated tint `rgba(205,214,224,.18)` and outline `#cdd6e0`. Gold stays the only colour reward. | Replaces `--stretch-bg/fg` (sage-teal) with `--stretch-ink: #cdd6e0; --stretch-wash: rgba(205,214,224,.10)`. |
| S15 | Train hooks | **None** | Drop the "Warm up first?" and Dusk-card chips from § 7.2. The contextual suggestion stays on the hub only. |
| S16 | Logging depth | **Per-area tightness, plus ML-ready data collection** | § 16 added. |
| S17 | Admin auth | **No PIN** | Session profile + `admin` capability only. |
| S18 | Day boundary | **Same as gym** (`ROLLOVER_HOUR` / backdate rules) | `stretch_sessions.date` uses the shared training-day helper. |
| S19 | Streak | **A stretch day keeps the gym/workout streak alive** | The streak calc unions stretch days (§ 14). |
| S20 | Both on one day | **Show both** (dot + icon) | As drawn in § 14. |
| S10 | Admin scope | **Move all applicable existing settings in** | § 8.3 inventory added. Build stage B grows. |

## 3 · Fit with existing architecture

- **Capabilities, not engines.** Stretch is orthogonal to `workout_engine` (scheme/ladder). It is gated by `has_capability(pid, 'stretch')`, the same idiom as `nicotine_counter`, `gym_panels` and `food_goals`. The blueprint `stretch.` is **not** added to any engine's `blueprint_prefixes`. A `before_request` capability guard in the blueprint returns 404 when the capability is missing (404, not 403, matching the "hidden" convention).
- **Theme.** `body.pandora` tokens only. A new semantic pair is added in `base.html` next to `--pilates-*`:
  `--stretch-ink: #cdd6e0; --stretch-wash: rgba(205,214,224,.10);` (S14: monochrome chalk, no new hue).
  Gold (`--gilt` / `--dw-gold`) follows the "gold means earned" rule: it appears only on session completion and streak met, never on the running timer.
- **Fonts.** Inter (UI), JetBrains Mono (countdown digits, tabular). The Muay Thai yant fonts (Kanit / Noto Serif Thai) are used **only** on the session-finished card's title, so it ties visually to the Muay Thai screen. No new font files.
- **Motion.** Follows `logic/shared/motion-and-aesthetics.md`: L0 for taps, L1 for step change, L3 for session finished (capped short; this is not a big earned moment), with `prefers-reduced-motion` snapping to the end state.
- **Screen wake.** Reuse the `static/mt/awake.mp4` keep-awake trick from the Muay Thai round timer, plus the `navigator.wakeLock` API when available.
- **Migrations.** Additive and idempotent. Back up `tracker.db` first (`tracker.db.bak-stretch-YYYYMMDD-HHMMSS`). Run with the app stopped. Same pattern as `migrate_mt_combos.py`.

## 4 · Data model

```sql
-- Library (shared across profiles; customs are owned)
stretch_moves (
  id INTEGER PK, slug TEXT UNIQUE, name TEXT NOT NULL,
  area TEXT NOT NULL,          -- hips|adductors|hip_flexors|hamstrings|quads|glutes|calves_ankles|t_spine|shoulders|neck|wrists|full
  position TEXT NOT NULL,      -- standing|kneeling|seated|supine|prone|quadruped  (drives "get down" cue)
  kind TEXT NOT NULL,          -- dynamic|static
  sided INTEGER NOT NULL DEFAULT 0,   -- 1 = do L then R
  default_s INTEGER NOT NULL,  -- per side if sided
  cue TEXT, mistakes TEXT, regression TEXT,
  is_preset INTEGER NOT NULL DEFAULT 0, owner_profile_id INTEGER NULL,
  archived INTEGER NOT NULL DEFAULT 0, created_at TEXT, updated_at TEXT
)

stretch_routines (
  id INTEGER PK, slug TEXT UNIQUE, name TEXT NOT NULL,
  type TEXT NOT NULL,          -- warmup|cooldown|recovery|custom
  description TEXT,
  is_preset INTEGER NOT NULL DEFAULT 0, owner_profile_id INTEGER NULL,
  source_routine_id INTEGER NULL,   -- set when duplicated from a preset
  archived INTEGER NOT NULL DEFAULT 0, sort_order INTEGER, created_at TEXT, updated_at TEXT
)

stretch_routine_steps (
  id INTEGER PK, routine_id INTEGER NOT NULL REFERENCES stretch_routines(id) ON DELETE CASCADE,
  ord INTEGER NOT NULL, move_id INTEGER NOT NULL REFERENCES stretch_moves(id),
  side TEXT NOT NULL,          -- L|R|both   (sided moves expand to 2 rows at save time, matching the JSON seed)
  duration_s INTEGER NOT NULL, rest_s INTEGER NOT NULL DEFAULT 0,
  cue_override TEXT,
  UNIQUE(routine_id, ord)
)

stretch_sessions (
  id INTEGER PK, profile_id INTEGER NOT NULL, routine_id INTEGER NOT NULL,
  routine_snapshot_json TEXT NOT NULL,   -- frozen steps actually played (after multiplier) → history never drifts
  date TEXT NOT NULL,                    -- training-day date (same day-boundary rule as gym; see § 13 Q8)
  started_at TEXT NOT NULL, finished_at TEXT,
  status TEXT NOT NULL,                  -- open|finished|abandoned
  planned_s INTEGER, actual_s INTEGER,
  hold_multiplier REAL NOT NULL DEFAULT 1.0,
  -- per-area tightness lives in stretch_area_ratings (§ 16)
  notes TEXT, client_id TEXT UNIQUE
)

stretch_session_steps (
  id INTEGER PK, session_id INTEGER NOT NULL REFERENCES stretch_sessions(id) ON DELETE CASCADE,
  ord INTEGER NOT NULL, move_id INTEGER NOT NULL, side TEXT NOT NULL,
  planned_s INTEGER NOT NULL, actual_s INTEGER NOT NULL,
  outcome TEXT NOT NULL,       -- done|skipped|extended|partial
  flag TEXT NULL,              -- tight|pain|null  (tap during/after the step)
  UNIQUE(session_id, ord)
)

-- Settings (new, general-purpose; used by Admin panel)
app_settings (
  key TEXT NOT NULL, scope TEXT NOT NULL,     -- 'global' | 'profile:<id>'
  value_json TEXT NOT NULL, updated_at TEXT,
  PRIMARY KEY (key, scope)
)
```

- **Resolution order** for any setting: `profile:<id>` → `global` → registry default (§ 8.1).
- **Snapshotting**: the player runs from `routine_snapshot_json`, built at session start. Editing a routine mid-session or later never changes history.
- **Seeding**: the research JSON is committed at `gymtracker/seed/stretch_presets.json`. The migration upserts by `slug`, so re-running it updates the preset text but never touches customs.
- **Capability seed**: `stretch` and `admin` are seeded to profile 1 in `init_db`, the same way as `gym_panels`.

## 5 · Screens

All screens are mobile-first (390 px design width), single column, `--surface` cards with `0.5px var(--border)` and 10–14 px radius, matching `pilates_session.html` / the Train sheets.

### 5.1 `/stretch` hub
- **Header**: "Stretch" with a `--stretch` badge. Sub-line: "Last: Cooldown · 2 days ago".
- **Suggested card** (top, larger): picks a routine by context (§ 7.2) and shows a "Start" primary button.
- **Presets**: three cards (Warm-up · Cooldown · Recovery). Each shows its duration (computed with the active multiplier, e.g. "11:30"), stretch count, position strip (tiny icons standing → floor), and last-done date. Tap opens Preview.
- **My routines**: customs, with a "+ New routine" ghost card at the end.
- **This week**: 7 dots (week-strip style, reusing `_week_strip.html` styles), filled `--stretch-ink` on days with a finished session.

### 5.2 Routine preview `/stretch/r/<slug>`
- The full step list: name, area chip, side tag (L / R / ⇄), mm:ss, and a position change marker ("↓ to floor").
- Controls: **Hold length** segmented control (Short 0.75× · Standard 1× · Long 1.25× · Custom), defaulting to the resolved setting. The total updates live.
- Buttons: **Start**, plus **Duplicate & edit** on presets or **Edit** on customs.
- Collapsible "Safety notes" pulled from the research doc § 5.

### 5.3 Player `/stretch/play/<session_id>` (full-screen, the core of the module)

```
┌──────────────────────────────┐
│ ✕   Cooldown        7 / 19   │  ← top bar; segmented progress bar beneath (one seg per step)
│                              │
│        ╭──────────╮          │
│       │   0:24    │          │  ← countdown ring, JetBrains Mono 64px, ring stroke --stretch-ink
│        ╰──────────╯          │
│   Pigeon Pose · LEFT ▸       │  ← name 22px Inter SemiBold, side pill
│   Hips · glutes              │
│ "Square hips, fold forward   │  ← cue, --muted, 15px, max 2 lines
│  from the hip, breathe out." │
│                              │
│  [ tight ]   [ pain ]        │  ← quiet flag chips
│                              │
│  ⟲ back    ❚❚ pause   skip ⟶ │  ← 56px touch targets
│          +10s                │
│ ─────────────────────────────│
│ NEXT  Pigeon Pose · RIGHT 0:45│  ← next-up strip
└──────────────────────────────┘
```

**Phases per step:** `prep` (5 s, configurable: "Get into position", ring dim and fills backwards, next name shown big), then `hold` (main countdown), then `rest/transition` (the step's `rest_s`; shows the NEXT stretch as the main content).

**Side swap:** when moving from L to R of the same move, the prep shows "Switch sides". Default length is 3 s instead of 5 s.

**Position change:** if the next step's `position` differs (e.g. standing → seated), the prep shows "↓ Down to the mat" with a 2 s bonus.

**Audio / haptics (configurable):** a soft tick at 3-2-1, a chime at the end of the hold, a different chime at the halfway point for holds of 60 s or more, and `navigator.vibrate([12,40,18])` where supported. Audio uses the Web Audio API with synthesized tones, so no new assets are needed. Optional voice cues through `speechSynthesis` ("Pigeon pose, left side") are **off** by default.

**Lock screen / backgrounding:** the timer is driven by wall-clock deltas (`performance.now()` plus a stored `phase_ends_at`), so a throttled tab catches up correctly. On returning, the player shows the correct step and doesn't replay missed beeps.

**Exit (✕):** a sheet with "Finish now (log as partial)", "Discard" and "Keep going".

### 5.4 Finished card (L3, ≤ 1.6 s, skippable)
- The ring closes, sweeps gold once, and a ✓ springs in. Title (Kanit 600): "Cooldown done". Stats: time, steps done / skipped, flagged areas.
- Optional **tightness check**: 1–5 chips, "How loose do you feel?" (skippable). This is the post rating. A pre rating is asked on Start only if the `stretch.ask_tightness` setting is on.
- Notes field (collapsed). Buttons: **Save** (default focus) and **Discard**.

### 5.5 Builder `/stretch/build[/<id>]`
- Name, type (warm-up / cooldown / recovery / custom).
- **Step list**: drag handles (reuse the reorder pattern from the exercise bank, `gym_reorder_function` UI), and each row has a duration stepper (±5 s, long-press ±15 s) and a rest stepper.
- **+ Add stretch** opens a bottom sheet with the move library, filterable by area, position and kind, plus search. Picking a sided move adds both L and R rows by default, linked so they share a duration (unlink toggle).
- **+ New move** (inline sheet): name, area, position, kind, sided, default seconds, cue, regression.
- A live footer shows the total time and position-change count, with a warning chip when there are 3 or more floor↔standing changes ("Lots of up-and-down, consider reordering").
- Validation: steps have 5–300 s of hold, 0–60 s of rest, and a routine has at least 1 step. Unsaved-changes guard.

### 5.6 History integration
- `/sessions` list gets a `stretch` badge row. `/stretch/session/<id>` is a detail view in the same style as `pilates_session.html`, showing done / skipped / flagged per step.

## 6 · Player state machine (`static/js/stretch_player.js`)

```
IDLE → PREP → HOLD → REST → (next step) PREP … → FINISHED
          ↘ PAUSED ↙  (from any running phase; resumes the same phase with the remaining time)
```

| Control | Behaviour |
|---|---|
| **Pause / Resume** | Freezes `phase_ends_at`. Tapping the ring also toggles it. Space bar on desktop. |
| **Skip ⟶** | Ends the current step as `skipped` (or `partial` if ≥ 50% was held), then goes to the next PREP. |
| **Back ⟲** | In the first 3 s of a step, goes to the previous step. Otherwise restarts the current step. |
| **+10 s** | Adds to the current HOLD and marks it `extended`. Can be tapped repeatedly. |
| **Auto-advance** | On by default. A setting can make it **"tap to continue"** after each HOLD (same UI, the REST phase waits). |
| **Flags** | `tight` / `pain` toggle on the current step. `pain` shows a gentle toast: "Ease off. Skip if it's sharp." |

### 6.1 Persistence
- `POST /stretch/api/session` (start) → returns `session_id` and the snapshot.
- `POST /stretch/api/session/<id>/step` after each step ends (idempotent on `(session_id, ord)`).
- `POST /stretch/api/session/<id>/finish`.
- **Offline-tolerant:** steps queue in `localStorage` with `client_id`s and flush on reconnect (the same idea as `pilates_sets.client_id`). Reopening `/stretch` with an open session for today offers **Resume**.

### 6.2 Timing math
`effective_hold = round_to_5(step.duration_s × multiplier)`, clamped to [10, 300]. Dynamic moves (`kind=dynamic`) are **not** scaled by default (setting `stretch.scale_dynamic` = false), because rep-based warm-up drills shouldn't stretch out.

### 6.3 Reduced motion
The ring updates in 1 s steps instead of a continuous sweep, and there are no springs or sheen.

### 6.4 Runtime length nudge
A long-press on the ring opens a quick sheet: "Holds: Short / Standard / Long for the rest of this session". It recomputes the remaining steps only and is stored on the session.

## 7 · Integration points

### 7.1 Entry point (S7: inside Train → Cardio)
- **Cardio sheet**: a **Stretch** button is rendered directly below the Muay Thai button, in the same component and size. Its count line reads "Cooldown done · 14:32" or "3 routines". It's capability-gated, so profiles without `stretch` see no button.
- Tapping it opens the **Stretch sheet** (a full-height sheet, the same container as the Muay Thai screen) containing the hub (§ 5.1). Preview, player and builder are routes under `/stretch/*`, so deep links and resume still work. The sheet's ✕ goes back to the Cardio sheet.
- **Ladder engine profiles** (2/3): **no Train button** (S11). They reach Stretch from the home entry point (§ 14), and the button is not rendered in the ladder Train screen even if the capability is granted.
- Stretch sessions are **not** gym sets. They never create `gym_sessions` rows, don't touch the cycle clock, fatigue or rest timer, and don't add "N min cardio" to the status line.
- The nav item "Admin" (cog) appears only if `has_capability(pid,'admin')`. Its placement is the top-right of the home header, next to the profile switcher.

### 7.2 Contextual suggestion (hub + Train)
- **Before training**: if there's an open gym or Muay Thai session today with no sets yet → suggest Warm-up.
- **After training**: if a session today was finished or last logged < 3 h ago → suggest Cooldown.
- **Rest day**: no training today and none planned → suggest Recovery.
- **No Train screen hooks** (S15).

### 7.3 Home
See § 14. No separate home panel in v1. The week-strip / tracker icon covers it, and a "Stretched ✓" chip shows in the Today session partial (`_today_session.html`) when there's a finished stretch on the viewed date.

## 8 · Admin panel `/admin/settings` (profile 1 only)

### 8.1 Settings registry (`gymtracker/settings.py`)
This is a single Python dict, the source of truth, so the UI renders itself from it:

```python
SETTINGS = {
  'stretch.hold_multiplier': dict(type='float', default=1.0, min=0.5, max=2.0, step=0.05, scopes=('global','profile'), label='Hold length multiplier'),
  'stretch.prep_s':          dict(type='int',   default=5,   min=0, max=15, scopes=('global','profile')),
  'stretch.side_swap_s':     dict(type='int',   default=3,   min=0, max=10, scopes=('global','profile')),
  'stretch.auto_advance':    dict(type='bool',  default=True, scopes=('global','profile')),
  'stretch.scale_dynamic':   dict(type='bool',  default=False, scopes=('global',)),
  'stretch.sound':           dict(type='enum',  default='chime', options=('off','tick','chime'), scopes=('global','profile')),
  'stretch.voice':           dict(type='bool',  default=False, scopes=('profile',)),
  'stretch.haptics':         dict(type='bool',  default=True,  scopes=('profile',)),
  'stretch.ask_tightness':   dict(type='bool',  default=False, scopes=('profile',)),
  # existing hard-coded values migrated in (phase 2, see § 13 Q6):
  # 'food.energy_unit', 'food.calorie_goal', 'protein.g_per_kg', 'mt.round_s', 'mt.rest_s' …
}
get_setting(key, profile_id) / set_setting(key, scope, value) / reset_setting(key, scope)
```
- Validation is server-side against the registry. Unknown keys are rejected.
- `get_setting` is cached per request (`flask.g`).

### 8.2 UI layout
- **Tabs**: `Profiles` · `Global` · `Capabilities`.
- **Profiles**: a profile switcher (Arjun / Gayathri / Raj). Each setting row shows the effective value, its source chip (`profile` / `global` / `default`), and a ↺ reset-to-inherited control.
- **Global**: same rows, global scope.
- **Capabilities**: a matrix of **profiles × capability keys** (`stretch`, `nicotine_counter`, `gym_panels`, `food_goals`, `admin`) with toggles. `admin` on profile 1 is disabled with a lock icon and the tooltip "Can't remove your own admin". Changing `workout_engine` is shown read-only here (out of scope).
- **Save model**: each control autosaves (`PATCH /admin/api/setting`), showing an inline ✓ (L0) or an error toast. No global save button.
- **Guard**: `before_request` checks `has_capability(pid,'admin')`, otherwise 404. Mutating requests require the active session profile to be 1 *and* hold `admin`. CSRF: reuse whatever the app uses for its POSTs (check § 13 Q7).
- **Audit**: append-only `app_settings_log (key, scope, old_json, new_json, profile_id, at)`, with the last 20 changes shown at the bottom of the panel.

### 8.3 Existing settings to move in (S10)

Inventory from the current code. **Profile** = a personal preference. **Global** = app tuning, shown under an "Advanced, changes training logic" collapsible with a warning chip. **Stays a constant** = physics, schema or versioning, not a setting.

| Key | Current home | Scope | Type / range | Notes |
|---|---|---|---|---|
| `food.energy_unit` | Day-fill cog panel (storage to confirm: localStorage or DB) | profile | enum kcal / kJ | The Day-fill cog keeps working and writes through `set_setting`. |
| `food.calorie_goal` | `macro_goals.calories` via `/food/api/calorie-goal` | profile | int 500–10000 | Stays in `macro_goals` (source of truth). Admin edits through the same setter, it's a **proxy row**, not duplicated into `app_settings`. |
| `food.protein_g` / `carbs_g` / `fat_g` | `macro_goals` | profile | float | Proxy rows, same as above. |
| `home.cal_hit_band` | `app.py HOME_CAL_HIT_BAND = 0.10` | global | 0.02–0.3 | |
| `home.cal_partial_band` | `HOME_CAL_PARTIAL_BAND = 0.25` | global | > hit band | Cross-field validation. |
| `home.protein_partial` | `HOME_PROT_PARTIAL = 0.70` | global | 0.3–0.99 | |
| `home.streak_max_gap` | `STREAK_MAX_GAP = 3` | global | 1–7 days | |
| `home.pace_weeks` | `PACE_WEEKS = 4` | global | 1–12 | |
| `day.rollover_hour` | `gym_bank.ROLLOVER_HOUR = 4` | global | 0–6 | ⚠ Used inside `TODAY_SQL`, built at import time. It must become a function evaluated per query. |
| `day.backdate_hour` | `gym_bank.BACKDATE_HOUR = 14` | global | 0–23 | |
| `cycle.hours` | `programs/cycle.CYCLE_HOURS = 48` (D55) | global | 24–96 | `LABEL` is derived, so make it a function. |
| `cycle.overdue_cap` | `OVERDUE_CAP = 3.0` (D44) | global | 1–6 | |
| `cycle.support_sets` | `SUPPORT_SETS = 3` (D60) | global | 2–5 | ⚠ Mirrored in `train_cycle.js:472`. The JS value must be injected from the server (`window.CFG`), not hard-coded. |
| `cycle.score_tie` | `SCORE_TIE = 0.15` | global | 0–0.5 | |
| `ladder.mastery` | `accumulation.MASTERY = 5` | global | 3–8 | ⚠ Changing it rewrites what "mastered" means for history. Needs a confirm dialog. |
| `ladder.fajin_target` | `FAJIN_TARGET = 2` (D21) | global | 1–4 | |
| `ladder.min_rungs` | `MIN_RUNGS = 3` (D70) | global | 2–6 | ⚠ Mirrored in `train_cycle.js:42`. Inject. |
| `fatigue.warm_weight` | `fatigue.WARM = 0.4` | global | 0–1 | |
| `fatigue.ready` / `fatigue.loaded` | `READY = 35`, `LOADED = 60` | global | 0–100, ready < loaded | |
| `fatigue.checkin_ttl_h` | `CHECKIN_TTL_H = 72` | global | 12–168 | |
| `fatigue.learn_rate` | `database.FATIGUE_LEARN_RATE = 0.15` | global | 0–0.5 | |
| `fatigue.recovery_min/max_factor` | `0.5` / `2.0` | global | | |
| `mt.quickdrill.*` (minutes, mode, theme, round_s, rest_s) | `localStorage mt_qd_settings_v2` in `muay_thai.html` (defaults 20 / blocks / any / 180 / 90) | profile | | Server value becomes the **default**. The on-screen picker still remembers the last choice locally, and Admin shows both. |
| `mt.engine.round_s` / `rest_s` | `engine.js` defaults 180 / 60 | — | | Superseded by the row above, so remove the duplicate default. |
| `stretch.*` | new | per § 8.1 | | |

**Stays a constant:** `KJ_PER_KCAL`, `DB_PATH`, `CHECKIN_MODEL_VERSION`, `WINDOW_DAYS` (perf), `RAMP_*` (retired by D59), `SCHEME_VIZ_THRESHOLD` (legacy), gold hex values (design tokens, not settings).

**Migration rules for moved settings**
1. Each module reads through `get_setting(key, pid)`. The registry default **equals the current constant**, so behaviour is byte-identical with an empty `app_settings` table. A test asserts this for every moved key.
2. Values used at import time (`TODAY_SQL`, `LABEL`) are refactored into functions in the same PR as their move.
3. JS mirrors are fed from a single `window.CFG = {{ client_settings | tojson }}` block in `base.html`, with a whitelist of client-visible keys.
4. Changes to anything flagged ⚠ show a confirm dialog explaining its effect, and the audit log records it.
5. A "Reset all to defaults" button per tab, with confirmation.

## 9 · API surface

| Method | Path | Purpose |
|---|---|---|
| GET | `/stretch` | Hub |
| GET | `/stretch/r/<slug>` | Preview |
| GET | `/stretch/play/<sid>` | Player |
| GET | `/stretch/build`, `/stretch/build/<rid>` | Builder |
| GET | `/stretch/session/<sid>` | History detail |
| POST | `/stretch/api/session` | Start (routine_id, multiplier) |
| POST | `/stretch/api/session/<sid>/step` | Log a step |
| POST | `/stretch/api/session/<sid>/finish` | Finish (tightness, notes) |
| POST | `/stretch/api/session/<sid>/abandon` | Discard |
| POST/PUT/DELETE | `/stretch/api/routine[/<rid>]` | Custom CRUD (presets → 409) |
| POST | `/stretch/api/routine/<rid>/duplicate` | Preset → custom |
| POST/PUT | `/stretch/api/move[/<mid>]` | Custom move CRUD |
| GET/PATCH/DELETE | `/admin/api/setting` | Read / set / reset |
| PATCH | `/admin/api/capability` | Grant / revoke |

## 10 · Build stages (each independently verifiable)

| Stage | Deliverable | Verify |
|---|---|---|
| **A · Data** | Migration, tables, seed from JSON (including `pose` keys), `stretch` / `admin` capability seeds, `settings.py` registry with get/set | `tests/test_stretch_db.py`: idempotent re-run, 3 presets × expected step counts (17 / 19 / 21), totals 690 / 870 / 1455 s, resolution order |
| **B · Admin** | `/admin/settings` with all 3 tabs, guards, audit log. **B2**: move the § 8.3 settings over, one module per commit (food → home → day → cycle → ladder → fatigue → MT), with the `window.CFG` injection | Profile 2 gets 404. Profile 1 can't revoke own admin. Toggling `stretch` on profile 2 makes its Cardio button appear. B2: the full existing suite passes with an empty `app_settings` table (defaults-equal-constants test), and changing `cycle.hours` to 40 changes the clock on `/train`. |
| **C · Hub + preview** | Read-only screens, multiplier preview | Totals match multiplier math. Reduced-motion snapshot. |
| **M · Mannequin + SVG** | `mannequin.js` v2 (§ 15.1), the pose library for all seeded moves, `stretch_pose_svg.js` (§ 15.2) | The Muay Thai combo screen renders exactly as before (screenshot diff, `tests/browser/test_muay_thai.py`). Each pose has its lowest joint on the floor, no limb through the floor or torso, and the SVG matches the 3D view. A gallery page `/stretch/dev/poses` shows every pose. |
| **D · Player** | State machine, audio/haptics, wake lock, persistence, resume | JS unit tests (`tests/js/stretch_player.test.js`) for skip / back / +10 / pause / wall-clock catch-up. Browser test completes a 3-step test routine at 10× speed (`?speed=10` dev flag). |
| **E · Builder** | CRUD, duplicate, drag reorder, new move | Browser test: duplicate cooldown, reorder, change a duration, play it. Presets are immutable (409). |
| **G · ML data** | `gymtracker/ml/`, feature snapshots, backfill, export, Admin Data tab | § 16.6 |
| **F · Integration** | Cardio button, home week-strip icon (§ 14), Today chip, history, Train chips, sw.js cache | Existing suites pass (`tests/run_all.py`). Visual check at 390 px for every screen. |

**Wireframe first:** `docs/wireframes/stretch-player.html` (hub + player + finished + admin), using real tokens and seed data. It needs approval before Stage C, the same flow as the Pilates companion.

## 11 · Acceptance criteria
1. Profile 1 can run the full Cooldown preset hands-free from Start to the finished card with the screen staying awake. L/R swaps, position changes and chimes all happen without a tap.
2. Pause, skip, back and +10 s all work and are reflected in the logged steps.
3. Setting the multiplier to 1.25 in Admin changes the preview total and the player holds for that profile only.
4. Gayathri sees no Stretch until it's toggled on in Admin, then sees the home Stretch chip immediately (never a Train button). She never sees Admin.
5. A custom routine built on the phone survives reload, plays correctly, and editing it later doesn't change past session history.
6. A killed tab mid-session can be resumed on the correct step.
7. All screens use only Pandora tokens. Gold appears only on the finished card.

## 12 · Out of scope (v1)
Video per stretch · progression or flexibility scoring · Apple Health export · sharing routines between profiles · changing `workout_engine` from Admin.

## 13 · Open questions

None. All answered 26 Dec (S1–S20).

## 14 · Home calendar / tracker wiring (S8)

**Surfaces:** `_week_strip.html` (shared, both home screens), `_week_board.html` (weekly board), and the heatmap `_heatmap.html` if it shows activity days (confirm in Stage F).

**Data.** A new helper is added to the existing week builder: `get_stretch_days(pid, start, end) → {date: [{routine_type, actual_s}]}`. The home route context changes `week_days[i]` from `{…, active}` to `{…, active, stretch: {type, minutes} | None}`. This is additive, so existing templates ignore the new key.

**Icon.** A new inline SVG symbol `#ico-stretch` (a figure in a side lunge / long reach, a 12 × 12 grid, 1.5 px stroke, round caps). It's drawn with `currentColor` and coloured `--stretch-ink`. It lives in a `templates/_icons.html` sprite included once in `base.html`, so the Cardio button, hub and history reuse the same glyph.

**Week-strip cell layout** (no change in cell height):

```
 MON        MON         MON
 21         22          23
  •         ⟋           • ⟋        ← gym dot · stretch icon · both (dot left, icon right, 3 px gap)
```
- The icon is 9 px, sitting in the dot's slot (the existing `visibility:hidden` spacer keeps the row aligned).
- A stretch-only day doesn't get the `.active` gold background. Gold stays "earned training day". The icon carries the stretch signal on its own.
- `title` / `aria-label`: "Mon 21 · Gym · Cooldown 14 min".
- Tapping a day cell keeps its current behaviour (date nav). If the day has a stretch, the Today chip (§ 7.3) links to `/stretch/session/<id>`.
- **Home entry point (S11)**: for every profile with `stretch`, the Today chip always renders when viewing today. With no session yet it reads "Stretch" and opens the hub (`/stretch`). With a session it reads "Stretched ✓ Cooldown 14:32" and opens the detail, with a small "+" to start another. This is the **only** entry for ladder profiles, and a second entry for profile 1.

**Week board / heatmap.** The same icon is placed bottom-right in the day tile, plus a weekly total line "Stretch 3× · 41 min" in the board footer (capability-gated).

**Streak (S19).** A finished stretch session (status `finished`, ≥ 50% of planned steps done) counts as an active day for the gym/workout streak (`STREAK_MAX_GAP` logic in `app.py`). It does **not** add the `.active` gold cell styling. The streak helper gets a `include_stretch=True` union, and a test covers a gap bridged only by a stretch day.

**Tests.** `tests/test_home_v3.py` gains a fixture with stretch on a non-gym day and a gym day. It asserts the icon renders, `.active` isn't added for stretch-only days, and the icon is hidden for profiles without the capability.

## 15 · Visuals (S9)

### 15.1 Mannequin v2 (`static/mt/mannequin.js`, backward compatible)

The current rig is a standing fighter. It grounds itself from the **feet only** (`minY` over `lFoot`/`rFoot`), the root never pitches or rolls, the spine bends only through `chestPitch` / `chestRoll`, and poses blend as strikes added on top of `GUARD`. That's fine for combos but not enough for floor stretches. The enhancements:

| # | Change | Why |
|---|---|---|
| M1 | **Ground from all contact points**: `minY` over feet, knees, hands, pelvis, chest and head. A pose can declare `contacts:[…]` to pin specific points to the floor. | Seated, kneeling, supine and quadruped poses would otherwise float or sink. |
| M2 | **Root orientation**: `rootPitch`, `rootRoll` and `rootYaw` scalars applied to `root` before the pelvis | Lying on the back or front, side-lying. |
| M3 | **Two-segment spine**: split `chest` into `lumbar` and `thorax` with independent pitch / roll / yaw (`spineFlex` and `tSpineRot` aliases) | Forward folds, thoracic rotation (open book), cat-cow. |
| M4 | **Neck yaw / roll** (`neckYaw`, `neckRoll`) | Neck stretches for the clinch. |
| M5 | **Wrist / hand direction** (`lHand`, `rHand`), with gloves hidden in stretch mode | Wrist flexor/extensor stretches, hands flat on the floor. |
| M6 | **Absolute pose mode**: `m.pose(def, {ms, ease})` tweens from the current pose to a full pose, instead of strike-on-guard blending. `play()` and `idle()` are unchanged. | Stretch transitions. |
| M7 | **Breathing hold loop**: while holding, a slow amplitude on `spineFlex` and the target limb (a 4-in / 6-out breath cycle, about 1.5° to 3°) to show "sink deeper on the exhale" | A hold looks alive, not frozen. |
| M8 | **Mirror**: `mirrorPose(def)` swaps L/R keys and negates x on the direction vectors. Sided moves store the L side only. | Halves the pose authoring. |
| M9 | **Target highlight**: `m.highlight(['lHamstring','lCalf'], color)` tints the named segments with the `--stretch-ink` emissive at low strength | Shows what you should feel. |
| M10 | **`kit` option**: `'fighter'` (gloves + shorts, the default) or `'stretch'` (no gloves, hand meshes instead). Style stays `solid` with stage lighting (S12). | Hands read clearly in wrist and floor poses. |
| M11 | **Camera presets per pose**: `view:{az, el, dist}` in the pose definition, eased with `setView`. Floor poses get a lower, side-on view. | The pose is readable without fiddling. |
| M12 | **Collision sanity (dev only)**: warns in the console when any segment end goes under the floor or into the torso capsule | Catches bad authoring. |

Compatibility: all new keys default to 0 / absent. The Muay Thai combo screen must be pixel-identical before and after (Stage M test). It's still one WebGL context, re-mounted between hosts (the existing `mount()` contract).

**Pose library** `static/stretch/poses.js`: `{slug: {base:'standing'|'kneel'|'seat'|'supine'|'prone'|'quad', …pose keys, contacts, view, highlight}}` for every seeded move (~37), with `enter` (the transition pose, optional). The pose's slug matches `stretch_moves.slug`. Custom moves pick a **base pose plus a target area** (the same highlight on a generic pose), and the builder can show "no specific pose" gracefully.

**Performance:** the render loop runs only while the player is visible, at 30 fps when a hold is static, and pauses on `visibilitychange`. Pixel ratio is capped at 2 (the current value). It falls back to SVG-only when WebGL isn't available.

### 15.2 High-fidelity SVG pose (beside the mannequin)

Layout in the player (§ 5.3): the stage becomes **two panes**, the mannequin (left, about 60%) and the SVG card (right, about 40%), with the countdown ring overlaid bottom-centre of the mannequin pane. On narrow screens (< 360 px) the SVG card collapses into a thumbnail chip that expands when tapped.

The SVG is **generated from the same pose data**, so the two can't disagree:
- `static/js/stretch_pose_svg.js` runs the same forward kinematics (shared module `pose_fk.js`, extracted from the mannequin) and projects orthographically from the pose's `view`.
- **Drawing style ("anatomy plate")**: tapered limb paths (Bézier capsules with a thicker proximal end), a body fill of `--surface-2` with a 1.25 px `--border-bright` outline, joints as small circles. The **target muscle** is drawn as a separate shaped region (hamstring, adductor, hip-flexor, quad, glute, calf, pec, lat, neck, forearm masks) filled with a `--stretch-ink` gradient at 0.85 opacity and a soft glow. **Stretch direction arrows** are drawn as dashed arcs with arrowheads, showing the "reach / sink" direction defined in the pose (`arrows:[{from, dir}]`). The floor line is a 1 px `--dimmer` line with a subtle contact shadow.
- **Labels**: tiny mono captions with leader lines ("HAMSTRING · L", "keep hips square").
- It animates in sync with M7 breathing (the same phase), with `prefers-reduced-motion` keeping it static.
- It's exportable: the same renderer produces the history thumbnails and the builder's move-picker thumbnails (cached as data-URIs in `localStorage`).

**Quality bar (Stage M)**: each pose is reviewed in the `/stretch/dev/poses` gallery, side by side (3D | SVG), at 390 px. Acceptance means it's readable at a glance from 1.5 m away (the phone on the floor), the target area is unambiguous, and nothing intersects.

## 16 · Per-area logging and ML data foundation (S16)

The aim: capture clean, well-labelled data now, so a model can later personalise hold lengths, routine choice and recovery, without a schema rewrite. **v1 ships the collection, features and export, not a model.**

### 16.1 Capture (user-facing, stays quick)
- **Areas** are a fixed vocabulary in `stretch_areas` (slug, label, sort, svg_mask): `neck, shoulders, t_spine, lats, wrists, lower_back, hip_flexors, glutes, adductors, hamstrings, quads, calves_ankles`.
- **Pre rating (optional, off by default)** and **post rating (on the finished card)**: a body-map row showing only the areas that routine targets. Each area is a 5-step chip (1 = very tight … 5 = loose). One tap per area, skip allowed.
- **During a step**: the existing `tight` / `pain` flags, now tied to the step's area automatically.
- **Context chips** (finished card, one tap, optional): `pre-training` / `post-training` / `rest day` (pre-filled from § 7.2), and feel (`fresh` / `sore` / `beat up`).

### 16.2 Schema
```sql
stretch_areas (slug PK, label, sort_order, svg_mask)
stretch_move_areas (move_id, area_slug, weight REAL)          -- primary 1.0, secondary 0.5
stretch_area_ratings (
  id PK, session_id, profile_id, area_slug, phase TEXT,        -- pre|post
  score INTEGER CHECK(score BETWEEN 1 AND 5), recorded_at, UNIQUE(session_id, area_slug, phase))
stretch_step_events (                                           -- raw event stream, append-only
  id PK, session_id, ord, ts_ms INTEGER, event TEXT,           -- start|pause|resume|skip|back|extend|flag_tight|flag_pain|end
  payload_json TEXT, client_id TEXT UNIQUE)
stretch_session_context (session_id PK, context TEXT, feel TEXT,
  hours_since_training REAL, last_training_kind TEXT,           -- derived at finish from gym/MT/swim
  fatigue_snapshot_json TEXT,                                   -- per-group load from fatigue.py at session start
  device TEXT, app_version TEXT)
ml_feature_snapshots (id PK, profile_id, entity TEXT, entity_id, feature_set TEXT,
  feature_version INTEGER, features_json TEXT, created_at)      -- generic, reusable beyond stretch
ml_consent (profile_id PK, collect INTEGER DEFAULT 1, export INTEGER DEFAULT 0, updated_at)
```
- **Append-only events** are the ground truth. `stretch_session_steps` stays as a derived convenience table, rebuilt from events on finish.
- **Every row is keyed by `profile_id`** and has a time-zone-safe `recorded_at` (UTC ISO plus the local training-day date).
- **Versioning**: `routine_snapshot_json` (exists already), `feature_version`, `app_version`, so labels stay interpretable after content edits.

### 16.3 Feature pipeline (`gymtracker/ml/`)
- `features.py`: pure functions → `stretch_session_v1` features: per-area pre/post delta, hold seconds per area (weighted by `stretch_move_areas`), skip / extend rates, pain-flag count, hours since training, fatigue load per group, day-of-week, rolling 7/28-day stretch minutes per area, gym volume per area over the last 48 h.
- Written to `ml_feature_snapshots` on session finish (idempotent per `(entity, entity_id, feature_set, feature_version)`).
- `backfill.py`: recomputes all snapshots for a feature version (CLI: `python -m gymtracker.ml.backfill --set stretch_session_v1`).

### 16.4 Export and analysis hooks
- `GET /admin/api/ml/export?set=stretch_session_v1&format=parquet|csv`. Admin only, respects `ml_consent.export`. Writes the file to `exports/` with a schema JSON alongside.
- A small Admin "Data" tab: rows collected per table, last snapshot time, consent toggles per profile, export buttons.
- **Labels prepared for future models**: (a) `post − pre` tightness delta per area (regression target), (b) skip/extend behaviour per step (hold-length preference), (c) next-day gym performance joins (by date) for later outcome studies.

### 16.5 Future model avenues (documented, not built)
1. **Hold-length personalisation**: predict a per-area multiplier from extend/skip history, surfaced as a suggestion in Preview ("Hips: Long recommended").
2. **Routine recommender**: pick a preset or custom routine from context, fatigue and tightness trends (contextual bandit, warm-started from § 7.2 rules).
3. **Tightness forecasting**: per-area tightness from training load, to prompt a recovery session.
4. **Anomaly flags**: repeated pain flags on one area, shown as a gentle "check this" note.
A model will **only** produce suggestions, shown with "why" text. It never auto-changes a routine.

### 16.6 Tests
Event-stream → derived steps round-trip. Feature determinism (same inputs → same JSON). Backfill idempotency. The export respects consent. Rating UI writes one row per area/phase.

### 16.7 Stage placement
Schema and capture ship in Stages A/D. `gymtracker/ml/` and the Admin Data tab ship as **Stage G**, after F.
