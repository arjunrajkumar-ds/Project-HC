# UI components (shared)

These components are drawn the same way for every program and take their content from the program's bindings ([PROGRAM-INTERFACE § UI bindings](../programs/PROGRAM-INTERFACE.md#ui-bindings)). Reference renderings: `docs/wireframes/train-phase-bar.html` (v3).

Tokens: the Pandora dark tokens from `templates/base.html`. Game-styled parts (goal card, rung track) add `--dw-gold #e6b877`, `--dw-ink #121212` and `--dw-line #2b2722`. Group colours come from `MG_COLORS` (chest `#e07a7a`, back `#6b93c9`, legs `#7fb069`, shoulders `#d4a574`, arms `#6bb0a8`, core `#a785c2`). Every animation must respect `prefers-reduced-motion` (snap to the end state).

---

## Group clock

A ring split into one arc per **cycle group**. Each arc fills clockwise from that group's last qualifying set, up to the program's threshold.

| Prop | Meaning |
|---|---|
| `groups[]` | Order and colour of the arcs (top, then clockwise) |
| `hours[group]` | Hours since the last qualifying set |
| `threshold_h` | Hours until a full arc (due) |
| `rank[]` | Groups to badge #1 / #2 and glow |
| `selected[]`, `onSelect` | Optional: tappable arcs with a white inner outline when selected |
| `size` | `full` (labels and centre count) or `mini` (arcs only) |

States: **filling** (50% opacity; the label says "due in Xh"), **due** (solid), **overdue** (solid, plus one outer notch for each extra `threshold_h`, capped at 9 and then `+`). The centre shows "n / N groups due", or "next: \<group\> in Xh".

## Pillars tracker

The in-session tracker (D23), pinned at the top of `/train`. One **pillar** (ring) per required slot, with a side column on each end.

```
 [WARM ●●]   ( primer | T1 sets | ★ halo )   ( mirrored )   [△ SH · AR · CO, ▽ T2 centre]
                BACK 4 sets ★ 4×4              SHOULDERS 2 sets
```

Each band animates in its own direction, and pillar 2 is the mirror image of pillar 1 (D60):

