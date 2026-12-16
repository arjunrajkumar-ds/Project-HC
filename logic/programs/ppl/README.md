# Program: Push / Pull / Legs (`ppl`), stub

Not designed yet. This page lists what PPL has to decide to satisfy the [program interface](../PROGRAM-INTERFACE.md), and what it gets for free from `shared/`.

## Reused unchanged (shared)

- The exercise bank, tiers, tracking types
- Set accumulation: schemas, volume-ordered rungs, passes, mastery, the rung track
- Session model: training day, chronological ordering, session kinds, stamping at finish
- Components: group clock, pillars tracker, receipt, standing-goal card, week board

## To decide

| Interface item | Question for PPL | cycle_40h answer, for reference |
|---|---|---|
| `recommend` | Is the day type a fixed rotation (push → pull → legs), or recency-driven like the clock? | Two most overdue of 4 groups |
| Groups per day type | Push = chest + shoulders + triceps? Pull = back + biceps? Legs = legs + core? | 2 user-picked groups |
| `T1_SLOTS` | How many T1s per day type, and which groups supply them? | 2, distinct groups |
| Fa Jin | Per slot, per day, or not at all? | 1 per T1 slot, skippable |
| Classification | Is "before first T1 = warm-up" kept? (Recommended: yes, it's program-agnostic in spirit.) | Yes |
| Finish gate | Which slots, and is T2 required? | T1 + T1 + T2 |
| Standing goals | Same SH/AR/CO, or derived from the day type? | SH / AR / CO |
| Group clock binding | 3 arcs (push / pull / legs) or the 4 groups? What threshold? | 4 arcs, `CYCLE_HOURS` |
| Pillars binding | One pillar per T1 slot? | 2 pillars |
| Week board | Day glyph letter (P / P / L) plus pillars? Coverage rows? | 2 mini rings, 4 coverage rows |

## Switching

Covered by [README § Switching programs](../../README.md#switching-programs): the switch applies from the next session, history keeps its stamped program, and accumulation and recency carry over.
