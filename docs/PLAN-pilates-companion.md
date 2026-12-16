# PLAN: Pilates companion

| | |
|---|---|
| **Status** | Planning. Wireframe: [`docs/wireframes/pilates-companion.html`](wireframes/pilates-companion.html) (v1, awaiting approval) |
| **Owner** | Arjun · built with Claude |
| **Date** | 3 Nov 2026 |
| **Touches** | `gymtracker/pilates_routes.py`, new `gymtracker/pilates_db.py`, new `gymtracker/pilates_progress.py`, `templates/pilates/*`, new `static/js/pilates_session.js` and `static/css/pilates.css`, new `migrations/migrate_pilates_companion.py`. Shared files are touched only where noted (§ 7). |

## 1 · Why

Pilates today is a static checklist. A routine is a list of exercises with springs written as text ("2x red, 1x blue"), and saving records done or not done. That means:

- Exercises live **inside** a routine, so a move that shows up in three videos is written down three times.
- Springs are a string, so nothing can progress.
- No sets or reps are recorded.
- There's no step-by-step flow, and nothing tells you what to change between moves.
- New routines can only be added by editing the seed in `database.py`.

**How it's used:** Arjun follows **YouTube reformer videos** and writes down the moves from each one. Routines come from different videos over time. The companion sits on the phone beside the video. It shows the setup for the current move, the springs to put on, a one-tap set log, and what to change before the next move.

## 2 · Answers that shape this (3 Nov 2026)

| Question | Answer | Consequence |
|---|---|---|
| Spring system | **Balanced Body**: red, green, blue, yellow | Default palette red 100 / green 75 / blue 50 / yellow 25 (relative), editable |
| How pilates is done | Follows **YouTube videos**; routines from different videos | A routine has a video source; moves can store their start time in the video; the library is deduplicated across routines |
| Progression | **Gym rung ladder** | Reuse the rung / pass / mastery grammar from `logic/shared/set-accumulation.md`, with spring settings in place of kg |
| v1 scope | Wireframe first · in-app editor · **open to Gayathri** | This doc plus a wireframe come before code; moves and routines can be edited on the phone; per-profile progress |

## 3 · Data model (additive migration)

The old tables stay, so `/sessions/<id>` keeps working for anything logged before. The migration backs up `tracker.db` first, is idempotent, and runs with the app stopped (same pattern as `migrate_muay_thai_under_cardio.py`).

```
pilates_springs         id, colour_key, label, hex, rel_load (int, 25 = yellow), on_machine (count), sort_order
pilates_moves           id, name, area (legs|glutes|core|arms|back|full|stretch), tracking (reps|time),
                        setup_json {position, feet, knees, back, hands, footbar, headrest, straps},
                        cues, default_springs_json {red:2, blue:1}, harder (heavier|lighter),
                        default_sets, default_reps | default_secs, archived
pilates_move_variants   id, move_id, key ('hard'), label, setup_json, cues, springs_json   -- "Hard version"
pilates_routines        (existing) + source_url, source_title, source_channel, duration_min
pilates_routine_moves   routine_id, move_id, ord, video_ts_s, springs_json?, sets?, reps?/secs?  -- per-video overrides
pilates_sessions        (existing) + profile_id, started_at, finished_at, status (open|finished)
pilates_sets            id, pilates_session_id, move_id, variant, set_no, springs_json, load (derived),
                        reps | secs, recorded_at, client_id UNIQUE, client_ts
pilates_progress        profile_id, move_id, variant, next_springs_json   -- the accepted step-up (D31 analogue)
```

- **Springs are structured counts**, e.g. `{"red":2,"blue":1}`. `load` is the sum of `rel_load × count`, so 2 red + 1 blue = 250.
- **Library is shared, progress is per profile.** Both profiles see the same moves and routines, while sets, passes and step-ups are keyed by `profile_id`.
- **Seed migration:**
  - The 3 Footwork Squats moves are copied over, and "2x red, 1x blue" is parsed into `{red:2, blue:1}`.
  - Glossary entries that describe a movement become moves, keeping their text: Calf Raise, Wide Squat, Sit Up Hold, Strapped Squat, Straight Leg Hamstring Curl, Inner Thigh Stretch, Seated Straight-Arm Row, Open Elbows Upper Back Row, Cross Raise, Cable Fly, Lateral Stretches.
  - Tabletop, Hundreds and Legs Locked stay in the glossary as positions.
  - "Hard mode" text is split into a `hard` variant.

## 4 · Spring progression

### 4.1 The load ladder

Every spring combination the machine allows is ranked by total load. Settings with the same load (1 green = 1 blue + 1 yellow) collapse into one **step**, and the step is shown with the fewest springs. Stepping **up** means one step towards harder, which is heavier springs for most moves and **lighter** for moves marked `harder = lighter` (most core and stability work, where less spring means less support).

