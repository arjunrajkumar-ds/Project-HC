# Set accumulation (shared)

The progression system. Every exercise climbs a ladder of **rungs** at each weight. Each training day that meets a rung's full prescription banks one **pass**, and **3 passes (T1) or 5 passes (T2/T3)** master the rung (D40). This holds the same way under every program. Programs only *read* passes, for example "is this phase done?".

## 1 · Schemas

Every exercise has a schema (D18), chosen by tier and tracking type:

| Tier | `weight_reps` / `reps` | `time` / `weight_time` (D29) | Rungs |
|---|---|---|---|
| T1 | 3–4 sets × 4–6 reps (D39) | — (no time-tracked T1s exist) | 6 |
| T2 | 3–4 sets × 6–8 reps | 3–6 sets × 30 / 45 / 60 s (12 rungs) | 6 / 12 |
| T3 | 3–4 sets × 8–12 reps | 3–6 sets × 30 / 45 / 60 s (12 rungs) | 10 / 12 |
| Fa Jin | **count**: done at 2 sets, no rungs (D21) | count | 0 |
| Cardio | none | none | 0 |

Bounds live in `accumulation.SCHEMES` (mirrored in `static/js/train_cycle.js`). `database.TIER_BOUNDS` is the legacy ladder for the dead `schemes` table and is not kept in step. Bodyweight (`reps`) exercises use weight `0` as their weight key, and an added-weight variant (Weighted Dips +15 kg) uses the added weight.

## 1b · An exercise's own schemes (D70)

An exercise can replace its tier's slice with cells it picks from the grid, stored as labels in `engagement.schemes` (`["3×5", "4×5", "5×5"]`; timed: `"3×30s"`).

- It needs **at least 3** valid cells (`MIN_RUNGS`). Fewer, or a list equal to the tier's slice, means no override: the tier's slice is used and the key is removed on save.
- The override is ordered by volume like any ladder (§2) and is read everywhere a ladder is: `rungs(tier, tt, scheme)`, `day_passes`, `best_for_day`, `history`, `exercise_track` (`custom: true`), the cycle's supporting-T2 test, the Home grid and the finish recap.
- **Nothing is deleted.** Passes are recounted from the raw sets every time, so a rung taken off the ladder keeps its history and counts again when it comes back.
- **Two-set days (D64)** follow the exercise's ladder: a two-set rung of its own sets the bar; without one, a qualifying two-set day banks one rung by volume.
- Tiers without a ladder (Fa Jin, T5, cardio) never get one from an override.
- Edited in the bank's scheme sheet (`GET/POST /api/gym/exercise/<id>/schemes`). The sheet shows banked passes at the working weight on every cell, including cells off the ladder.

## 2 · Rung order: by volume (D19)

Rungs are sorted by **total reps (sets × reps) ascending**, with ties going to **fewer sets first**:

```
T1   3×4(12) 3×5(15)  4×4(16)  3×6(18)  4×5(20)  4×6(24)
T2   3×6(18) 3×7(21)  3×8(24)  4×6(24)  4×7(28)  4×8(32)
T3   3×8(24) 3×9(27)  3×10(30) 4×8(32)  3×11(33) 3×12(36) 4×9(36)  4×10(40) 4×11(44) 4×12(48)
```

```python
def rungs(tier):
    b = TIER_BOUNDS[tier]
    pairs = [(s, r) for s in range(b['sets'][0], b['sets'][1] + 1)
                    for r in range(b['reps'][0], b['reps'][1] + 1)]
    return sorted(pairs, key=lambda sr: (sr[0] * sr[1], sr[0]))   # volume, then fewer sets
```

