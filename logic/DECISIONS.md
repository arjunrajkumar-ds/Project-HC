# Decision log

Every rule in `logic/` traces back to a decision here. All of these were made on **3 Nov 2026**, while designing the 40-hour cycle with the wireframe at `docs/wireframes/train-phase-bar.html`. Add new decisions at the bottom, and supersede old ones rather than editing them in place.

Scope: **S** = shared (every program), **C** = `cycle` only.

## Session shape

| # | Scope | Decision | Why / note |
|---|---|---|---|
| D1 | C | A session runs **Warm-up → Fa Jin → T1 #1 + T1 #2 → supporting T2 → standing goals (bonus)**. | Matches how Arjun actually trains: a T2/T3 to warm up, Fa Jin, then the T1s. |
| D2 | C | Phases are assigned by **log order**, not by tier alone. A T2/T3 set logged before the first T1 set is a **warm-up**. | The old tier-only rule (`_stage_for`) ticked T1 as done after a warm-up T2. Replaying session #26 showed this. |
| D3 | C | Warm-up suggestions come from the **day's two T1 groups** (a T2/T3 to prime them). | Warm-ups prime the T1s. |
| D4 | C | **Both** T1 slots are required. The recommendations for them come from the 40-hour cycle. | Completing T1s is the engine's priority. |
| D5 | C | The cycle tracks **chest, back, legs, shoulders**: the four groups with T1 lifts. | |
| D6 | C | **Only T1 sets** reset a group's clock. | |
| D7 | C | The clock is **strict 40 hours** of wall time (not training days). | Accepted knowingly: at 2 T1s a session, staying "clean" needs a session at least every 20 h. **Superseded by D55 (48 h).** |
| D8 | C | **Fa Jin** is always part of the session but skippable: **one per T1**, priming that T1's muscle. | |
| D9 | S | The tracker **only reflects what's logged**. There's no Next button and no manual advancing. | |
| D10 | C | After the T1s, the picker shows **only supporting T2s from the day's groups**. Anything else needs a **search**. Any chest/back/legs T2/T3 logged after a T1 still counts as T2. | |
| D11 | C | A shoulders T2 on a shoulders-T1 day is a **supporting T2**. | |
| D12 | C | A supporting T2 is **required to Finish**. Any T2 counts. | |
| D13 | S | A phase is **done when it gets one rung pass** (the same test standing goals use). | Unifies completion. |
| D14 | C | **Standing goals**: a rung pass on **any T2/T3** in shoulders, arms or core. Shoulders is **covered by the shoulder T1** when shoulders is a T1 group. Standing goals never block Finish. | Function-by-function rows are dropped. They move to a future "Missions" feature. |
| D15 | S | Lead-in sets aren't logged and never count toward accumulation. | |
| D16 | S | A session with **no T1** is **active recovery**. It has its own counter and doesn't count toward the workouts target. | |
| D17 | S | Logged sets are **always shown in chronological order**. No view regroups them. | The old ∑ sheet grouped sets by muscle. |

## Set accumulation

| # | Scope | Decision | Why / note |
|---|---|---|---|
| D18 | S | **Every exercise has an accumulation schema** (by tier and tracking type). | |
| D19 | S | Rungs are ordered **by volume** (total reps), with ties going to fewer sets first. | Previously sets-first, so 3×5 (15) came before 4×3 (12). |
| D20 | S | Mastery = **5 passes** on a rung at a weight. | Already the case in code (`T = 5`). **T1 amended by D40.** |
| D21 | S | **Fa Jin has no ladder.** It's a set count, done at 2. | Fa Jin is a primer, not a progression lift. |

## UI

| # | Scope | Decision |
|---|---|---|
| D22 | C | The T1 cycle is drawn as **four clocks** (not the diamond). |
| D23 | S | The session tracker is **Twin Pillars**, with high-fidelity animation. It replaces the chevron bar. |
| D24 | S | Rung progress uses **tally marks** (4 vertical strokes + a horizontal strike for the 5th). No sun/moon icons. |
| D25 | S | The receipt puts each **T1's rung track inside its box at the top**. |
| D26 | S | No flavour names: missions and goals use **plain group names**. |
| D27 | S | The home week board gets a visual redesign. Active recovery has its own tile and counter. |
| D28 | S | Programs (`cycle`, `ppl`) are **user-switchable** and reuse the shared assets. |

