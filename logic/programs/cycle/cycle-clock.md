# Cycle clock and recommendation (`cycle`)

> `CYCLE_HOURS = 48` (D55, superseding D7’s 40). Every threshold below is that constant;
> the number is written out only where a worked example needs it.

## Clock

For each group `g` in `CYCLE_GROUPS` (chest, back, legs, shoulders):

```
hours[g] = (now − max(recorded_at of any tier-1 set whose exercise is in g)) in hours
```

- **Only working T1 sets** reset it (D6). A warm-up or supporting T2 for the group doesn't count, and neither does a T1 **ramp-up** (D41, see classification R3a).
- **Strict wall-clock hours** (D7, threshold amended by D55). No adjustment for rest days or training days.
- A group with no T1 set ever: `hours = +∞` (shown as "never", ranked first).
- `now` is real time, even when the page is back-dated. A back-dated T1 set resets the clock to its `recorded_at`.
- Live: logging a T1 set resets its group immediately in the UI.

| State | Condition | Display |
|---|---|---|
| Filling | `hours < CYCLE_HOURS` | Arc at `hours/CYCLE_HOURS`, 50% opacity, label "due in Xh" |
| Due | `CYCLE_HOURS ≤ hours < 2×CYCLE_HOURS` | Solid arc |
| Overdue | `hours ≥ 2×CYCLE_HOURS` | Solid arc, plus `floor(hours/CYCLE_HOURS) − 1` outer notches (cap 9, then `+`) |

> **Code delta:** `get_exercise_recency()` returns whole days. The clock needs `MAX(recorded_at)` per group over tier-1 exercises, at hour precision. That's one `GROUP BY` and no schema change.

## Recommendation

```python
def recommend(now, history, fatigue):                      # D44
    score  = {g: min(hours[g] / CYCLE_HOURS, 3) * fatigue[g].fresh ** 2 for g in CYCLE_GROUPS}
    ranked = by_score(score, ties_within=0.15, tie_break=longest_wait)
    return Recommendation(
        groups = ranked[:2],                                   # pre-selected on the start screen
        lifts  = {g: rotation(g, tier=1)[0] for g in ranked},  # the group's focus lift (D42)
    )
```

- **Group rank (D44): overdue × fresh².** Overdue is hours ÷ `CYCLE_HOURS`, capped at 3. Freshness comes from [fatigue](../../shared/fatigue.md): local load plus a little whole-body load. Scores within 0.15 go round-robin, to the group that has waited longest. When everything is fresh this matches the strict clock order. A group that is overdue but still carrying load (an accessory or recovery day, heavy spill) drops until it drains. The clock **display** stays strict: `CYCLE_HOURS`, T1 only. `recommend.strict` keeps the clock-only order for comparison.
- **Lift rotation within a group (D42): stay on a lift until it masters a rung.** The group's most recently worked T1 lift is its **focus** and comes first. When the focus lift's last session mastered a rung (a rung reached its mastery count that day), the focus moves on: the least-recent other lift comes first (never-logged first, then oldest, ties to bank `sort_order`) and the old focus goes to the back. Only days before today count, so the suggestion doesn't shift mid-session. Ramp-up sets don't count. The first lift is pre-selected on the plan screen.
- The recommendation is **advice**. The user can pick any two distinct groups and any lift. A logged T1 always fills its slot, whatever was planned.

Snapshot, 3 Nov 2026 13:05 (taken at `CYCLE_HOURS = 40`): chest 521 h (22 d), legs 195 h, back 115 h, shoulders 89 h. All four are overdue at 48 h too. The recommendation is **Chest** (Weighted Dips, last 19 Aug) and **Legs** (DB Bulgarian SS, never logged).

## Cadence note (accepted with D7, eased by D55)

4 groups each within 48 h, at 2 T1s per session, means a session at least every **24 h** to keep every clock filling. At the old 40 h that was every 20 h. The last 11 gaps between sessions were 26, 43, 37, 163, 162, 193, 20, 215, 244, 26 and 137 h, so the clock will still often show notches — but a daily session now keeps every group clean, which 40 h never quite allowed.
