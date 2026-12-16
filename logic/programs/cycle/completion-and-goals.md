# Completion, the day's goal and standing goals (`cycle`)

Since D60 the day's goal is about **turning up and doing the work**: sets, not passes. A rung pass (D13, [set-accumulation](../../shared/set-accumulation.md#5--how-programs-use-passes)) is the bonus on top: it lights the gold halo, banks on the rung track and is the gamified progression, but nothing waits on it.

`SUPPORT_SETS = 3` (`cycle.py`).

## Phase completion

| Phase | Done when | Other states |
|---|---|---|
| Warm-up | The first T1 set lands. There's no set target. | Provisional until then. T1 lead-in sets are not recorded (D59). |
| Primer #n | **2 sets** of the planned primer: a Fa Jin (`fjN`, count schema, D21) or a same-group T2/T3 (`warm`, D61) | **Skipped:** tapped skip, or its T1 started with 0 primer sets (auto). **N/a:** no Fa Jin in the bank and none picked. Neither state blocks anything. |
| T1 #n | That slot's group has **≥ 1 set** today (D60) | `passed` = a rung pass on it (lowest 3×4) · `closed` = Finished tapped (D61) |
| Supporting T2 | **One** `t2` exercise has **≥ 3 sets** (the planned one, `plan.p2.t2`, is checked first) | `passed` = a rung pass on its tier's schema · `n` = its set count |

## The day's goal (finish gate)

```
ready   = t1a.sets > 0 and t1b.sets > 0 and t2.n >= SUPPORT_SETS
missing = [name for name, ok in (('T1 #1', ...), ('T1 #2', ...), ('T2', ...)) if not ok]
```

- The two T1s are always separate groups: the plan picks two different groups.
- `ready` traces the triangle's outline gold, sync-pulses the pillars and turns the receipt's Finish button gold.
- An early finish is allowed after a second tap, with copy like "Finish · T1 #2 + T2 outstanding".
- Standing goals are **not** part of it (D14).

## Standing goals

One goal each for **Shoulders, Arms, Core**, every session, with plain names (D26). They are the bonus around the supporting T2 (phase 2, D61).

| Goal | Met when |
|---|---|
| Shoulders | **If shoulders is a T1 group:** covered by that T1 slot's sets ("via T1 #n"). **Otherwise:** ≥ 3 working sets of one shoulders T2/T3. |
| Arms | ≥ 3 working sets of one arms T2/T3 |
| Core | ≥ 3 working sets of one core T2/T3 (time-tracked core counts its sets the same way) |

- Only working sets count, never warm-ups.
- The planned exercise (`plan.p2.goals`) is checked first; the receipt names the exercise.
- No function requirements (D14, D25). Function-by-function coverage is the future **Missions** feature.

## Active recovery

- Lifting sets but **no T1 set** at finish means `kind = recovery` ([session-model](../../shared/session-model.md#session-kinds)).
- The receipt replaces the T1 boxes with the active-recovery banner, and the button reads **Finish as active recovery**.
- No clock resets, no gate, no goals. It gets a separate counter on the week board and doesn't count toward the workouts target (D16).
- Accumulation: sets count as working sets (D30).
