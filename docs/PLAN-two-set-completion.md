# Plan — two-set days: when they count, and when you gave up

**Status:** agreed, ready to build · **Date:** 22 Nov 2026 · **Scope:**
`accumulation.SCHEMES` + its JS mirror, `cycle.py` completion, a cut-short marker, `logic/`

---

## 0. What is actually broken

Narrower than it looks, because **D60 already fixed the gate**: a T1 slot is done at one set, so a
two-set day never blocks Finish. What is left is two things:

1. **Nothing banks.** Every rung needs ≥ 3 sets, so a two-set day earns nothing on the ladder
   however hard it was.
2. **The supporting T2 and the standing goals still need a literal 3 sets** (`SUPPORT_SETS = 3`),
   so a 2×12 Ab Wheel leaves the Core corner unlit.

And one thing with no expression at all: **stopping early on purpose**. The app cannot tell "two
sets and I'm done" from "two sets so far".

## 1. What the data said

18 of 65 exercise-days are two-set groups — **27%**, not an edge case. The split between "that was
the session" and "I quit" is clean:

```
high-rep accessory                       heavy, cut short
Weighted Back Extension 2×12 2×10 2×10   BB OHP 2×5 2×4 2×3   Weighted Dips 2×8 2×6
Ab Wheel 2×10 2×10                       BB Squat 2×4         Pullups 2×4, 2×6/3
Leg Extensions 2×12                      DB Shoulder Press 2×7
```

### The bigger finding: the bands were wrong

**37 of 75 T2 sets are at 10–12 reps — above the old 6–8 band.** The most common T2 shape is
**3×10**, and the ladder had no rung for it: it passed 3×6, 3×7, 3×8 and stopped. Three exercises
(Weighted Back Extension at two weights, Leg Extensions, DB Curl) had banked **nothing, ever**.
T3, for contrast, is barely used — six sets, both days *below* its 8–12 band.

So the accessory work was under-recorded all along, independently of the two-set question. Fixing
that is the larger half of this change.

## 2. The master grid (19 rungs)

One grid for the whole app; each tier takes a slice of it.

| sets | rep targets |
|---|---|
| **2** | 10, 12 |
| **3** | 4, 5, 6, 7, 8, 10, 12 |
| **4** | 4, 5, 6, 7, 8, 10, 12 |
| **5** | 3, 4, 5 |

Volume order, ties to fewer sets (D19):

```
3×4  3×5  5×3  4×4  3×6  2×10  4×5  5×4  3×7  2×12  3×8  4×6  5×5  4×7  3×10  4×8  3×12  4×10  4×12
 12   15   15   16   18    20   20   20   21    24   24   24   25   28    30   32    36    40    48
```

Notes on what the grid changes:

- **Five-set rungs return** (5×3, 5×4, 5×5), reversing D39's removal. As low-rep heavy shapes they
  earn their place; D39 removed them when the ladder had no high-rep end to balance against.
- **No 9s or 11s.** T3 loses `3×9`, `3×11`, `4×9`, `4×11` — costs nothing, since T3 has six sets on
  record and both days sat below the band.
- **Two sets begins at 10 reps.** This supersedes the earlier "top of the rep band" answer: under
  the grid a T2 2×8 banks nothing. Closer to the original ">8 reps" instinct.
- **3×4 is kept.** Dropping it was costed: it would have destroyed **14 banked passes across 9 T1
  lifts** (BB Row ×2, BB OHP ×2, Pullups ×2, Incline Bench, Squat, DB Shoulder Press). Every loss
  was 3×4 — rarely the shape logged, but passed by almost every heavy 3-set day, so it carries most
  of the T1 history.

## 3. The slices

```
T1  (13)  3×4  3×5  5×3  4×4  3×6  4×5  5×4  3×7  3×8  4×6  5×5  4×7  4×8      sets 3-5 · reps 3-8
T2  (12)  3×6  2×10  3×7  2×12  3×8  4×6  4×7  3×10  4×8  3×12  4×10  4×12     sets 2-4 · reps 6-12
T3  ( 8)  2×10  2×12  3×8  3×10  4×8  3×12  4×10  4×12                          sets 2-4 · reps 8-12
```

A slice is `sets × reps` intersected with the grid, so the grid's gaps prune it automatically — T1's
`sets 3-5 × reps 3-8` yields no `3×3` (3 sets start at 4) and no `5×6` (5 sets stop at 5).

**Every slice is masterable by one day-shape**, which is what keeps D31's +5 / +10 kg offer alive:

