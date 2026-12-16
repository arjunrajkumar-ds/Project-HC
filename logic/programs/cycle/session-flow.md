# Session flow (`cycle`)

Wireframe: `docs/wireframes/train-phase-bar.html` §10 (rings that grow, phase 2, the T2 centre), §09 (plan skeleton, hub), §02 (tracker). §01 is superseded.

## 1 · Plan skeleton (D51, replaces the start and plan screens)

Shown when the day has no plan yet. Wireframe: §09, Concept A (Twin spines).

- A **hollow skeleton**: a root, two columns (T1 #1, T1 #2), three rows: **① T1 group**, **② T1 lift**, **③ primer**. Nodes are dashed outlines with **no suggestions** on them. The next empty node breathes gold, so the order is guided, not forced.
- Touching a node opens **only the list that fits it**:

| Node | Sheet |
|---|---|
| ① group | The four-clock (load wedges; centre opens the load sheet) plus the four cycle groups: hours since T1, load line, `REC` on the recommended pair. The other slot's group is greyed out. Changing a group clears that column's lift and Fa Jin. |
| ② lift | The group's T1 lifts in rotation order (`FOCUS` / `NEXT UP` / `MASTERED`, D42), each with its **mini rung track** (phone copy offline). |
| ③ primer | The group's Fa Jins, then its **T2/T3s as a warm-up** (D61), plus **No primer today**. Only a group with neither shows a dashed node that can't be tapped. |

- **Shoulders** as a T1 group covers the shoulders standing goal ([completion-and-goals](completion-and-goals.md#standing-goals)).
- CTA: `Start warm-up`, enabled once both groups and both lifts are filled (the primer is optional). The plan, `{groups, lifts, fj, skips, closed, p2}`, is queued like a set (D50) and saved to `gym_day_plans`, so Start never waits on the network. Start opens the first step's card straight away (§2a).

## 2a · The guided flow (D61)

```
plan ① → primer 1 → ✓ → * → T1 #1 → ✓ → * → (primer 2 → ✓ → *) → T1 #2 → ✓ → * → plan ② → Continue
       → supporting T2 → ✓ → * → planned standing goals → ✓ → * → hub
```

- **✓ Finished** on a card closes that step: it's added to `plan.closed` (`pr1 pr2 t1a t1b t2 sh ar co`) and queued with the plan, so a reload or another phone resumes in place. Nothing ends; every set is already saved.
- The next step is the first unclosed one **after** the current one. A primer whose T1 already has sets is skipped (priming is pointless by then). If you went out of order, the flow goes back for a T1 you haven't closed.
- `*` is the transition: the card folds into the ring it fed (the triangle for phase 2), embers fly with it, that ring flashes, and the next card rises with an "Up next" ribbon. Reduced motion: an instant swap.
- A different exercise than planned still closes the right step when it's a T1 of the slot's group. Anything else (a free pick from Change exercise) just returns to the hub.
- **Phase 2 opens when Finished has been tapped on both T1s** (`flow.phase2`). It doesn't need passes, or even sets.

### Plan ② (phase 2)

Same feel as plan ①: a hollow skeleton, touch a node, only its list opens.

| Node | Sheet |
|---|---|
| Centre ▽ **Supporting T2** (required) | T2s of the day's two groups first, then the other chest/back/legs T2s, coldest first |
| Corners △ **SH / AR / CO** (bonus) | That group's T2/T3s, coldest first, plus **Not today**. SH is pre-filled "via" the T1 when shoulders is a T1 group, and can't be changed. |

`Continue` (enabled once the centre is filled) opens the supporting T2. Saved as `plan.p2 = {t2, goals: {sh, ar, co}}`. After Continue the same skeleton is the phase-2 hub, with live `n/3 sets` on each node and an **Edit plan** link; phase 1's spines fold away under a "Phase 1 · T1s" disclosure.

## 2 · Session hub (D51)

- After Start, the **same skeleton is the hub**, shown on the card whenever no exercise is open. Nodes are live: the lift node shows `n sets · ★ 3×5` with three progress ticks, and the primer node shows `n/2`, `skipped` or "none in bank".
- Tapping a node opens that exercise's card. A hollow Fa Jin node opens its list first. A group node can be changed until that slot has a set (the plan is re-queued).
- Anything off-plan comes from **Change exercise**. Standing goals can also be opened from the **triangle**'s corners once both T1s have a set (§3).
- **Finished** (D53) sits on every card, beside `Log set` (or full width under timed and cardio inputs). Since D61 it moves the flow on (§2a) rather than always returning to the hub.
- A reload goes to the hub, unless you were mid-exercise today on a step you haven't closed, in which case that exercise reopens.

## 3 · In session

- The **Pillars tracker** is pinned at the top ([ui-components](../../shared/ui-components.md#pillars-tracker)). Below it sit the exercise card and rest timer (unchanged).
- The plan seeds the pillars' planned lift names (italic until logged).
- Logging a different T1 than planned fills the slot with what was logged. Slots belong to the planned groups (D60), so the log order never swaps the rings. A T1 for a group that isn't in the plan takes the first planned slot with no sets.

## 4 · Picker scoping ("Change exercise")

The sheet lists only what fits the current point in the session. **Anything else needs a search** (D10).

| When | Listed up front | Via search only |
|---|---|---|
| Before the first T1 | Warm-up options (T2/T3 of the day's groups) · the day's Fa Jins · the day's T1 lifts | Everything else |
| After the first T1, before both T1s have a set | The day's remaining T1 lifts and primers · supporting T2 of the day's groups | Everything else |
| Both T1s have a set (D60) | The phase-2 plan · **Supporting T2** for the day's groups · **standing-goal** T2/T3s for SH/AR/CO | Everything else |

Every state ends with **All exercises** (recents and browse by group), so nothing is ever more than a scroll away. On 10 Nov this list hid the T2s and goals because T1 #2 had no pass yet: that's what D60 fixes.

Exercises found by search are logged and classified normally. A chest/back/legs T2 outside the day's groups still counts as T2 (D10).

## 5 · Finish

- Finish lives on the tracker's right column and in the receipt.
- It's **ready** once the day's goal is met: a set on each T1, 3 sets of the supporting T2 ([completion-and-goals](completion-and-goals.md#the-days-goal-finish-gate)). Before that, Finish needs a second tap and the confirmation names what's missing.
- With **no T1** logged, the button reads **Finish as active recovery**.
- Finishing opens the receipt, then the Finish recap (existing scheme recap, now in volume order).
