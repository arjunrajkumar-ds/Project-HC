# Classification (`cycle`)

Turns the day's **ordered** set list into one phase tag per set. It replaces `_stage_for()` in `gym_bank.py` and the client-side `stageState()` in `train.html`. It's recomputed from scratch on every change and stamped at finish.

## Phase tags

| Tag | Meaning |
|---|---|
| `warm` | Warm-up. Provisional (`warm?`) while no T1 set exists yet. |
| `fj1`, `fj2` | Fa Jin for slot 1 / slot 2 |
| `t1a`, `t1b` | T1 slot 1 / slot 2 |
| `t2` | Supporting T2 |
| `goal:sh`, `goal:ar`, `goal:co` | Standing-goal work |
| `null` | Not part of the session structure (cardio) |

## Rules (in priority order)

| # | Set | → Phase | Notes |
|---|---|---|---|
| R0 | Has `phase_override` | `'warm'` → `warm` · `'work'` → apply R5/R6 as if after the first T1 | Set from the receipt. On a T1 set only `'warm'` means anything (R3a). |
| R1 | Cardio group | `null` | |
| R2 | Tier 4 (Fa Jin) | `fj1` / `fj2` | The slot whose group (actual T1 if logged, else planned) matches the Fa Jin's group. If both or neither match, `fj1`. |
| R3a | Tier 1, marked **warm by hand** (D59) | `warm` | Only a receipt override makes a T1 set a warm-up. Every T1 set you log is a working set: T1 lead-in sets aren't recorded (warm-ups are T2/T3 work before a T1). The D41 detector that guessed ramp-ups from weight is retired; the sets it had stamped `warm` were frozen as overrides on first start-up, so no past day changes. |
| R3 | Tier 1 | the slot **of its group** (D60): `t1a` if its group is slot 1's, `t1b` if slot 2's | Slot groups come from the plan, so logging the second planned T1 first doesn't swap the rings. An unplanned group takes the first planned slot that has no sets yet. With no plan, the first distinct T1 lift's group is slot 1. A third distinct group goes to `t1b`. |
| R4 | Tier 2/3, **before the first T1 set** | `warm` | `warm?` (provisional) until a T1 set exists. |
| R4b | Tier 2/3, the plan's **primer** for a group (D61), before that group's first T1 set | `warm` | So the flow primer → T1 #1 → primer 2 → T1 #2 tags primer 2 as a warm-up, not a supporting T2. The same lift after its T1 has started is a T2 again (R5). |
| R5 | Tier 2/3, after the first T1, group ∈ {chest, back, legs} **or** group is one of the day's T1 groups | `t2` | Includes off-plan chest/back/legs T2s (D10) and a shoulders T2 on a shoulders day (D11). |
| R6 | Tier 2/3, after the first T1, group ∈ {shoulders, arms, core} and not a T1 group | `goal:<sh/ar/co>` | |

"Before/after the first T1 set" means position in the ordered list (`recorded_at, id`).

## Algorithm

```python
def classify(sets, slot_group, hand_warm, primers):
    # slot_group: plan.groups, with an unplanned T1 group taking a slot nobody started (D60)
    # hand_warm: ids of T1 sets marked warm on the receipt (D59)
    # primers:   {exercise_id: group} from plan.fj (D61)
    first_t1 = next((i for i, s in enumerate(sets) if s.tier == 1 and s.id not in hand_warm), None)
    first_of = {g: first index of a working T1 set of group g}
    day_groups = set(slot_group)

    def working(s):
        if s.group in ('chest', 'back', 'legs') or s.group in day_groups:
            return 't2'
        return 'goal:' + {'shoulders': 'sh', 'arms': 'ar', 'core': 'co'}[s.group]

    tags = []
    for i, s in enumerate(sets):
        if s.group == 'cardio':
            tags.append(None)
        elif s.tier == 4:
            tags.append('fj2' if slot_group[1] == s.group != slot_group[0] else 'fj1')
        elif s.tier == 1:
            tags.append('warm' if s.id in hand_warm else 't1a' if s.group == slot_group[0] else 't1b')
        elif s.phase_override == 'work':
            tags.append(working(s))
        elif s.phase_override == 'warm' or first_t1 is None or i < first_t1:
            tags.append('warm')          # provisional if first_t1 is None
        elif primers.get(s.exercise_id) == s.group and i < first_of.get(s.group, len(sets)):
            tags.append('warm')          # R4b
        else:
            tags.append(working(s))
    return tags
```

## Edge cases