| Tier | Mastering shape | Rungs it passes |
|---|---|---|
| T1 | **5×8** | 13 / 13 |
| T2 | **4×12** | 12 / 12 |
| T3 | **4×12** | 8 / 8 |

T1 at 5×8 is a hard bar — deliberately so, and no T1 rung has ever been mastered under the current
6-rung ladder either.

### Re-derivation

Passes compute from raw sets, so the new ladders rewrite every past track the moment this ships.
**103 → 143 banked passes, and no exercise loses one.** No migration; no way to opt out.

## 4. Two sets that count

The rungs *are* the rule — there is no second threshold to keep in step.

| Tier | A two-set day banks when | Because |
|---|---|---|
| T2 | ≥ 10 reps | `2×10` / `2×12` are in its slice |
| T3 | ≥ 10 reps | same |
| T1 | ≥ 8 reps, via the **volume credit** below | T1's slice has no 2-set rungs — the grid only puts 2 sets at 10 and 12 reps, outside T1's range |

### The T1 volume credit

A day with **exactly two working sets at one weight, both ≥ 8 reps**, banks **one** rung: the
highest in T1's slice whose rep target ≤ the lower of the two reps *and* whose volume ≤ the day's
volume.

| Day | Volume | Banks |
|---|---|---|
| 2×8 | 16 | `4×4` |
| 2×10 | 20 | `4×5` |
| 2×12 | 24 | `4×6` |

Worth saying plainly: **a two-set day banks a rung labelled 4 sets.** Equal volume, but the tally
will read oddly. That is the price of not giving T1 a two-set column, which the grid does not have.

## 5. Completion

`SUPPORT_SETS` stays 3, but the test gains an alternative:

> An exercise satisfies the supporting T2 / a standing goal when it has ≥ 3 working sets at one
> weight, **or** 2 working sets that bank a rung.

All the qualifying days are exactly this kind of exercise (Ab Wheel, Back Extension, Leg
Extensions), so without this the rule would barely change anything in practice.

## 6. The cut-short marker

`plan.closed` already exists (D61) and records which steps ✓ Finished has closed. Add
**`plan.short`** beside it: the exercise ids stopped early on purpose.

- Per exercise-day, the right grain — `gym_progression.phase_override` is per *set* and means
  something else.
- Lives in `gym_day_plans.plan_json`, so no schema change, and it rides the existing offline queue.
- Effect: the receipt reads **cut short** rather than leaving the exercise outstanding, and the ring
  stops rendering as unfinished. It banks nothing and changes no count.
- A second action beside ✓ Finished on the card.

## 7. Knock-on effects

| Effect | Status |
|---|---|
| **Weight mastery** | **Safe.** Each slice has a single shape that passes all of it (§3). |
| **The lowest rung** | **Unchanged where it matters.** T1 stays `3×4`, T2 stays `3×6`. Only T3 moves (`3×8` → `2×10`), and `best_for_day`'s `floor` drives `q`, whose four call sites all pass tier 1 — verified. |
| **History re-derives** | 103 → 143 banked passes; no exercise loses one. |
| **Home accumulation panel** | Reads banked passes; `get_weight_rep_day_groups` needs the same ladder. |
| **`SCHEMES` shape** | Becomes a grid plus per-tier `{sets, reps}` slices. The JS mirror (`train_cycle.js:31`) is the same generator and must move in step. |
| **Fa Jin, cardio, timed** | Untouched. Timed schemas (3–6 × 30/45/60 s) get no two-set column — no evidence for one yet. |

## 8. Build order

1. **`SCHEMES` → grid + slices**, `rungs()` updated, JS mirror in step. Land it first as a pure
   refactor that reproduces today's rungs, and prove it.
2. **The grid and slices.** Re-derivation lands here; check against §3's numbers.
3. **The T1 volume credit** in `day_passes` / `best_for_day`.
4. **Completion** — the `SUPPORT_SETS` test in `cycle.py` and its JS mirror.
5. **`plan.short`** + the card action + receipt copy.
6. **`logic/`**: `set-accumulation.md` §1/§2/§5, `completion-and-goals.md`, and a new **D64**.

## 9. Verification

- `tests/test_cycle.py` pins the T1 rung order and mastery counts — extend for all three slices, the
  two-set bar per tier, and the T1 volume credit.
- `tests/test_scheme_accumulation.py` asserts rung order and pass counts; re-baseline.
- Re-derivation check against the live database: **103 → 143**, zero exercises losing a pass.
- Each slice's mastering shape passes 100% of its slice (13/13, 12/12, 8/8).
- `DB Skullcrusher 30 kg` keeps its mastered `3×6`.