> **Code delta:** `_generate_schemes()` and `_gym_tier_ladder()` enumerate sets-first today, and the home accumulation panel and `tests/test_scheme_accumulation.py` assume that order. Re-sort both, and re-baseline the test expectations (the pass *counts* don't change, only their positions).

## 3 · What a pass is

For one exercise on one **training day** at one **weight** `W`:

> Rung `S×R` is **passed** if at least **S working sets at exactly `W`** each have **≥ R reps** (or ≥ R seconds for time schemas).

- A day banks **at most one pass per rung per weight**. Repeating the prescription twice in a day is still one pass.
- **Several rungs can pass at once.** 3 × 6 at 45 kg passes T1 `3×4`, `3×5` and `3×6`, but *not* `4×4` (that needs 4 sets).
- Sets at different weights **never combine**. Two sets at 45 kg plus one at 47.5 kg pass nothing at 3 sets.
- **Excluded:** sets whose phase is `warm` (including manual overrides to warm), Fa Jin, cardio, and lead-in sets (not logged, D15).
- A partial day passes less. 5, 5, 4 reps passes `3×4` but not `3×5`.

```python
def day_passes(tier, sets_at_weight):          # sets_at_weight: working sets, one weight, one day
    return {(S, R) for (S, R) in rungs(tier)
            if sum(1 for s in sets_at_weight if s.reps >= R) >= S}
```

### Live vs banked

- **Live:** during a session, today's passes are computed on every log so the UI can show what's being earned (receipt, tracker, phase completion).
- **Banked:** passes count toward history and mastery once the session is **finished** (or closed by the 4 AM rollover). The home panel only ever reads banked passes, which is unchanged.

## 4 · Mastery and "you are here"

| Concept | Rule |
|---|---|
| **Mastered rung** | ≥ **5** banked passes at that weight (D20). |
| **Mastered weight** | All rungs mastered at that weight. Play the mastery moment and offer **+5 kg / +10 kg** (D31). The choice is stored as `engagement.next_weight_kg` and pre-fills the next session. |
| **Working weight** | The heaviest weight with ≥ 1 pass in the most recent finished session. If there's none, the most recent weight logged. |
| **You are here** | The highest-index rung passed at the working weight. |

Because rungs are in volume order, the ladder can have **gaps**: passing `3×5` without ever doing 4 sets leaves `4×3` empty to its left. That's expected. The tally display shows the gap instead of hiding it.

## 4b · Rung suggestion (D32)

When an exercise is opened on `/train`, its card shows the rung track at the **working weight** and two targets:

| Target | Rule |
|---|---|
| **Suggested** | The *you-are-here* rung if it isn't mastered yet (bank it again). Otherwise the next unmastered rung above it. With no history, the lowest rung. |
| **Stretch** | The next rung above *you-are-here*. |

The suggested rung pre-fills the set count and rep target. While you're logging, the Log button shows **`CLINCHES 3×5`** when *this* set would complete a new pass today (see [motion § Anticipation](motion-and-aesthetics.md#anticipation)). If the weight is mastered, the card offers +5 / +10 kg instead.

## 5 · How programs use passes

A program asks one question: **"did exercise X get ≥ 1 rung pass today, in phase P?"** (D13). The lowest rung of each schema is the bar:

| Tier | Lowest rung = the minimum to count as done |
|---|---|
| T1 | `3×4`: 3 sets of ≥ 4 reps at one weight |
| T2 | `3×6` |
| T3 | `3×8` |
| Fa Jin | 2 sets (count) |

## 6 · Display: the rung track (tally)

One row of cells, one cell per rung in volume order, at one weight:

```
[45 kg]  ┃┃  ┃┃  ·   ┃   ·   ·   [→ 50]
         3×4 3×5 4×4 3×6 4×5 4×6
                      ▲ you are here
```

- Each banked pass is one **vertical tally stroke** (T1: 1–2, T2/T3: 1–4). The **mastering pass** (T1: 3rd, T2/T3: 5th) is a **horizontal strike** across them, and the cell floods gold.
- Passes earned **this session** draw in live: the stroke animates on (stroke-dashoffset, ~350 ms, staggered 120 ms per stroke) with a brief warm glow. The mastering pass draws the strike left-to-right, then the cell fills.
- The left chip is the weight. The right chip is the **next weight**, ghosted until the weight is mastered, then lit.
- A caret marks *you are here*. Rung labels sit under the cells.
- Full component spec: [ui-components § Rung track](ui-components.md#rung-track).

## 7 · Snapshot (tracker.db, 3 Nov 2026, volume order, finished days)

| Exercise | Weight | Passes per rung | Notes |
|---|---|---|---|
| BB Overhead Press (T1) | 50 kg | `2 2 2 2 0 2 2 0 0` | Gap at 5×3. |
| BB Overhead Press (T1) | 45 kg | `1 1 0 1 0 0 0 0 0` | Session #26 (3 × 6). |
| BB Row (T1) | 70 kg | `2 2 0 2 0 0 0 0 0` | |
| Weighted Dips (T1) | 15 kg | `1 1 1 1 0 1 1 0 0` | |
| DB Lateral Raise (heavy) (T1) | 12.5 kg | `2 2 1 2 0 1 1 0 0` | |
| **DB Skullcrusher (T2)** | 30 kg | `6 4 3 3 2 1` | **3×6 mastered**, the only mastered rung in the data. |
| DB Shoulder Press (T2) | 20 kg | `3 1 1 0 0 0` | |
| Lat Pulldown (T3) | 42 kg | `1 0 0 1 0 0 0 0 0 0` | |

No T1 rung has been mastered yet. The best is 2 passes.