### 4.2 Rungs, passes, mastery (shared grammar, pilates schema)

| Tracking | Schema | Rungs (volume order) |
|---|---|---|
| reps | 1–3 sets × 8 / 10 / 12 reps | 1×8 1×10 1×12 2×8 2×10 2×12 3×8 3×10 3×12 |
| time | 1–3 sets × 30 / 45 / 60 s | 1×30 1×45 1×60 2×30 … 3×60 |

- **A pass** is one training day on which the rung's full prescription was met at **one spring step** (sets at different steps never combine). This is the shared rule with springs in place of kg.
- **Variants progress separately:** the Hard version is its own ladder.
- **Suggested rung on opening a move:** the same as D32, at the move's working step.
- **Step-up offer** (proposal PP2): when the **target rung** (the routine's prescription, e.g. 1×10) is mastered at a step, the recap offers the next step up, or two steps. The choice is stored in `pilates_progress.next_springs_json` and pre-fills the next session.

## 5 · Screens (see wireframe)

1. **Routines.** Cards show the video source (channel, length), the number of moves and when it was last done. **+ Add from video**: paste a YouTube URL, name it, then add moves from the library or create them, with a timestamp for each.
2. **Session start.** The moves in order, each with its springs and video time, the springs needed for the first move, an **Open video** button, and **Start**.
3. **Move card**, one per screen:
   - The step counter (n / N), the move name and a **▶ 4:12** link to that point in the video.
   - The **springs as coloured coils**, editable with ±.
   - The setup grid and cues, and the Standard/Hard toggle.
   - The **rung track** at this step, with the suggested rung.
   - Set dots, a rep stepper and **Log set**. The button reads `CLINCHES 1×10` when this set would complete a new pass.
4. **Changeover.** After the target sets, the next card opens with what to change first: a springs diff (`−1 blue · +1 red`), setup changes (footbar, headrest, straps on/off) and the next move's video time. Logging a set on the next move clears it. There's no Next button except **Skip** (stays within D9).
5. **Finish recap.** For each move: springs, sets, any new tally strokes, any MASTERED cells, and the **step-up offer**. It reuses the L1–L4 reward ladder in `logic/shared/motion-and-aesthetics.md`, scaled down: L4 is kept for a step-up only.
6. **Library and editor.** A move list filtered by area with search. The move editor has the setup fields, cues, default springs (tap coils), tracking type, harder direction and Hard variant. The routine editor reorders moves and sets their timestamps and per-routine overrides.
7. **History.** The session detail lists sets with springs. Each move page shows its rung tracks for every step used.

## 6 · Build order

| # | Step | Done when |
|---|---|---|
| 0 | Wireframe approved | Arjun signs off on `pilates-companion.html` |
| 1 | Migration + spring parser + `pilates_db.py` | `tests/test_pilates_migration.py` covers parse, idempotency and seed counts |
| 2 | `pilates_progress.py` (ladder, rungs, passes, step-up) | `tests/test_pilates_progress.py`: step collapsing, lighter-is-harder, pass rules mirror the gym tests |
| 3 | Session API + guided player (`pilates_session.js`, outbox with `client_id`) | Log, undo and skip work offline; a set lands once |
| 4 | Library and routine editor | Add a routine from a URL end to end on a phone |
| 5 | Recap, history, `logic/pilates/` docs, DECISIONS entries | Session detail shows sets; decisions are logged |
| 6 | Gayathri access | Profile 2 reaches `/pilates` from her Train tab in her light theme |

## 7 · Shared-file changes (kept minimal, cycle-40h WIP is uncommitted)

- `gymtracker/app.py`: add `'pilates.'` to the `ladder` engine's `blueprint_prefixes` and a Pilates entry on her Train surface. The route guard `_guard()` moves from "profile 1 only" to engine-based.
- `gymtracker/database.py`: `init_db()` calls `pilates_db.ensure_schema()`. The pilates helpers move out to `pilates_db.py`, and `get_pilates_session` keeps its name.
- Week board and heatmap: no change, because the dual-write to `sessions (type='pilates')` stays.

## 8 · Open proposals (confirm with the wireframe)

| # | Proposal | Default if no answer |
|---|---|---|
| PP1 | Machine inventory for the ladder: **3 red, 1 green, 1 blue, 1 yellow** | Editable on the springs screen |
| PP2 | Step-up trigger = **target rung mastered** at a step, mastery = **3 passes** (like T1, since a given move comes round rarely) | As stated |
| PP3 | Rep schema 1–3 × 8/10/12 and time schema 1–3 × 30/45/60 s for every move (no tiers in pilates) | As stated |
| PP4 | Video link opens YouTube at the timestamp (`&t=`), with no embed in v1 (the video usually plays on another screen) | Link only |
| PP5 | Rest timer and hold timer left out of v1 (the video sets the pace) | Out |
| PP6 | One pilates session per video run; two videos in a day make two sessions | As stated |
