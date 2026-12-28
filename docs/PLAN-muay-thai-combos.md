# Plan — Muay Thai combo library and drill workouts

**Status:** concept · wireframes in `docs/wireframes/muay-thai-combos/` · captured from a Q&A on 20 Dec 2026

---

## 0. Where things stand

Bagwork lives under Cardio → Muay Thai (see `PLAN-muay-thai-logger.md`). Combos are plain `gym_exercises` rows in the
`muay_thai_bag` function (`Freeflow`, `1 2 3`, `1 2 rear roundhouse`), tracked as `time`. Tapping a combo opens the round timer.
It counts down from 5:00, cues three beeps, then counts up as overtime. Rest is 1:00, and the *Next round* pills sit underneath.
Each round logs one `gym_progression` row with `duration_s`.

So the app knows a combo's **name** and **how long you've drilled it**. It doesn't know what the combo *is* (its strikes), where
you learned it, how well you know it, or what to drill next.

---

## 1. The vision (from the Q&A)

| Question | Answer |
| --- | --- |
| What a combo holds | **Structured strikes**, **where I learned it** (class/coach, date, note, video link), **tags** |
| Building an X-min workout | **Pick the mode each workout** |
| Modes on offer | **Focus** (one combo per round) · **Callout** (a new combo called every N s) · **Ladder** (built strike by strike) · **Freeflow + calls** |
| What gets suggested | **Newly learned** · **Spaced repetition** · **Theme of the day** |
| How the combo reaches you on the bag | **Huge on-screen text** · **Spoken callouts** · **Strike icons** |
| 3D model | A mannequin performs the combo on the **detail page**, as a **pre-round preview**, **looping during the round**, and as **next-up during rest** |
| Timing | Learned from **videos of pros** doing the combo |
| Entry after class | **Strike pad builder** + **typed shorthand** |
| Knowing a combo is sticking | **One rating per combo at the end of the session** |

---

## 2. Data

### 2.1 Strike vocabulary (fixed, code-owned)

Orthodox by default: **lead** is the left side. A per-combo `stance` flag mirrors everything for southpaw.

| Code | Strike | Side | Limb | Callout |
| --- | --- | --- | --- | --- |
| `1` | Jab | lead | hand | "jab" |
| `2` | Cross | rear | hand | "cross" |
| `3` | Lead hook | lead | hand | "hook" |
| `4` | Rear hook | rear | hand | "rear hook" |
| `5` | Lead uppercut | lead | hand | "upper" |
| `6` | Rear uppercut | rear | hand | "rear upper" |
| `LK` / `RK` | Lead / rear roundhouse (body) | lead / rear | leg | "kick" / "rear kick" |
| `LLK` / `RLK` | Lead / rear low kick | lead / rear | leg | "low kick" / "rear low" |
| `LT` / `RT` | Lead / rear teep | lead / rear | leg | "teep" / "rear teep" |
| `LKN` / `RKN` | Lead / rear knee | lead / rear | knee | "knee" / "rear knee" |
| `LE` / `RE` | Lead / rear elbow | lead / rear | elbow | "elbow" / "rear elbow" |
| `CHK` | Check | lead | defence | "check" |
| `SLP` | Slip | — | defence | "slip" |

The shorthand parser accepts these codes in any case, separated by spaces, commas or `›`, plus aliases
(`jab`, `cross`, `hook`, `teep`, `rk`, `rear kick`, `knee`…). Anything it doesn't recognise stays highlighted
until it's fixed.

### 2.2 New table `mt_combos` (1:1 with the existing exercise row)

Keep each combo as a `gym_exercises` row in `muay_thai_bag`, so logging, history, the outbox, back-dating and undo stay unchanged.
Put the new facts in a side table keyed by `exercise_id`:

| column | type | notes |
| --- | --- | --- |
| `exercise_id` | int PK → `gym_exercises.id` | |
| `strikes` | text (JSON array of codes) | `["1","2","RK"]` |
| `stance` | text | `orthodox` · `southpaw` |
| `learned_at` | date | |
| `source` | text | "Tue night class", "Kru's pads", "YouTube" |
| `note` | text | |
| `video_url` | text | Optional. Feeds the timing pipeline |
| `tags` | text (JSON) | `counter`, `boxing`, `kicks`, `clinch`, `elbows`, `southpaw`… |
| `timing_ms` | text (JSON) | Gap before each strike, in ms. Null means default rhythm |
| `timing_source` | text | `default` · `video:<n clips>` |
| `srs_level` | int 0–5 | New · Learning · Shaky · Solid · Sharp · Owned |
| `srs_due` | date | |
| `srs_interval_d` | real | |

The existing name (`1 2 rear roundhouse`) stays as the display label. If it's left blank, the label is generated from the strikes.

### 2.3 Session plan

