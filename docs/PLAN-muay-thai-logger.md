# Plan — Dedicated Muay Thai logger behind the Cardio button

**Status:** ✅ implemented 2026-11-18 (see §7 for what changed from the proposal) · **Scope:** small data migration + one new screen in `train.html`

---

## 0. Where things stand

Muay Thai sits under Cardio as the function `cardio / muay_thai` (see `PLAN-muay-thai-under-cardio.md`).
Tapping **Cardio** opens the picker scoped to the cardio group, which lists every exercise flat under
two headings:

```
MACHINE / STEADY-STATE   Rowing · Treadmill · Stairmaster · Cycling · Swimming · Running
MUAY THAI                3 Minute Bagwork · 10/20/30/40 · 300/30/30/3 · Medicine Ball Bent-Over Slams
```

Picking a drill makes it the current exercise on the main card, exactly like a lift.

| id | name | tracking | logged sets |
| --- | --- | --- | --- |
| 50 | 3 Minute Bagwork | `time` (`target_s` 180) | **2** (3 Oct: 180 s, 4 Oct: 320 s) |
| 51 | 10/20/30/40 | `reps` | 0 |
| 53 | 300/30/30/3 | `reps` | 0 |
| 52 | Medicine Ball Bent-Over Slams | `weight_reps` | 0 |

Everything downstream (no rest timer, no Fa Jin, no phase, the cycle program's `cardio` session kind,
"N min cardio" in the status line and summary, fatigue exclusion) keys off `muscle_group = 'cardio'`.
**Keeping every Muay Thai exercise in the `cardio` group means none of that has to change.**

---

## 1. What changes for you

1. **Cardio** opens as now, but the Muay Thai heading and its four rows are replaced by **one Muay Thai
   button** (with a "today" count, e.g. *4 rounds · 2 drills*).
2. That button opens a **Muay Thai screen** (full-height sheet) with two areas:
   - **Conditioning**: the drills, each with today's logged sets, logged right on this screen.
   - **Bagwork**: a **Freeflow** button, then the combo list (`1 2 3`, `1 2 rear roundhouse`, plus
     whatever you add later).
3. Tapping Freeflow or a combo opens a **round timer** over everything: the combo name in big type,
   a 3:00 countdown, Start / Pause / Stop & log. When the round ends it beeps and then counts overrun.
   Stopping logs the seconds actually worked as one round against that combo.
4. After logging a round: **Next round** (same combo, optional 1:00 rest countdown first) or **Done**
   (back to the Muay Thai screen).

---

## 2. Data

### 2.1 Split the function into two

The bank is two levels (`muscle → function → exercise`), so the two areas become two functions:

| key | label | sort | holds |
| --- | --- | --- | --- |
| `muay_thai` *(existing)* | MT · Conditioning | 1 | 10/20/30/40, 300/30/30/3, Med Ball Slams (no moves) |
| `muay_thai_bag` *(new)* | MT · Bagwork | 2 | Freeflow + combos |

Keeping the existing key for conditioning means those three drills don't move at all.

### 2.2 Exercises

| id | name | change |
| --- | --- | --- |
| 50 | 3 Minute Bagwork → **Freeflow** | rename, move to `muay_thai_bag`, sort 0. **Keeps its 2 logged sets.** |
| new | **1 2 3** | `time`, tier 3, `{"target_s":180}`, sort 1 |
| new | **1 2 rear roundhouse** | `time`, tier 3, `{"target_s":180}`, sort 2 |

Each round is one `gym_progression` row with `duration_s`. That's the shape timed sets already
use, so history, the outbox, back-dating, undo and the summary all work unchanged.

### 2.3 Adding combos later