| Ring layer | Meaning (cycle binding) | Direction (pillar 1 / 2) |
|---|---|---|
| **Inner** (thin, 2 sections) | The primer: a Fa Jin, or a same-group T2/T3 warm-up (a warmer orange). Dashed when there's none. Dimmed when skipped. | ↺ / ↻ |
| **Middle** (thick) | **The T1's sets**, from the plan's group (so log order can't swap the rings): **0** a hollow dashed band · **1** both edges of the band draw in, from 12 o'clock · **2** the band fills, sweeping · **3+** it splits into *n* equal sections: the old shape fades out, the sections fade in, the newest draws last and the ring pulses | ↻ / ↺ |
| **Outer** (thin, gold) | The **pass halo**, the bonus: draws round once the slot has a rung pass today, plus a tick for each further rung passed today | ↺ / ↻ |
| **Centre** | Group label · `n sets` (or `T1 #n` while empty) · `★ best rung` once passed, otherwise the lift name (italic while it's only planned) | |

The supporting T2 left the pillars (it was the outer band): it's the triangle's centre now.

Side columns: **left** = warm-up dots for unplanned warm-ups (the primer shows on the inner ring instead). **Right** = the **goal triangle** (D52, D60):

- **Corners** are SH (top), AR (bottom left) and CO (bottom right). They are **locked** (dim) until both T1 groups have a set, except a corner already met (SH via a shoulder T1). Tapping a locked corner says why.
- **Unlocked**, an open corner breathes gold, and tapping it opens the planned goal exercise, or that group's T2/T3s coldest first. A corner is met at 3 sets of one exercise: it fills with the group colour and pops.
- The **centre** (inverted triangle) is the **supporting T2**: nested triangles that fill **from the light outer edge inward**, one level per set, the **solid innermost** one on the 3rd set. A 4th or 5th set re-splits it into 4 or 5 levels, the newest innermost. Tapping it opens the T2 (or the receipt before both T1s have sets).
- **The day's goal** (a T1 set in each group + 3 T2 sets): the levels turn gold, the innermost flashes, the outline **traces gold**, both pillars pulse in sync, embers fly from the rings to the triangle.
- The label underneath: `T1 · T1 · T2` → `T2 · n/3` → `GOAL ✓`.

### Animations (high fidelity)

| Event | Animation |
|---|---|
| T1 set logged | The middle band takes its next shape (above): stroke-dashoffset draws (0.5–0.9 s, `cubic-bezier(.45,0,.2,1)`), crossfades 450 ms, a 1.045× pulse on a re-split. Haptic. |
| Slot's first rung pass | The gold halo draws round (1 s), a **shockwave ring** expands and fades, embers. Each further rung adds a tick that fades in. |
| Primer set | Its inner section draws on (550 ms) |
| Primer skipped | The inner sections dim |
| Supporting T2 set | The next centre level pops in (scale 0.3 → 1, overshoot) |
| Active pillar | A slow **breathing** glow (2.8 s loop) on the slot being logged |
| Day's goal met | As above, plus the receipt's Finish button turns gold |
| Standing goal met | Its corner pops (scale 0.3 → 1.5 → 1) with embers |
| Finished → next step (`*`, D61) | A fixed copy of the card folds (520 ms) into the ring or corner it fed, embers fly with it, that ring flashes (scale 1.08 + glow), and the next card rises (550 ms) under an "Up next" ribbon |

Re-renders only touch the DOM when the pillars' state changes, so a prefill or a sync landing mid-animation never cuts it short or redraws it differently.

## Rung track

Defined in [set-accumulation § 6](set-accumulation.md#6--display-the-rung-track-tally).

| Prop | Meaning |
|---|---|
| `schema` | Tier schema giving the rung list (9 / 6 / 10 cells) |
| `before[]`, `after[]` | Banked passes per rung, and the same plus today's live passes |
| `weight`, `next_weight` | The left chip, and the right chip (ghosted until the weight is mastered) |
| `size` | `full` (rung labels) or `mini` (no labels, for receipt boxes and plan rows) |

Cell rendering: strokes 1–4 are vertical lines and stroke 5 is a horizontal strike, with a gold fill once mastered. New strokes animate in (§ 6). A caret marks *you are here*, and empty cells to its left are gaps.

## Receipt

The ∑ sheet. Lines are strictly chronological ([session-model § Ordering](session-model.md#ordering-chronology-is-sacred-d17)).

| Region | Content |
|---|---|
| Header | Session #, day, first–last time, duration, set count |
| **Slot boxes** | One per required slot, each with its lift, a ✓ / ✗ and a **mini rung track** (D25). For recovery sessions this is replaced by the **active-recovery banner**. |
| Gate row | The other finish requirements (T2) and the standing goals, as chips |
| Lines | Time · phase tag · exercise · compact sets (`3 × 6 @ 45 kg`) · a `PASS 3×6` chip when a rung passed · the warm-up ↔ working override link (T2/T3 only) |
| Totals | Working sets, working volume, warm-up volume (separately), clocks reset |
| Actions | Finish (state from the gate) / Finish as active recovery · Keep going |

## Standing-goal card

Styled after the Dawnwalker skill card. Header: `EVERY SESSION` plus diamonds counting completed rows. Title: plain name (D26). Rows: ◇ / ◆, the goal text, and a right-hand detail in brackets (the exercise and rung that passed it, `via T1 #n`, or what's needed). Completion: the row's diamond pops and a gold sweep crosses it. When the whole card completes, the border flares, the title glints, the diamonds light up in sequence, and a `COMPLETE` band opens from the centre.

The same card layout is reserved for the future **Missions** feature (function-by-function rows).

## Week board

The home calendar strip (`_week_board.html`), redesigned (D27).

| Element | Content |
|---|---|
| Day glyph | `training`: a mini pillar pair (two small rings in the slot groups' colours, filled once that slot has a set, D60) · `recovery`: one dashed green ring, `REC` · `cardio`: an orange dot · rest: a faint dot |
| Header counters | Sessions n / target · recovery n (separate, D16) · streak (sessions, D72) |
| **Coverage grid** | One row per cycle group, one column per day. A dot marks a day that group's clock was reset. The line between dots is solid when the gap is within the threshold and dashed red when it went over. |

## Home (D72–D74)

Gym section, in order: **Today's session** · **Recovery** · **This week** · **Weekly summary** · **Close to mastery**; the full accumulation grid folds behind *All ladders* at the bottom.

| Panel | Content |
|---|---|
| Today's session | `today_session_card()`: the plan's groups or the cycle's pick; per group its lift (plan, else rotation), *due · 52h* / *new* / *20h ago*, *recovered* / *ready 4:59pm*; Start (or Resume) → `/train`; once finished, a one-line summary. |
| Weekly summary | Gym target = 4-week pace (`gym_target()`); the streak in sessions (`cycle_streak()`, gap ≤ 3 days). Monday with nothing logged: last week, dimmed. |
| Close to mastery | `close_to_mastery()` over the accumulation seed: fewest passes to go on the rung in progress at the current weight; pips (cyan = banked) and a ladder strip (gold mastered, cyan current, dim started, empty ahead). |
| Macro cards | Ring = how much; big number = how much is left; bar = pace (tick at the expected share, 07:00–21:00 linear) with *on pace* / *n behind pace* / *n ahead*. |
| Today's food | Empty day: *Log <meal>* for the time of day plus chips for the rest; opening one shows only that section. |
| Header weight | Last weigh-in as placeholder, 14-day sparkline, change vs ≥ 7 days earlier (`weight_trend()`). |

## Cockpit skin (D65–D67)

The same session as classic, laid out as instruments. `/train?ui=cockpit` sets the `train_ui` cookie, and `?ui=classic` clears it. Files: `templates/train_cockpit.html` (extends `train.html`), `static/js/train_cockpit.js`, `static/css/train_cockpit.css`. The core (`_train_core.html`) is shared and the skin only wraps its renderers (`renderAll`, `renderCard`, `openExercise`, `logSet`, `cyFinished`, `renderPicker`).

- **Dashboard (the hub):** header (date · cycle, the groups, LIVE · sets), **W-01 cycle clocks** (one arc per group: hours since its last T1, notches at the threshold, `#1/#2` for today's slots), **W-02 skeleton** (the real pillars + triangle, with **Up next** under it), **W-03 accumulation sequencer** (tally cells per lift in the flow, "+N passes today"), **W-04 recorder tape** (the last 14 sessions as blocks on a time axis, today's sets as ticks, a NOW line), **W-05 function bus** (movement patterns, sets this week, recency).
- **The deck:** the exercise card lives in a bottom sheet. Opening an exercise raises it; dragging the grabber or the card head drops it to a pill above the footer. Springs: open at response .4 (damping .86 after a flick, 1 otherwise), close at .3 critically damped; velocity handoff and momentum projection; rubber-band past the top; a flick or 45 % travel closes it.
- **Channels (D65):** a strip above the card: a tab per channel (role, short name, today's sets as dots, ✓ when logged this round), `+ CH`, and the round counter.
- **Staircase (D67):** above the rung row in the deck; the tally row is hidden there.
- **Colour:** cockpit re-points the theme tokens (`--accent` #8fd0ff ice blue for state, `--gilt` gold for earned only); group colours as everywhere else.