| Case | Result |
|---|---|
| Two T1 lifts from the same group | Both slots take that group. Fa Jin goes to `fj1`. Allowed, since the plan never constrains logging. |
| T1 for a group outside the plan | Takes the first planned slot with no sets yet (D60). |
| T1 #2 logged before T1 #1 | Each stays in its own group's ring: slots follow the plan, not the log order (D60). |
| Fa Jin logged after its T1 started | Still `fj1/fj2`. It counts, but the wedge was already auto-skipped, so the logged Fa Jin un-skips it. |
| Only warm-ups and no T1 by finish | Session `kind = recovery`. At finish the provisional `warm?` sets resolve to working sets, so they bank passes (D30). |
| Back-dated day | Same rules, using that day's ordered list. |

## Worked examples

### #26 · Fri 30 Oct (real)

Plan: none (pre-feature). Derived: slot 1 = shoulders (actual), slot 2 = chest (most hours that day).

| Time | Sets | Exercise | Tag | Rule | Rung passes |
|---|---|---|---|---|---|
| 19:54 | 2 × 10 @ 58 | Lat Pulldown (T3 back) | `warm` | R4 | — |
| 20:07 | 3 × 6 @ 30 | DB Row (T1 back since D43) | `warm` | R3a | — (stamped by D41 before it was retired; frozen as an override by D59) |
| 20:25 | 3 × 6 @ 45 | BB Overhead Press (T1) | `t1a` | R3 | 3×4, 3×5, 3×6 ✓ |
| 20:45 | 3 × 6 @ 30 | DB Skullcrusher (T2 arms) | `goal:ar` | R6 | 3×6 ✓ |
| 20:54 | 3 × 6 @ 15 | DB Hammer Curl (T2 arms) | `goal:ar` | R6 | 3×6 ✓ |
| 21:13 | 1 × 5 @ 25 | Weighted Leg Raise (T2 core) | `goal:co` | R6 | — |

Outcome: T1 #1 ✓, **T1 #2 ✗**, **T2 ✗**, so the gate isn't met. Goals: SH ✓ (via T1 #1), AR ✓, CO ✗. Kind: `training`. Clock reset: shoulders.
If DB Row is overridden to `work`, it becomes `t2` and passes 3×6, so the T2 requirement is met.

### #29 · Tue 10 Nov (real, the lock-out)

Plan: back (Weighted Pullups) + shoulders (BB OHP), primer for shoulders = Fa Jin : Face Pulls.

| Sets | Exercise | Tag | Rule |
|---|---|---|---|
| 2 × 12 | Fa Jin : Face Pulls | `fj2` | R2 |
| 4 × 4 @ 15 | Weighted Pullups (T1 back) | `t1a` | R3 |
| 2 × 5 @ 50 | BB Overhead Press (T1 shoulders) | `t1b` | R3 |

Before D59/D60 the OHP sets made D41 re-tag the pullups as ramp-ups (20 kg reference from 14 Sep), the rings swapped, and with no pass on OHP the stage stayed `mid`, hiding T2s and goals. Now both T1s are done (a set each), the stage is `post`, and only the supporting T2 is outstanding.

### #18 · Thu 24 Sep (real)

| Time | Sets | Exercise | Tag |
|---|---|---|---|
| 23:07 | 3 × 10 @ 50 | Lat Pulldown (T3 back) | `warm?` (never resolved) |

Outcome: no T1, so `kind = recovery` (active recovery). No clock resets.

### Planned day · Chest + Legs (wireframe scenario)

| Sets | Exercise | Tag | Passes |
|---|---|---|---|
| 2 × 12 @ 14 | DB Bench Press | `warm` | — |
| 2 × 12 @ 30 | Leg Extensions | `warm` | — |
| 2 × 15 BW | Fa Jin : Pushups | `fj1` | count 2 ✓ |
| 3 × 5 @ 15 | Weighted Dips | `t1a` | 3×4, 3×5 |
| 3 × 5 @ 20 | DB Bulgarian SS | `t1b` | 3×4, 3×5 |
| 3 × 8 @ 40 | Hamstring Curl | `t2` | 3×6, 3×7, 3×8 |
| 3 × 8 @ 30 | EZ-Bar Curl | `goal:ar` | 3×6, 3×7, 3×8 |
| 3 × 8 @ 30 | DB Skullcrusher | `goal:ar` | 3×6, 3×7, 3×8 |
| 3 × 10 @ 18 | DB Shoulder Press | `goal:sh` (shoulders isn't a T1 group) | 3×6, 3×7, 3×8 |
| 2 × 10 BW | Ab Wheel | `goal:co` | — (2 sets) |

Outcome: the day's goal is met (T1 ✓ T1 ✓ T2 ✓, 3 sets). Fa Jin #2 is n/a (no legs Fa Jin in the bank). Goals: SH ✓, AR ✓, CO ✗.

These three cases should become the fixture set in `tests/test_cycle_40h_classify.py`.
