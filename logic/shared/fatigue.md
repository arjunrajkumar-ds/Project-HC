# Fatigue (shared)

How much work each muscle group is still carrying. Programs read it. The `cycle` program uses it to rank groups. PPL can reuse it as is. Code: `gymtracker/fatigue.py`. It reads only `gym_progression`. The legacy engine (`database.get_fatigue_state`) reads tables that have been empty since July and is left alone.

## 1 · Load (0–100 per group)

Groups: chest, back, legs, shoulders, arms, core.

Every set deposits into its group, then **drains linearly** over the group's recovery time.

```
deposit = BASE[tier] × sets × effort × (0.4 if warm-up)
BASE    = T1 22 · T2 15 · T3 11 · Fa Jin 4 (Fa Jin: no effort scaling)
drain   = legs 72 h · back 72 h · chest 60 h · shoulders 48 h · arms 36 h · core 36 h   (100 → 0)
ready   = load ≤ 35          loaded = load > 60          cap 100
```

**Spill.** Compounds also load their helpers, using shares from the old engine's map:

| Group · function | Spills into |
|---|---|
| chest · press | arms 0.5, shoulders 0.4 |
| chest · fly | arms 0.5, shoulders 0.3 |
| back · upper | arms 0.4 |
| back · posterior | legs 0.5, core 0.4 |
| legs · compound | core 0.3 |
| legs · hamstring | back 0.3 |
| legs · glutes | core 0.3 |
| shoulders · press | arms 0.5, core 0.2 |

### Effort: how close to failure (D45)

A set near failure fatigues more than the same set with reps to spare. Each lift's recent best e1RM comes from Epley (`w × (1 + r/30)`, sets of ≤ 12 reps, the 90 days before that day). From it:

```
max reps at w   = 30 × (e1RM / w − 1)
reps in reserve = max(0, max reps − reps done)
effort          = clamp(1.2 − 0.1 × RIR, 0.6, 1.2)      → 1.0 at ~2 in reserve, 1.2 at failure
```

No e1RM yet, bodyweight or timed: effort is 1.0.

## 2 · Systemic load (D45)

Heavy compounds tire the whole body, not just the muscle.

- **Sources.**
  - Each working T1 set adds `7 × effort`, and `× 1.4` for squat, hinge and row patterns (`back · posterior`, `legs · compound / hamstring`).
  - Each T2 set adds `2.5 × effort`.
  - Warm-ups count at 40%.
- **Drain:** 48 h.
- **Effect:** it trims every group's freshness:

```
fresh = (1 − load / 100) × (1 − 0.3 × systemic / 100)
```

## 3 · Learned recovery time (D46, D47)

Each group's drain time is multiplied by a learned factor, clamped to 0.5–2×. The factor is the product of nudges stored in `gym_recovery_events`:

| Source | Nudge | Rule |
|---|---|---|
| Performance (at finish) | **+5%** / **−5%** | For each T1 lift, today's best e1RM is compared with its best over its last 3 sessions. This only counts if today's top weight is at least 95% of those sessions' top weight, so a planned light day teaches nothing. **+5%** if the group was ready (≤ 35) at the session's first set and you came in under 93%. **−5%** if it was still loaded and you hit ≥ 98%. One event per session and group, replaced (never stacked) if the session is re-stamped. |

Check-ins no longer nudge the factor (D69, below). Events of the old `checkin` kind are ignored.

## 3b · Check-ins (D69)

**Fresh / normal / sore**, one per group per training day; tap again to change it or clear it.

| Answer | Effect |
|---|---|
| sore | the group drains **15% slower** (`k = 1.15`) |
| fresh | the group drains **15% faster** (`k = 0.85`) |
| normal | no change; it says the model was right, and ends an earlier window |

- The window starts **when you answer** and ends at the earliest of **72 h**, the group's **next working T1**, or its **next check-in**. Warm-ups and T2/T3 work don't end it.
- Load already shed is never redrawn: inside the window the drain runs at `100 / (rec_h × k)` per hour, outside it at `100 / rec_h`. Ready times stretch or shrink to match. Nothing compounds.
- **Data for learning.** Each answer is a row in `gym_checkins` with the model's view the moment before it counted: `model_load`, `model_fresh`, `ready_in_h`, `systemic`, `hours_since_direct`, `hours_since_t1`, `last_volume`, `last_effort`, `acute`, `chronic`, `ratio`, `factor`, `recovery_h`, `model_version` (plus empty `sleep` and `note`). When the group's next working T1 is stamped, its e1RM ratio against the last 3 sessions goes into `outcome_perf` (and `outcome_session`), for every check-in since the previous T1 (14 days at most). Re-stamping gives the same labels.
- `GET /api/gym/fatigue/checkins` lists them; `?format=csv` downloads them.

