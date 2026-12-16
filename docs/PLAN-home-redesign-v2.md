# PLAN — Home redesign v2 (all profiles)

Date: 2026-11-23 · Scope: `templates/home.html` + home partials + home route ctx.
Reference: PeakPlate screenshot. Use it for **components only, not layout**.
Applies to every profile (one shared `home.html` shell), not just Arjun.

---

## 1. Audit — what's on the page today

| # | Current block | Source | Verdict |
|---|---|---|---|
| 1 | Header: date eyebrow, ‹ Today ›, dev "switch" link, mini-weight form, help btn | home.html | **Keep, tidy.** Weight input stays, but only in the header. |
| 2 | Daily rings: cal · protein · workouts-this-week | `_daily_rings.html` | **Rework** into two big radials (cal, protein). Drop the workouts ring; "This week" covers it. |
| 3 | Week board: 7-day tiles + streak chip + 3 stat tiles (cal wk / protein wk / streak) | `_week_board.html` | **Split.** Day grid becomes "This week". 3 stat tiles are **deleted**. Streak chip → folded into Weekly summary. |
| 4 | Today's food ledger: Day-fill panel (ring + protein bar + segmented bar + legend) + 4 meal columns | `_day_fill.html` (44 KB) + `#fl-grid` | **Keep the meal ledger and logging. Strip Day-fill** — its ring and protein bar duplicate #2. Its segmented bar becomes the source for "Calories over the day". |
| 5 | Weekly food goals (quest log) | `_goals_panel.html` | **Keep.** It maps to "Weekly Food Goal" in the reference. Restyle as a compact card. |
| 6 | Nicotine counter | `panels/_nicotine_counter.html` | **Keep, restyle** as a "Daily habit" stepper card (− N +, target, bar). Profile-gated as now. |
| 7 | Last session card | `_last_session.html` | **Fold** into "This week" (tap a day → last session). Remove as a standalone card. |
| 8 | Weight over time chart | `_weight_chart.html` | **Delete from home.** Lives on Progress/analytics. |
| 9 | Define-food + food-card dialogs | home.html | **Keep unchanged** (logging depends on them). |

Net: 8 visible blocks → 7 purposeful cards, with no duplicated cal/protein visual.

## 2. From the screenshot — take / skip

**Take:** paired radials with "remaining" + linear % bar; week grid with per-row activity icons and status dots (hit / partial / missed / rest / upcoming) plus legend; weekly summary rows (`done / planned` + bar + %); meal cards with item list and "+ Add food"; calories-over-the-day bar chart with dashed goal line; top contributors ranked bars with a Today/Week toggle; quick-log chips (recent foods).

**Skip:** sidebar nav (we have our own nav), quotes, search box in header, notification bell, Insights panel (v2 maybe — see §7), greeting copy.

## 3. Target page (order = mobile stack; desktop grid in §4)

1. **Header** — date nav, weight chip, help. Remove dev "switch" from production (keep behind `debug`).
2. **Today radials** (`_today_radials.html`, new; replaces `_daily_rings.html`)
   - Two cards side by side, always (even on mobile — 2 cols).
   - Each: SVG ring, centre = value / goal, side = "N remaining", thin % bar.
   - Over goal: ring caps at 100%, overflow arc + "+N over" in `--red` (cal) / `--green` (protein — over is good).
   - kcal/kJ respects the existing Day-fill cog setting; the cog moves onto the calorie card.
3. **Quick log** (chips) — recent/frequent foods, one tap → logs to the current meal by time of day. Reuses `fl-recents` data. Optional in v1; cheap win.
4. **Today's meals** — existing `#fl-grid` ledger, kept as-is functionally. Visual: 4 meal cards with tick state (empty / logged), per-item kcal, "+ Add food". Keep meal palette tokens.
5. **Calories over the day** (`_cal_over_day.html`, new) — 4 bars (B/L/D/S) in meal colours, dashed goal line, value labels. Cumulative toggle (step line) as stretch. Data = per-meal totals already computed for the Day-fill segmented bar.
6. **Top calorie contributors** (`_top_contributors.html`, new) — top 5 foods, bar + % of total, toggle **Today / This week**.
7. **This week** (`_this_week.html`, from `_week_board.html` day grid)
   - Mon–Sun columns, ‹ › week nav, "This week" reset.
   - Rows: workout (engine-aware icon: gym/MT/swim/pilates/cardio), calories, protein, + habit row if profile has one.
   - Status per cell: hit · partial/over · missed · rest · upcoming. Legend once.
   - Tap a day → jumps to `/?date=` (and shows last session if it was a training day).
