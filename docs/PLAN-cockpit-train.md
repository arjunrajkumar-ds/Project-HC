# Plan: Cockpit, the new /train (concept 01 + Summit staircase)

**Status:** scoped, awaiting go-ahead · **Date:** 16 Dec 2026 · **Source:**
`docs/wireframes/logging-concepts/01-cockpit.html` (layout, widgets, deck, channel strips) +
`05-summit.html` `stairSVG()` (mastery ladder) · **Scope:** `/train` template, CSS and JS, two
small server additions, `sw.js`, `logic/` (D65–D67)

---

## 0. What "fully" means

The prototype runs on a simulator (`engine.js`). The real `/train` already has the hard parts, and
they must survive unchanged:

| Keep as is (proven) | Where |
|---|---|
| Offline outbox: localStorage first, idempotent `client_id`, `client_ts`, ordered flush, two-tab merge (D37, D50) | `train.html` `ob*` |
| Classification, slots, gate, goals, guided flow and `plan.closed` (D59–D61) | `programs/cycle.py`, `train_cycle.js` `flowSteps / cyFinished / cyTransition` |
| Rung tracks, clinch preview, mastery bloom, +5 / +10 kg (D31, D32) | `/prefill`, `cyCardTrack / cyClinchLabel / cyMasteryBloom / cyNextWeight` |
| Rest countdown, timed sets, cardio, Muay Thai screen (D62), back-dating, receipt, Dusk finish (D36) | `train.html`, `train_cycle.js` |
| Kept copy for offline open (D54) | `sw.js` |

So this is a **new presentation layer over the existing core**, not a rewrite of the logic. Nothing
in `cycle.py` or `accumulation.py` changes, except where §6 adds a read endpoint.

## 1. Rollout: a parallel template behind a switch

- New `templates/train_cockpit.html` + `static/css/train_cockpit.css` + `static/js/train_cockpit.js`.
- `/train` renders the cockpit when cookie `train_ui=cockpit` is set. `/train?ui=cockpit` sets the
  cookie and `?ui=classic` clears it. Same URL, so `sw.js` keeps one kept copy, whichever UI is on.
- The classic page stays the default until the parity checklist (§8) passes on the phone, then the
  switch flips and classic is kept for one release as the fallback.
- **Shared core extraction (P1)**: move the non-UI script of `train.html` into
  `templates/_train_core.html`, included by both templates. It covers the data constants, `api*`,
  `ob*`, `logSet / removeSet / editSet`, prefill cache, rest, date and back-dating, `resyncLive`,
  `onReturn` and `finishSession`. It's a pure move with no behaviour change, verified by the existing
  tests plus a manual session on classic before any cockpit code lands.

## 2. Screen map (prototype → real data)

| Prototype widget | Real source | Reuse |
|---|---|---|
| **Header**: day, `Legs × Shoulders`, live set count | `LIVE.program.groups`, `LIVE.sets` | `renderDateHeader` (back-dating stays) |
| **W-01 cycle clocks**: 4 arc gauges, 48 h, overdue notches, #1 / #2 badges | `LIVE.program.clock.hours`, `.rank`, `CYCLE_HOURS` | `cyClock` maths; tap opens the existing load sheet (`cyOpenLoad`) |
| **W-02 skeleton**: pillar gauges + attitude-indicator triangle | `LIVE.program.slots / fajin / t2 / goals / gate / flow` | `ring()` + `goalTriangle()` geometry and their diff/animation rules (D60), re-skinned. Primer chips, skip and tap handlers unchanged (`cyOpenSlot / cyOpenFj / cySkipFj / cyGoalOpen / cyTriCentre`) |
| **Up next ▸** | `nextStep()` from the D61 flow | `cyStartWith`, `cyHub` |
| **Plan skeleton** (no plan yet) | `planView()` sheet | Re-skinned only (D51 rules untouched) |
| **W-03 accumulation sequencer**: rows = planned + logged lifts, columns = rungs, LED tally cells | Track per row (§6 batch endpoint), live passes via `cyCardTrack` | `tally()` cell rendering, cascade + embers |
| **W-04 recorder tape**: today's ticks → past sessions | `LIVE.sets` (chronological, D17) + `recent_sessions` (§6) | New |
| **W-05 pattern bus**: segment per `gym_functions` pattern, lit by recency, today glowing | `COVERAGE[g].functions[].days_since` + today's `LIVE.sets` | New; no server change |
| **Deck (logger)**: bottom drawer, steppers, Log + CLINCHES, Finished, rest ring | `CURRENT`, `PREFILL`, `logSet`, `cyFinished` | `renderInputs / logButton / renderSetTable` logic, new markup |
| **Deck ladder** | the open lift's track | **Summit staircase** (§4) replaces the tally row inside the deck |
| **Channel strips (supersets)** | new tab model (§3) | New |
| **Finish ceremony + receipt** | `openSummary / renderSummary / finishSession`, `cyDusk` | Re-skinned; Dusk sequence kept (D36) |
| Muay Thai, cardio, timed, plates, past composer | existing sheets | Re-skinned to cockpit tokens. Flows unchanged |