## Closed 3 Nov 2026, 15:30

| # | Scope | Decision |
|---|---|---|
| D29 (O1) | S | **Time-tracked** exercises use **3–6 sets × 30 / 45 / 60 s** (12 rungs, volume order by total seconds). |
| D30 (O2) | S | **Active-recovery** sets count toward accumulation as working sets. They'll usually fill rungs at lighter weights. No clock resets, no goals. |
| D31 (O3) | S | When a weight is **mastered**, play the mastery animation and offer **+5 kg / +10 kg**. The choice becomes the exercise's next working weight. |
| D32 | S | **Rung suggestion on select:** opening an exercise shows its rung track at the working weight, with a suggested rung (and a stretch rung) that pre-fill the targets. |
| D33 (O4) | S | Back-dated sets keep `day 12:00:00` and are ordered by `id`. No change. **Superseded by D56 (2 PM + n s).** |
| D34 (O5) | S | Filing stays as is. Weighted Dips under chest *Fly* is intentional (biomechanically a fly). Functions only matter to the future Missions feature. |
| D36 | S | **One finish moment.** "Session complete" shows the stats, then every exercise's rung track replaying today's passes, with MASTERED tags and the +5 / +10 kg choice. The old recap sheet is only a fallback. |
| D37 | S | **Logging survives a dropped connection.** Each set is saved on the phone first and shown at once, then synced in order. A `client_id` makes retries idempotent, and `client_ts` keeps when the set was lifted, including across the 4 AM rollover. Finish waits until the queue is empty. |
| D38 | S | Warm-up sets never bank passes in **any** view, including the home accumulation panel (`get_weight_rep_day_groups`). |
| D39 | S | **T1 scheme tightened to 3–4 sets × 4–6 reps** (6 rungs: 3×4 3×5 4×4 3×6 4×5 4×6). History shows 5-set heavy days almost never happen (1 of 32) and reps mostly land at 5–6, so the old 5-set and 3-rep rungs were dead weight. Past passes re-derive from raw sets automatically. |
| D40 | S | **T1 mastery = 3 passes**; T2/T3 stay at 5. Each T1 lift comes round about every 3 weeks, so 5 passes per rung per weight took months. The tally draws T−1 strokes, then the strike. |
| D35 | S | Motion and aesthetics follow [shared/motion-and-aesthetics.md](shared/motion-and-aesthetics.md): a tiered reward ladder, gold only for earned progress, and rarer events get bigger moments. |

## Closed 3 Nov 2026, 19:37

