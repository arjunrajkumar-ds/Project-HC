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
| Check-in (start screen) | sore **+15%** / fresh **−15%** | One per group per training day; tap again to change it or clear it. |
| Performance (at finish) | **+5%** / **−5%** | For each T1 lift, today's best e1RM is compared with its best over its last 3 sessions. This only counts if today's top weight is at least 95% of those sessions' top weight, so a planned light day teaches nothing. **+5%** if the group was ready (≤ 35) at the session's first set and you came in under 93%. **−5%** if it was still loaded and you hit ≥ 98%. One event per session and group, replaced (never stacked) if the session is re-stamped. |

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
| Load sheet (tap the clock centre) | Per group plus body, from 4 days back to 2 days ahead in 2 h steps: solid for what happened, dashed for the drain if you rest. **Gold** marks stretches that are due and ready, red ones due but still loaded, and ▼ marks a T1 set. Below that: the ranking table (since T1, overdue, fresh², score, clock rank), big-week notes and learned recovery times. |
| Receipt | **Load this session**: one bar per group showing what was carried in and what was added, plus body. |
| Finish (Dusk) | **Ready again**: each still-loaded group with the time it's ready. |

API:
- `program.fatigue` comes with every live state.
- `GET /api/gym/fatigue/series` feeds the sheet.
- `POST /api/gym/fatigue/checkin {group, feel}`.

## 7 · Considered, not built

- **Exponential decay** (fast early, slow late) instead of linear. Linear was approved and is easier to read off the sheet. Swap `_level()` if the learned factors keep drifting one way.
- **Sleep / HRV / bodyweight trend** as a readiness input. There's no data source yet; an Apple Health connector would be the way in.
- **Deload suggestion** after 3+ weeks of rising acute load. Spike flags cover the risky case for now.
- **Junk-volume warning**: sets past the rung you're chasing that only add load. It needs the set-accumulation suggestion to know your aim first.