## 3. Supersets (proposed D65, D66)

- **D65: Supersets open in phase 2 only.** Phase 2 starts once Finished has been tapped on both T1s
  (`flow.phase2`, D61). Before that the `+ CH` strip is visible, locked, and says why.
- Up to **4 channels**. Each channel is one exercise logger, with its own set count and mini ladder.
  Logging on a channel moves to the next channel. A **round** ends when the last channel logs. Rest
  runs between rounds (the longest rest among the channels' tiers), with a 15 s switch cue
  mid-round.
- **No classification change.** Sets stay strictly chronological (D17), and the phase comes from
  the group and log order as today: interleaved T2 and goal sets classify exactly as if logged one
  after another. Finished on a channel closes that channel's step (`t2 / sh / ar / co`) and removes
  the channel.
- **D66: The open channels are part of the resumable state** (§5). They're stored per training day,
  so a refresh comes back to the same channels with the same one active.
- Phase-2 plan (`plan.p2`) pre-fills the channels: the planned T2 plus the planned goals. One tap,
  "Superset the plan", opens them all.

## 4. Mastery ladder (from Summit, D67: the deck shows the staircase)

- Port `stairSVG()`: rungs in volume order as rising steps (height ∝ sets × reps). Banked passes are
  ticks, today's passes draw in gold with the 120 ms cascade, and mastered steps flood gold with the
  strike. A flag marks *you are here*. SUG and STR mark the suggested and stretch rungs (D32), the
  one-away step breathes, and the weight chip sits left with the next-weight chip right (lit when the
  weight is mastered).
- The clinch preview pulses the steps that the next set would bank (`cyClinchLabel` data).
- The colour rule stays: **gold = earned** (the prototype's volt accent belongs to Summit only).
- The dashboard sequencer (W-03) keeps the compact tally cells, for an all-lifts overview. The
  staircase is for the one lift you're on.

## 5. Resume contract (fixes from tonight's review, needed by both UIs)

Shipped first (P0), on classic, because they protect the session you are logging today:

| # | Fix | Why |
|---|---|---|
| R1 | `/train` passes `actual_today=training_today()` (not `date.today()`) | From midnight to the 4 AM rollover, page and server disagree on the day. Sets queued before midnight are hidden after a refresh until they sync, and every set after midnight triggers an extra full resync. An offline reopen shows an **empty** session (the snapshot is tagged with the calendar day, the service worker's kept copy with the training day). The cycle flow itself is fine: `plan.closed` comes from the server. |
| R2 | Persist the timed-set stopwatch (`durT0`, mode, target, exercise) per day | A refresh during a Plank or Dead Hang loses the running timer, so the set never gets logged. |
| R3 | Remember the open exercise (and in cockpit, the channels) per day, even before its first set | Today a refresh goes back to the last *logged* exercise, or the hub. |
| R4 | Keep unlogged stepper values per exercise for the day | A typed weight or reps value is lost on refresh. |
| R5 | Pick the card to reopen **after** `obMerge()` | An offline refresh reopens the previous exercise when the newest sets are still queued. |
| R6 | Rest countdown, Muay Thai round (and cockpit channels) → `localStorage` keyed by training day (today: `sessionStorage`) | Survives Safari evicting the tab or a home-screen relaunch, not just a reload. Sets and plan are already safe (outbox + server). |

## 6. Server additions (small, read-only)

- `GET /api/gym/tracks?ids=1,2,3`: batch of `exercise_track()` for the sequencer rows (one request
  on gym Wi-Fi instead of 7), stored in the existing prefill cache (`pfPut`) so it works offline.
- `recent_sessions` in the `/train` template context: the last 14 sessions (id, day, kind, T1 pair,
  sets, minutes, volume, blocks), the same shape as the prototype's `GYM_DATA.sessions`.
- `sw.js`: add the three cockpit files to `STATIC_PRECACHE` and bump `V` to `gt-train-v2`, so the
  first online open after release refreshes the kept copy.

## 7. Phases

| Phase | Deliverable | Touches | Done when |
|---|---|---|---|
| **P0** | Resume fixes R1–R6 on classic | `app.py` (1 line), `train.html` | tests pass; refresh, offline refresh and midnight-crossing checks pass on the phone |
| **P1** | Shared core extracted to `_train_core.html` | `train.html` | no diff in behaviour; one full real session on classic |
| **P2** | Cockpit shell behind the switch: header, W-01, W-02 hero, up next, plan skeleton, deck with steppers, Log, clinch, Finished, rest, staircase | new template, css, js; `/train` switch | a full session loggable in cockpit; offline outbox works |
| **P3** | W-03 sequencer, W-04 tape, W-05 pattern bus, `/api/gym/tracks`, `recent_sessions` | + `app.py`, `gym_bank.py` | widgets show real data; tests for both endpoints |
| **P4** | Supersets: channel strips, phase-2 gate, auto-advance, round rest, persistence (R3 / R6) | cockpit js | a 3-channel superset round-trips through refresh |
| **P5** | Ceremony + receipt re-skin, Muay Thai, cardio, timed, plates, past-composer skins, SW v2, `logic/` D65–D67 + ui-components | all of the above | parity checklist (§8) passes on iPhone, then the default flips |

## 8. Parity checklist (before the default flips)

Plan from empty · primer + skip · both T1s · Finished advances the flow · phase-2 plan · superset
of 3 · goal corners · early finish (second tap) · active-recovery finish · back-dated edit · timed
set · cardio + Muay Thai round · undo / delete / phase flip on the receipt · mastery + next weight ·
airplane-mode logging + reload + reconnect · two tabs · reduced motion · refresh at every step.

## 9. Risks

- **The live-session rule.** The dev server runs with the Flask reloader, so any `.py` edit
  restarts it. Work happens only when no session is open, or on a copied DB with a second
  instance (`GYMTRACKER_DB=…`, another port).
- **`train.html` is 2,973 lines with uncommitted changes.** Commit the current state before P1,
  so the extraction diff is reviewable.
- **Two UIs drifting.** The core is shared (P1) and the switch is temporary: classic is removed
  one release after the flip.
- **The iPhone frame budget.** The dashboard is dense. Gauges are SVG, animations are compositor-only,
  and the ember canvas stays capped at 120 particles (motion § 7).

## 10. Decisions taken by default (say if any is wrong)

1. Parallel template + cookie switch, not an in-place replacement.
2. Staircase in the deck, tally sequencer on the dashboard.
3. Supersets: up to 4 channels, rest after the round, 15 s switch cue mid-round.
4. P0 (resume fixes) ships first, after tonight's session, as its own change.