| # | Scope | Decision |
|---|---|---|
| D41 | S | **T1 ramp-ups are warm-ups.** A light T1 set (under 90% of the lift's recent top weight, or over 6 reps below it) before real work that day is tagged `warm`: it fills no slot, resets no clock and banks no pass. A light set with nothing after it is a light day and counts. Receipt can flip any T1 set. See classification R3a. |
| D42 | S | **Stay on a T1 until it masters a rung.** The plan screen suggests the group's focus lift (most recently worked) until its last session masters a rung, then the least-recent other lift. |
| D43 | S | **Tiers re-sorted: compound or main lift = T1, barbell or dumbbell alike.** DB Bench, DB Incline, DB Shoulder Press and DB Row → T1; DB Lateral Raise (heavy) → T2; Cable Bicep Curl / Tricep Pushdown → arms. Lat Pulldown stays T3, BB Hip Thrust and Weighted Dips stay T1. `migrations/migrate_tier_resort.py` (backup + re-stamp). |

## Closed 3 Nov 2026, 20:04

| # | Scope | Decision |
|---|---|---|
| D44 (O6) | P | **Fatigue blend.** The recommendation ranks `min(hours/40, 3) × fresh²`. Close scores (within 0.15) go to whoever has waited longest, a round-robin that follows real history; this replaces the fixed chest → back → legs order sketched in the wireframe. The clock display stays strict. |
| D45 | S | **Load is effort-scaled and has a whole-body part.** Deposits scale 0.6–1.2× by reps in reserve, from each lift's recent e1RM. Heavy compounds add systemic load (48 h drain), which trims every group's freshness by up to 30%. |
| D46 | S | **Check-ins.** "How does it feel?" on a group: sore +15% / fresh −15% to its drain time, one per group per day, clamped to 0.5–2×. |
| D47 | S | **Recovery learns from performance.** At finish, each T1 lift's e1RM is compared with its last 3 sessions at a comparable weight (≥ 95% of their top weight). Under 93% while modelled ready → +5% drain; ≥ 98% while modelled loaded → −5%. Replaced, never stacked, on re-stamp. |
| D48 | S | **Spike flags.** A group's direct work in the last 7 days against its 4-week weekly average: ≥ 1.5× (or a return after a layoff) shows "↑ big week". Information only. |
| D49 | S | Fatigue lives in `logic/shared/fatigue.md`: shared by programs, so PPL reuses it. |

## 5 Nov 2026

| # | Scope | Decision |
|---|---|---|
| D50 | S | **Patchy-signal resilience.** The plan, Fa Jin skips and check-ins queue offline like sets and apply at once; queued sets fill the pillars; exercise history is kept on the phone and shown instantly; the icon font no longer blocks the first paint. See session-model § Logging when the connection drops. |
| D51 | P | **Plan skeleton (Concept A, Twin spines), hollow with no suggestions.** It replaces the start and plan screens: ① T1 group → ② T1 lift → ③ Fa Jin, each node opening only its own list. After Start the same skeleton is the session hub. The plan now stores the Fa Jin picked (`plan.fj`) and skips. |
| D52 | P | **Goal triangle** right of the Twin Pillars: SH / AR / CO corners, locked until both T1s pass, then glowing and tappable to pick a goal exercise. The **centre is the finish gate** and lights with an animation when T1 · T1 · T2 are met; the outline traces gold when all three goals are met. It replaces the gate chip and the standing-goals strip. |
| D53 | S | **Finished** on the exercise card closes it and returns to the hub. Nothing is ended. |
| D54 | S | **`/train` opens with no signal** via a service worker over https (ngrok). The kept page restores the newest saved state, or starts today empty if it is from an earlier day. |

## 7 Nov 2026

| # | Scope | Decision |
|---|---|---|
| D55 | C | **The cycle is 48 hours, and the hours are config, not the name.** `CYCLE_HOURS = 48` (supersedes **D7**'s 40). Four groups at 2 T1s a session now needs a session every **24 h** to keep every clock filling, instead of 20 — achievable, where 20 never was. The program key becomes the neutral `cycle` (`gymtracker/programs/cycle.py`, `logic/programs/cycle/`) so the next change to the number renames nothing; `programs.LEGACY_KEYS` keeps `'cycle_40h'` resolving for rows, cached pages and service-worker copies written before the rename, and `migrations/migrate_cycle_48h.py` re-stamps the 28 stored values. The home week board's coverage bands redraw for past weeks, since each T1 set now covers 48 h — a re-measurement, not rewritten history. |
| D56 | S | **Back-dated sets carry `day 14:00:00 + n seconds`**, n being the set's index in the session (supersedes **D33**, and closes its open item **O4**). 2 PM is a plausible session time, so the clock reads closer to the truth; noon was chosen only because it cannot misfile the day, and 14:00 − `ROLLOVER_HOUR` is still the same day. The `+ n` makes chronological order hold by construction rather than by `id` tie-break — D17 makes order part of the logic, so it should not rest on insertion luck. |
| D57 | S | **Past sessions are entered through a composer, not by navigating the date header.** A full-screen sheet where **the text is the document** and the receipt is a pure render of it: typing and the tap spine both produce lines in one buffer, so there are no merge rules. Tapping uses a **single** spine (① group → ② exercise → ③ sets × reps @ weight), not the twin T1 spine — the twin spine encodes a planning constraint for a session you are about to do, and `classify()` derives slots, phases and ramp-ups from the logged order anyway. The client posts **structured lines, not text**, to `/api/gym/session/backfill`, so the preview cannot drift from what is saved. The date header stays for amending a past day (one set, a phase flip, a correction). Cardio keeps the text grammar it will get later; the composer is lifts only. |
| D58a | S | **A back-fill can retroactively reclassify a later session, and that is intended.** Re-stamping re-runs D41 ramp detection, whose reference is the lift's heaviest recent set (`t1_refs`, last 3 days of that lift). Back-filling a session HEAVIER than one that followed it therefore turns the later day's T1 work into `warm` — losing it a clock reset and a rung pass. Observed while testing: a fictional 95 kg squat back-filled under a real 80 kg day flipped all three 80 kg sets to `warm`. On truthful data this is correct (80 after 95 really is a light day); it only bites when a back-fill is wrong, and the fix is to correct the back-fill. Worth knowing before wondering where a pass went. |
| D58b | S | **Open question on D41's "nothing after it" escape.** `ramp_ids()` treats a light T1 set as a ramp-up when EITHER a heavier set of the same lift OR *any* working set of another T1 lift follows it that day. So light squats followed by a heavy bench make the squats warm-ups — for a lift they did not prime. D41's wording ("a light set with nothing after it is a light day and counts") reads as being about the same lift. Not changed here; flagged for a decision. |
| D58 | S | **A back-fill re-stamps every later session.** `gym_recovery_events` (D47) is the one piece of persisted derived state: each event is computed from the fatigue model as it stood at that session, so inserting a session into the past makes every later event stale. `learn_from_session()` already replaces its own `(session_id, group)` row, so re-stamping is idempotent; at 28 sessions and 184 sets the whole pass is well under a second. |

## 12 Nov 2026

From the 10 Nov session (#29): BB OHP got 2 sets, then T2s and standing goals were hidden ("locked out"), and the pullups, logged with no warm-up, showed as warm-ups once OHP landed.

| # | Scope | Decision |
|---|---|---|
| D59 | S | **Every T1 set is a working set; D41 ramp-up detection is retired** (closes **D58b** and makes **D58a** moot). T1 lead-in sets aren't recorded; warm-ups are T2/T3 work before a T1. A T1 set is `warm` only when marked on the receipt. On 10 Nov D41 used a 20 kg reference from 14 Sep, so the 15 kg pullups became ramp-ups the moment another T1 (OHP) followed. The sets D41 had already stamped `warm` (6 sets, 29–30 Oct) are frozen as receipt overrides once, on first start-up (`gym_meta.d59_t1_warm_frozen`), so no past day changes. `ramp_ids()` stays as a pure function, unused. |
| D60 | P | **The day's goal is a T1 set in each of the two groups plus 3 sets of a supporting T2; passes are the bonus** (supersedes the pass-based gate of D13 for completion; passes still drive the rung tracks and the gold halo). A T1 slot is *done* with one set; the supporting T2 and each standing goal need `SUPPORT_SETS = 3` sets of one exercise. **Slots belong to the plan's groups**, not to the first lift logged, so logging T1 #2 first doesn't swap the rings; an unplanned group takes the first planned slot with no sets. The picker opens T2s and goals once both T1 groups have a set, and always ends with *All exercises*. Rings: the middle band grows hollow → outline (1) → filled (2) → *n* equal sections; the inner primer and outer gold pass halo run the other way; pillar 2 mirrors pillar 1. The triangle's centre is the supporting T2, filling from the light outer level to the solid innermost on the 3rd set, re-splitting for a 4th or 5th. Pillars re-render only when their state changes, which fixes the rings redrawing differently while clicking around. |
| D61 | P | **A guided flow with a second planning phase.** ✓ Finished closes a step (`plan.closed`: `pr1 pr2 t1a t1b t2 sh ar co`) and moves on: primer → T1 #1 → (primer 2) → T1 #2 → **plan ②** (the supporting T2 at the centre, required; SH / AR / CO corners, bonus; `plan.p2`) → T2 → planned goals → hub. Between steps the card folds into the ring it fed and the next one rises. Phase 2 opens when Finished has been tapped on both T1s. The ③ node is now the **primer**: a Fa Jin or a same-group T2/T3; a T2/T3 primer logged before its group's T1 is a warm-up (R4b), even after the other T1 has started. |

## 18 Nov 2026

| # | Scope | Decision |
|---|---|---|
| D62 | S | **Muay Thai gets its own screen behind the Cardio button** (`docs/PLAN-muay-thai-logger.md`). The Cardio sheet shows one **Muay Thai** door rather than listing drills flat. The screen has two areas, each a cardio function: **Conditioning** (`muay_thai`; drills logged inline, reps or kg × reps) and **Bagwork** (`muay_thai_bag`; **Freeflow** + a combo list). Each combo is a plain `time` exercise, so a round is one set with `duration_s`. Adding a combo means adding an exercise in the databank, no code. The round timer counts **down from 5:00** (length adjustable, remembered per device), cues at zero, then **counts up** as overtime until Stop. It logs the time actually worked (paused time excluded). It then opens a rest countdown (1:00 default) with *next round*: same combo or pick another. Everything stays `muscle_group = 'cardio'`, so phase, fatigue, session kind and cardio minutes are untouched. `3 Minute Bagwork` was renamed **Freeflow**, keeping its 2 logged rounds. |
| D63 | S | **The past-session composer takes cardio** (amends **D57**, which kept it lifts only). Machine cardio has its own line form, `Name - [Nx]DURATION [DIST m/km] [@ setting]`, where duration is `mm:ss` or `20min` (`20m` means metres), e.g. `Rowing - 2x2:00 500m @ 1:50` or `Treadmill - 30min @ incline 5`. Timed work also accepts minutes (`1 2 3 - 3x5:00`). In the tap spine, Cardio lists the machines with Muay Thai behind one button, as on `/train` (D62). The Muay Thai list is split into Conditioning and Bagwork; bagwork asks for rounds × minutes per round, and machines ask for sets × minutes plus distance and setting where the exercise takes them. `/api/gym/session/backfill` now writes `distance_m` and `setting` for cardio and loads them back. |

## 16 Dec 2026

The cockpit skin for `/train` (`docs/PLAN-cockpit-train.md`). It is a second skin over the same core (`templates/_train_core.html`), chosen per device by the `train_ui` cookie (`/train?ui=cockpit`, `/train?ui=classic`); nothing about classification, the outbox or the resume contract changes.

| # | Scope | Decision |
|---|---|---|
| D65 | P | **Supersets open in phase 2 only, as channels.** Phase 2 opens once Finished is tapped on both T1s (D61). Before that the deck shows the `+` strip locked, with the reason. Up to **4 channels**, each one exercise logger. Logging on a channel moves to the next channel that hasn't logged this round, with a **15 s** switch cue; when the last one logs, the round ends and rest runs for the **longest** `rest_s` among the channels. **No classification change**: sets stay chronological (D17) and take their phase exactly as if logged one after another. Finished on a channel closes its step (`t2 / sh / ar / co`), removes the channel and carries on to the next channel rather than the plan order; with one left it stays open on its own. Up next offers **Superset ▸** when the phase-2 plan has two or more open steps. A back-dated view never shows channels. |
| D66 | S | **Open channels are part of the resume state.** `train_resume_v1.ch = {ids, active, round, logged}`, per training day like the rest of the contract, so a refresh (or the phone killing the tab) comes back to the same channels, the same one active, and the round's ticks. |
| D67 | S | **The deck shows the mastery staircase for the lift you're on** (from the #5 Summit prototype). The rungs are rising steps (height by volume order); banked passes are ink strokes, today's are gold, a mastered step floods gold, the flag marks the highest rung passed, the one-away step breathes, and the steps the next set would bank are outlined (the clinch preview). **Gold = earned** still holds. The dashboard's sequencer (W-03) keeps the compact tally cells for the all-lifts view. The cockpit fetches every lift's track in one call, `GET /api/gym/tracks?ids=`, cached per day and refetched when a lift's set count changes. |
| D68 | S | **Back-dated stamps are the UTC instant of 2 PM local** (refines **D56**). Every stamp is stored in UTC and every reader treats it so — the cycle clock, fatigue, receipt times, `_training_day()`. The literal `day 14:00:00` was therefore read as 1 AM the next local day, so back-filled work looked ~11 h more recent (B79). In Melbourne the UTC instant is 03:00–04:00 on the same date, so the date prefix and the training day are unchanged; `+ n` seconds still orders the sets. A session back-filled before D68 keeps its order: new stamps never fall at or before its latest one. |

## 20 Dec 2026

Fatigue on Home and in the cockpit, check-ins that lapse, and per-exercise schemes (`docs/wireframes/fatigue-concepts/`, concepts 01 and 04).

| # | Scope | Decision |
|---|---|---|
| D69 | S | **A check-in shifts recovery for a while, then lapses, and is kept as a label** (replaces the permanent ±15% nudge of **D46**). Fresh / normal / sore, one per group per training day; tap again to change or clear it. Sore stretches the group's drain ×1.15 and fresh ×0.85 **from the moment it is made**, until the earliest of 72 h, the group's next working T1, or its next check-in. Normal opens no window but ends the one before it. The past is never redrawn and nothing compounds: `factors()` now reads performance events only. Each answer is stored in `gym_checkins` with the model's view the moment before it counted (load, freshness, ready-in, hours since direct work and since the T1, last session's volume and effort, acute, chronic, ratio, factor, drain time, model version). When the next working T1 for the group is stamped, its e1RM ratio is written back as `outcome_perf`. Old check-in events were copied in once as labels. `GET /api/gym/fatigue/checkins[?format=csv]` exports them. Asked on the Home recovery strips (tap a group's name) and in the T1 group picker. |
| D70 | S | **An exercise can pick its own rungs from the grid** (`engagement.schemes`, e.g. `["3×5","4×5","5×5"]`). With ≥ 3 valid cells it replaces the tier's slice wherever a ladder is read: the Train card and receipt, the cycle's supporting-T2 test (D64), the Home grid, the finish recap and the bank. Fewer than 3 cells, or the tier's own slice, means no override. Passes are always recounted from the raw sets, so removing a rung hides its passes and re-adding it brings them back; nothing is deleted. The two-set rule follows the exercise's ladder: its own two-set rung sets the bar, otherwise the D64 volume credit applies. The Home grid now runs the same pass rule as the Train card, which also gives it the D64 credit it lacked (B81). Edited in the bank: a thumbnail per row opens a sheet with the grid (toggle cells; banked passes at the working weight; the ladder in volume order; the new next target and mastery top; a warning when removed rungs hide passes). The bank's Reps min / max / Sets fields are gone, and a tier or tracking change says what it does to the ladder before Save. `GET/POST /api/gym/exercise/<id>/schemes`. |
| D71 | S | **Fatigue gets two views: Recovery strips on Home and the load radar in the cockpit.** Home, at the top of the gym section above This week: one strip per group from 4 days back to 2 ahead, solid for what happened, dashed for the drain if you rest, the ready line, a now line that moves while the page stays open, and one crosshair that reads every group at the hour under the finger. The cockpit's W-01 clocks become the radar: a load wedge per group (one cyan ramp), each cycle group's 48 h clock on the bezel, body load in the hub, #1 / #2 or REC on the labels, and a knob that looks ahead up to 48 h if you rest (drag, arrows, Home / End). A tap anywhere else opens the load sheet. |

## 22 Dec 2026

A pass over Home: what it says first, what it stops repeating, and four numbers it had wrong.

| # | Scope | Decision |
|---|---|---|
| D72 | P | **The gym streak counts sessions; the gym target is your own pace.** The streak read the legacy `sessions` table, whose last gym row is from August, and counted calendar days in a row, which a 48 h cycle never asks for (B98). It now counts **sessions** from the modern gym tables, in a run where no two sessions are more than 3 days apart (at most two rest days: a group trained on day 0 is due on day 2 and picked up on day 3 at the latest). The line under it says *No gap over 2 rest days*, or *Train today to keep it* on the last day that still keeps it. The Weekly summary's gym target was `workout_target`, a column default of 5 that no screen sets (B99). It is now the **average of the 4 full weeks before this one**, rounded, 2..7, shown as *your 2.8/wk pace*; with no history it falls back to `workout_target`. Note on the cycle: with 4 groups, 2 per session and a 48 h clock each, staying strictly on cycle means a session nearly every day, so the program alone gives no realistic weekly count. On a **Monday with nothing logged** the summary shows last week (dimmed, labelled with its dates) instead of rows of 0 %. Ladder-engine profiles keep the legacy streak. |
| D73 | P | **Home leads with the session and stops repeating itself.** *Today's session* tops the gym section: the plan's groups or the cycle's pick, each with its lift, *due · 52h* past the 48 h clock and *recovered* or *ready 4:59pm*, and one button into Train (*Resume · n sets in* while live, a short summary once finished). Recovery opens with a one-line summary and **folds its strips away when every group is ready** (*All recovered · legs 9 · all 4 due*); the check-in is **asked only of groups worked in the last 48 h** (*Legs, worked Sat. How do they feel?*), the bare *check in* under every name is gone, and a cycle group past 48 h is tagged *due*. An **empty food day** is one *Log breakfast* button (the meal for the time of day) plus chips for the others, not four empty sections; the empty donut and an empty Top contributors are left out. The calorie and protein bars now read **pace** (a tick where you'd expect to be by now on a linear 07:00–21:00 window, and *on pace* / *320 behind pace* / *180 ahead*; a past day reads *goal met* or *n short*) instead of the % a third time; carbs and fat stay visible on a phone. *Close to mastery* replaces the accumulation panel's spot: the five lifts with the fewest passes to go on the rung they are on at their current weight (pips for the passes, a strip for the ladder: gold mastered, cyan current); the full grid folds behind *All ladders*. The last-session line reads *Yesterday · Chest × Shoulders · 6 sets* (B100). The header weight shows the last weigh-in as the placeholder, a sparkline of the last 14 days, and the change against one at least 7 days older, hidden once either end is stale. |
| D74 | S | **Muay Thai bagwork is Muay Thai everywhere** (B101). The server knew only `muay_thai`, so a bagwork day (`muay_thai_bag`, D62) was a gym day on the week board, and would have fed the streak and pace. `gym_bank.MT_FUNCTIONS` holds both. A session of only Muay Thai rows shows as *Muay Thai · n rounds*. The Home entrance now plays once per training day (04:00 rollover, `localStorage['hu-seen']`), shorter (260–320 ms) and smaller; later opens show the page at once. Small text on Home is ≥ 10 px and uses `--muted` (≈ 6:1) where it used `--dim` / `--dimmer` (1.9–4.2:1). |
| D75 | S | **A Muay Thai practice survives a reload** (B103), and **combos named in the app's style are read** (B102). iOS reloads a backgrounded tab, which threw away the plan, the round and the lines to rate. `/train/muay-thai` now saves the live state to `localStorage['mt_yant_live']` on every phase change, call and pause, and every ~2 s. On load it offers **resume / end & rate / leave it**. Resume comes back **paused at the saved second**: time while the page was dead isn't logged, because there's no way to know whether you kept training. Halves already inked stay in the outbox. The lines waiting to be rated are saved too, and cleared on Seal. The save expires after 12 h. The shorthand parser now splits on `·`, reads every strike's own name and short label (`R kick`, `Lead roundhouse`), and matches aliases of up to three words (`rear low kick`), so every generated name parses back. A combo whose name still can't be read is listed on the yant with a pointer to the databank, not silently dropped. Quick Dial (`/train/muay-thai/quick`) doesn't resume yet. |
