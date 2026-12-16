# Program: the cycle (`cycle`)

**Philosophy:** every major group gets a heavy T1 compound at least every `CYCLE_HOURS` (48 h, D55). Each session is built around **two T1 lifts** for the two most overdue groups. Everything else in the session exists to prime or support those two lifts. Shoulders, arms and core get a light touch every session as standing goals.

Status: specified and wireframed (`docs/wireframes/train-phase-bar.html` v3). Not implemented.

## Session shape

```
  pick 2 groups ─▶ WARM-UP ─▶ FA JIN #1 ─▶ T1 #1 ─┐
 (cycle clock)     T2/T3 from   primes T1 #1        ├─▶ SUPPORTING T2 ─▶ FINISH
                   those groups FA JIN #2 ─▶ T1 #2 ─┘    (required)       ready when
                                                                          T1 #1 ✓ T1 #2 ✓ T2 ✓
                       ◇ SH  ◇ AR  ◇ CO   standing goals: any time after a T1, never gate
```

Order matters for *classification* (anything before the first T1 is a warm-up). It doesn't matter for *completion*: T1 #2 can come before Fa Jin #1, and so on.

## Config

| Constant | Value | Decision |
|---|---|---|
| `CYCLE_GROUPS` | chest, back, legs, shoulders | D5 |
| `CYCLE_HOURS` | 40 (strict wall-clock hours) | D7 |
| `CLOCK_RESET_TIER` | 1 (only T1 sets reset) | D6 |
| `T1_SLOTS` | 2, distinct groups, both required | D4 |
| `FAJIN_PER_SLOT` | 1, count schema, done at 2 sets, skippable | D8, D21 |
| `T2_REQUIRED` | true: any T2-phase exercise with ≥ 1 rung pass | D12, D13 |
| `STANDING_GROUPS` | shoulders, arms, core | D14 |
| `STANDING_RULE` | ≥ 1 rung pass on any T2/T3 in the group. Shoulders is covered by a shoulder T1 slot. | D14 |
| `CLOCK_NOTCH_CAP` | 9 | — |

## Files

| File | Covers |
|---|---|
| [cycle-clock.md](cycle-clock.md) | Clock math, due/overdue, recommendation, lift rotation |
| [session-flow.md](session-flow.md) | Start screen → plan → in-session → finish, picker scoping |
| [classification.md](classification.md) | Set → phase rules, algorithm, worked examples (#26, #18, a planned day) |
| [completion-and-goals.md](completion-and-goals.md) | Phase completion, finish gate, standing goals, active recovery |

## UI bindings (summary)

| Component | cycle_40h |
|---|---|
| Group clock | 4 arcs (chest top → shoulders → legs → back), `CYCLE_HOURS`, rank = top 2 by hours |
| Pillars tracker | 2 pillars (T1 #1, T1 #2). Inner = that slot's Fa Jin. Middle = the T1 lift. Outer = supporting T2 in that pillar's group. Left column = warm-up. Right column = gate (T1·1, T1·2, T2). Goal strip = SH / AR / CO. |
| Receipt slot boxes | T1 #1, T1 #2, each with a mini rung track. Gate row: T2 + SH/AR/CO chips. |
| Week board | Day glyph = two mini rings in the T1 groups' colours. Coverage grid = the 4 cycle groups at `CYCLE_HOURS`. |