## 4 · Acute : chronic (D48)

This counts the group's **own** work only; spill would flag arms and core every heavy week.

```
acute   = deposits in the last 7 days
chronic = deposits in the last 28 days ÷ 4
spike   = acute ≥ 60 and (ratio ≥ 1.5, or chronic < 20 — a return after a layoff)
```

A spike shows as "↑ 3.3× week" on the tile and in the load sheet. It's information only: it doesn't change the ranking.

## 5 · How the `cycle` program uses it (D44)

```
overdue = min(hours since T1 ÷ 48, 3)            (never trained = 3; 48 = CYCLE_HOURS, D55)
score   = overdue × fresh²
rank    = by score; scores within 0.15 go to whoever has waited longest (round robin)
```

The clock itself is unchanged: strict, `CYCLE_HOURS` (48 h since D55), reset only by working T1 sets. Nothing is blocked; a loaded group can still be picked.

## 6 · Screens

| Where | What |
|---|---|
| Start screen | Each clock quadrant gets a **load wedge** from the centre, and a dashed ring marks ready. The centre counts groups that are **due and ready**; a thin violet arc around it is systemic load. Tiles show a load bar, "ready Thu 09:10", a spike tag and the **how does it feel?** check-in. A line says whether clock and load agree, and if not, why the pick changed. Arms and core sit underneath, since they're standing goals. |
| Home · Recovery (D71, D73) | In the gym section under Today's session, above This week. A one-line summary heads it (*All recovered · legs 9 · all 4 due*, or *2 recovering · legs ready 4:59pm*) and folds the strips away when every group is ready; tap it to show them. Groups worked in the last 48 h get a prompt with the three chips (*Legs, worked Sat. How do they feel?*). One strip per group from 4 days back to 2 ahead: solid for what happened, dashed for the drain if you rest, the ready line and a now line. One crosshair reads every group at the hour under the finger. Each row ends with Ready or the ready time and the load (with ±15% while a check-in counts); under the name, the check-in if any and *due* past the 48 h clock. Tap a group's name for fresh / normal / sore. |
| Cockpit · load radar (W-01, D71) | A load wedge per group, each cycle group's 48 h clock on the bezel, body load in the hub, #1 / #2 or REC on the labels. The knob looks ahead up to 48 h if you rest (drag, arrows, Home / End); a tap anywhere else opens the load sheet. |
| T1 group picker | Each group row: load line and fresh / normal / sore. A chip saves the check-in without picking the group. |
| Load sheet (tap the clock centre) | Per group plus body, from 4 days back to 2 days ahead in 2 h steps: solid for what happened, dashed for the drain if you rest. **Gold** marks stretches that are due and ready, red ones due but still loaded, and ▼ marks a T1 set. Below that: the ranking table (since T1, overdue, fresh², score, clock rank), big-week notes and learned recovery times. |
| Receipt | **Load this session**: one bar per group showing what was carried in and what was added, plus body. |
| Finish (Dusk) | **Ready again**: each still-loaded group with the time it's ready. |

API:
- `program.fatigue` comes with every live state.
- `GET /api/gym/fatigue/series` feeds the sheet.
- `overview()` gives each group's `now` plus `since_h` (hours since its own last work, None outside the window) and `due` (cycle groups past 48 h; None for arms and core) (D73).
- `POST /api/gym/fatigue/checkin {group, feel, view?}`: feel is `fresh`, `normal`, `sore` or null to clear. With `view: "home"` it answers with the recovery overview the Home strips draw; otherwise with the live Train state.
- `GET /api/gym/fatigue/checkins[?format=csv]`: the check-ins with their snapshots and outcomes.

## 7 · Considered, not built

- **Exponential decay** (fast early, slow late) instead of linear. Linear was approved and is easier to read off the sheet. Swap `_level()` if the learned factors keep drifting one way.
- **Sleep / HRV / bodyweight trend** as a readiness input. There's no data source yet; an Apple Health connector would be the way in.
- **Deload suggestion** after 3+ weeks of rising acute load. Spike flags cover the risky case for now.
- **Junk-volume warning**: sets past the rung you're chasing that only add load. It needs the set-accumulation suggestion to know your aim first.