**Manage databank → Cardio → MT · Bagwork → add exercise**, tracking type *Time*. No code change.
The Muay Thai screen reads the function; it has no hardcoded list. (The databank can't set
`target_s` today, so the round timer defaults to 3:00 on its own and doesn't depend on it.)

### 2.4 Migration

`migrations/migrate_muay_thai_bagwork.py`, following the existing pattern: refuse if `tracker.db`
is missing, timestamped backup, `INSERT OR IGNORE` for the function and the two combos, `UPDATE …
WHERE id = 50` for the rename/move, relabel `muay_thai`, print a verification table. It's idempotent,
and you run it with the app stopped.

---

## 3. Front end (`templates/train.html`)

| Piece | Change |
| --- | --- |
| `pickResults()` browse branch | In cardio scope, render functions whose key starts with `muay_thai` as one **Muay Thai** row → `openMuayThai()`, not as exercise lists. |
| `#mt-sheet` (new) | Muay Thai screen. Two sections built from `BANK` (cardio → `muay_thai`, `muay_thai_bag`). Re-renders after each log. |
| Conditioning rows | Tap a drill to expand an inline logger: reps stepper (plus kg for Slams), *Log*, *Same as last*, today's sets with ✕ to remove. |
| `logSet()` | Small refactor: take `reps` / `weight_kg` from `extra` when provided, instead of always reading `#ws-r` / `#ws-w`. Otherwise the inline logger would collide with the main card's inputs. Existing callers are unchanged. |
| `#mt-timer` (new) | Full-screen round timer. Uses wall-clock timestamps (`Date.now()`), so a locked phone doesn't drift and the timer survives a re-render. Asks for a **Screen Wake Lock** while running. Reuses `beepCue()`. Round length chips **2:00 / 3:00 / 5:00**, remembered per device. |
| Logging a round | `logSet(id, 'time', {duration_s})`: same outbox, optimistic row and back-date handling as everything else. No rest timer (cardio). |
| Summary sheet | The Cardio line already totals minutes. Add a sub-line for Muay Thai: *Bagwork 4 rounds · 12 min · Conditioning 3 sets*. |

The main card is unaffected. Muay Thai logging doesn't change `CURRENT`, so closing the sheet puts
you back where you were in the lifting flow.

---

## 4. Docs to update

- `logic/shared/exercise-model.md`: the cardio row now has two Muay Thai functions.
- `logic/DECISIONS.md`: new dated entry covering the dedicated logger, the function split and Freeflow keeping the old bagwork history.

---

## 5. Verify

- Migration: run twice; second run is a no-op. `get_gym_bank_grouped()` → cardio has `machine` (6),
  `muay_thai` (3), `muay_thai_bag` (3). Freeflow still has its 2 sets.
- Existing tests: `test_exercise_bank_roundtrip`, `test_train_session_day`, `test_cycle`.
- Headless browser at 414×896 against a **copy** of the DB:
  - Cardio → one Muay Thai row, no flat drill list
  - Muay Thai screen shows both areas. Log 2 sets of 10/20/30/40 and 1 of Slams inline
  - Tap `1 2 3` → timer, 3 s round, beep, overrun, Stop & log → round appears. Next round works
  - Refresh: everything rehydrates, status reads *N min cardio*, the session classifies as `cardio`
  - Console clean

---

## 6. Open questions (answered 2026-11-18)

1. **Conditioning:** log inline on the Muay Thai screen (proposed), or tap through to the normal exercise card?
2. **Timer:** countdown from a round length with a beep (proposed), or a plain count-up stopwatch?
3. **Old "3 Minute Bagwork":** rename to Freeflow and keep its 2 sets (proposed), or leave it separate?
4. **Rest between rounds:** include the optional 1:00 rest countdown + *Next round* (proposed), or just log and return?

**Answers:** 1. inline · 2. countdown from **5:00**, then count **up** until Stop · 3. rename to Freeflow, keep history · 4. rest countdown + next round, same combo or pick a new one.

---

## 7. As built (deviations from the proposal)

- **Round length defaults to 5:00**, not 3:00, and is a ±30 s control rather than 2/3/5 chips. It's remembered per device (`localStorage train_mt_len`). The migration stamps `{"target_s": 300}` on the bagwork exercises, but the timer doesn't depend on it, so combos added in the databank still get 5:00.
- **Overtime:** at zero the clock cues (3 beeps, vibrate where supported) and keeps counting up as `+m:ss` until **Stop & log**. The logged duration is the total time worked, with pauses excluded.
- **Rest:** after each round, a rest countdown (1:00 default, ±15 s, remembered). Below it, *Next round* pills list every bagwork entry, with the last combo marked *same* and pre-selected. **Done** returns to the Muay Thai screen.
- **Round number** is the session's total bagwork rounds + 1, not per combo.
- **Discard** needs two taps (no `confirm()` in this webview). The timer state lives in `sessionStorage` (`train_mt_timer_v1`), so a reload mid-round or mid-rest reopens it. A Screen Wake Lock is held while the timer runs.
- **Summary sheet:** unchanged. The cycle receipt (`cyReceiptHTML`) already lists each round and drill chronologically, so no extra Muay Thai line was added.
- `logSet(id, tt, extra)` takes `extra.inline` with `extra.reps` / `extra.weight_kg`. In that mode it reads no card inputs, leaves the card's Log button and duration timer alone, and refreshes the Muay Thai screen. `renderAll()` also refreshes the screen when it's open.
- Backup of the pre-change template: `templates/train.html.bak-mtlogger-20261118-023733`. DB backup: `tracker.db.bak-mtbagwork-20261118-023930`.

**Verified:** migration idempotent on a copy and live. Existing tests pass (`test_exercise_bank_roundtrip`, `test_train_session_day`, `test_cycle`, `test_train_stage`). Headless pass at 414×896 against a DB copy: Cardio shows one Muay Thai door; inline sets log, remove and undo; a timed round goes into overtime and logs worked seconds; switching combo from rest works; pause is excluded; a reload rehydrates sets and restores a running timer; lifting search doesn't surface combos; no JS errors.