The live timer state already lives in `sessionStorage`. A planned workout is just its round list:
`[{mode, combo_ids, round_s, rest_s, calls:[{t, combo_id, prefix}]}]`. Each round logs one `gym_progression` row against
its **primary** combo, the same as today. Callout and freeflow rounds log against Freeflow, and the combos that were called go in `notes`.

---

## 3. Suggestions

The lineup for an X-minute workout is the top-N by this score, where N is the number of rounds (or the number of call slots):

```
score = overdue_days × 1.0              (from srs_due; 0 if not due)
      + new_boost                        (+6 for the first 10 days after learned_at, tapering to 0)
      + (5 − srs_level) × 0.6            (shaky combos edge ahead)
      + theme_match × 4                  (tag or limb match with today's theme)
```

Each suggested combo carries a one-line **why** chip: *New · learned Thu*, *Due · shaky*, *Overdue 6 d*, *Kicks theme*.
You can swap or reorder anything before you start.

## 4. Spaced repetition (rated once, after the session)

| Rating | Level | Next due |
| --- | --- | --- |
| **Crisp** | +1 (max 5) | interval × 2.2 (first time: 3 d) |
| **OK** | unchanged | interval × 1.3 (min 2 d) |
| **Sloppy** | −1 (min 1) | tomorrow; interval resets to 1 d |

Only combos that were drilled in the session get rated. A combo that's never rated still decays: it becomes due once its interval passes.

## 5. Modes

| Mode | What a round does | On screen / spoken |
| --- | --- | --- |
| **Focus** | One combo for the whole round | Combo stays up the whole time. The mannequin loops. The voice says it once at the bell, then every 30 s |
| **Callout** | A new combo every N s (default 20 s), from the lineup | Each call flashes or slams in and is spoken |
| **Ladder** | One combo, built up strike by strike across the round (`1` → `1 2` → `1 2 RK`), then the full combo until the bell | The next strike lights up as it's added |
| **Freeflow + calls** | Your own work, with a surprise call every 25–60 s | "FREEFLOW" at rest. A call interrupts for one rep |

The round length and rest still come from the existing per-device settings (`train_mt_len`, rest default).

## 6. The 3D mannequin

- **Runtime:** three.js (vendored, no CDN), a procedural capsule figure (hips, spine, chest, head, two-segment arms and legs, gloves).
  Each strike is a key pose. A strike plays as guard → impact → guard, with ease-out on the way in and ease-in-out on the way back.
  A combo chains the strikes, with gaps from `timing_ms`.
- **Where it appears:** combo detail (orbit, 0.25× / 0.5× / 1×, loop), the get-ready preview before the bell, a loop during the round, and next-up during rest.
- **Timing from pro video (offline, later phase):** `tools/mt_timing.py <video> <combo_id>` runs MediaPipe Pose. It finds the peak
  wrist or ankle velocity for each strike in order and writes `timing_ms`. When there are several clips, it takes the median gap.
  The pro's skeleton isn't replayed: single-camera depth is too noisy, so only the **rhythm** is carried over.

## 7. Open questions

1. Should Callout and Freeflow rounds also log time against each combo that was called (pro-rated), or only against Freeflow?
2. Should combo mastery use the gold "earned" language from `motion-and-aesthetics.md` (gold = Sharp/Owned only)?
3. Southpaw: a per-combo flag (proposed), or a global stance setting that mirrors everything?
4. Which of the five concepts (or which mix of their pieces) moves forward?

---

## 8. As built (20 Dec 2026)

- **/train/muay-thai** is concept 03 (Sak Yant · Practice), `templates/muay_thai_yant.html`. Concept 05 (Quick Dial) lives at **/train/muay-thai/quick**. Both share `static/mt/` (engine, mannequin, strikes) and `gymtracker/mt_routes.py`.
- Default practice is **halves**: 3:00 rounds and 1:30 rest. Each 90 s half is one combo, logged as its own `gym_progression` row with the real seconds worked. A new (level 0) combo is built strike by strike in its first half, and every other combo is held. 2:00 rounds give one 120 s half; 5:00 rounds give 90 + 90 + 120.
- The clock runs on wall-clock time. After the screen sleeps it catches up through every phase it missed, logging silently, then speaks the current call (B85). A muted looping video keeps an iPhone awake over plain http, since the wake lock needs https.
- The combo bank is topped up to 15 by `migrations/migrate_mt_combos.py`, which is idempotent and backs up the DB first.
- Bugs B84–B97 are pinned in `tests/test_mt_regressions.py`, `tests/js/mt_engine.test.js` (run by `tests/test_mt_engine.py`) and `tests/browser/test_muay_thai.py`.
- **22 Dec 2026:** a reload mid-practice offers resume / end & rate / leave it, paused at the saved second (B103, D75). Combo names written with `·` or the app's short labels now parse (B102).