8. **Weekly summary** (`_weekly_summary.html`, new) — rows `done / planned` + bar + %:
   Training (per type from engine plan), Calories within target (days), Protein hit (days), Food goals (sum of goal servings), Streak (one line, no tile). "Edit plan" → goals/profile.
9. **Weekly food goals** — `_goals_panel.html`, compacted (one goal per row, `8 / 12`, remaining).
10. **Daily habit** — nicotine counter restyled (stepper), only where enabled.

## 4. Layout

- Mobile (≤600px): single column in §3 order. Radials stay 2-up.
- Tablet/desktop (≥900px): 12-col grid
  - Row A: Cal radial (4) · Protein radial (4) · Quick log (4)
  - Row B: Today's meals (8) · Calories over the day (4)
  - Row C: This week (8) · Weekly summary (4)
  - Row D: Top contributors (4) · Food goals (4) · Habit (4)
- Rationale: today's actions first; week context second. Differs from the reference on purpose (reference puts week above meals).

## 5. Data / route changes (`gymtracker/app.py` home route ctx)

| Key | Status | Shape |
|---|---|---|
| `macro` | exists | `{cal, cal_goal, prot, prot_goal}` |
| `meal_totals` | derive (Day-fill already computes in JS) — move to server | `{breakfast, lunch, dinner, snack}` kcal |
| `top_foods_today` / `top_foods_week` | **new** query | `[{name, kcal, pct}]` top 5 |
| `week_grid` | rework `week_days` | 7 × `{date, is_today, is_future, rows: {train, cal, prot, habit?: status}}` status ∈ hit/partial/missed/rest/upcoming |
| `weekly_summary` | **new**, replaces `adherence` + `streak` | `[{key, label, done, planned}]` + `streak_days` |
| `weekly_goals` | exists | unchanged |
| `weight_series` | **remove from home ctx** | — |
| `last_session` | keep, used by This-week day tap | unchanged |

Status rules (define once in a helper, `home_status.py`):
- cal: hit = within ±10% of goal; partial = over/under 10–25%; missed = >25% off or nothing logged on a past day.
- prot: hit ≥ 100%; partial 70–99%; missed < 70%.
- train: hit = planned session done; rest = no session planned; missed = planned, past, not done.
- future days = upcoming. Thresholds in config, not template.

Training "planned" comes from the engine (scheme cycle / ladder). Ladder profiles get a generic "Workouts" row.

Live updates: `flRender` / `dayFillUpdate()` currently repaint Day-fill. Replace with one `homeUpdate(payload)` that repaints radials, calories-over-day and top contributors after each log/delete. Logging endpoint returns the new totals (avoid a reload).

## 6. Removals / cleanup

- Delete from home: `_weight_chart.html` include, 3 stat tiles + streak chip markup in `_week_board.html`, workouts ring, Day-fill ring + protein bar.
- Retire `_daily_rings.html`, `_macro_bar.html` (check other pages first — grep includes), `_week_strip.html` if unused.
- `_day_fill.html` (44 KB): keep only the settings cog + segmented-bar logic that is reused; the rest goes. Biggest single source of scaffolding.
- Move home's ~600 lines of inline CSS into `static/css/home.css`.
- Back up to `backups/pre-home-v2-20261123/` before touching (matches existing pattern).

## 7. Phasing

1. **P1 — Server data**: status helper, `weekly_summary`, `top_foods_*`, `meal_totals`, tests (`tests/test_home_status.py`).
2. **P2 — Radials + calories over day + top contributors**; strip Day-fill duplication; `homeUpdate()`.
3. **P3 — This week + Weekly summary**; delete stat tiles, weight chart, last-session card.
4. **P4 — Meals/goals/habit restyle, Quick log chips, CSS extraction, grid layout.**
5. **P5 (optional)** — Insights strip: 1–2 auto lines ("over target 2 days", "1 gym session left"), derived from `week_grid`. No new data.

Each phase ships independently and keeps every profile working.

## 8. Decisions (locked 2026-11-23)

1. Calorie "hit" = within ±10% of goal (partial 10–25%, missed >25%).
2. Quick log chips: **deferred** — not in v1 (moves to P5).
3. Top contributors defaults to **This week**; toggle to Today.
4. Habit row in This-week grid: **not in v1** — habit stays in its own card.
