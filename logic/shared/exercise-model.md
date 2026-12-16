# Exercise model (shared)

What an exercise *is*, independent of program. Programs decide how groups and tiers are *used*. They don't redefine them.

## Groups

| Key | Label | Role in the bank | Notes |
|---|---|---|---|
| `chest` | Chest | Lifting group | |
| `back` | Back | Lifting group | |
| `legs` | Legs | Lifting group | |
| `shoulders` | Shoulders | Lifting group | Has T1 lifts (BB Overhead Press, DB Lateral Raise (heavy)). |
| `arms` | Arms | Lifting group | No T1 lifts. |
| `core` | Core | Lifting group | No T1 lifts. Some exercises are time-tracked. |
| `cardio` | Cardio | **Separate activity** | Never part of a lifting tracker. Reached by its own button. Muay Thai lives here as two functions behind one **Muay Thai** door: `muay_thai` (Conditioning, logged inline) and `muay_thai_bag` (Bagwork: Freeflow + combos, one timed round per set). See D62. |
| `stability`, `muay_thai` | — | Legacy only | Kept so old rows still resolve. No live exercises. |

Source: `_GYM_GROUP_ORDER`, `_GYM_COVERAGE_ORDER` in `gymtracker/app.py`, and `gym_exercises.muscle_group`.

## Functions

A function is a movement pattern within a group (`gym_functions`, keyed by `muscle_group` + `key`). Functions order the picker and drive the coverage drill-down. **No program rule depends on functions** (D14, D25). They're reserved for the future Missions feature.

Snapshot (3 Nov 2026, enabled and non-archived):

| Group | Functions → exercises (tier) |
|---|---|
| Chest | Press: BB Incline Bench (1), DB Bench Press (2), Fa Jin : Pushups (4) · Fly: Weighted Dips (1), Fa Jin : Pec Deck (4) |
| Back | Upper: Trap Bar Pendlay (1), Weighted Chinups (1), Weighted Pullups (1), DB Row (2), Lat Pulldown (3) · Posterior: BB Row (1), Trap Bar Deadlift (1), Weighted Back Extension (2) |
| Legs | Compound: BB Squat (1), DB Bulgarian SS (1), DB Lunges (1) · Quad: Leg Extensions (2) · Hamstring: BB Romanian Deadlift (1), Hamstring Curl (2) · Calf: Calf Raises (2) · Glutes: (empty) |
| Shoulders | Press: BB Overhead Press (1), DB Shoulder Press (2) · Raise: DB Lateral Raise (heavy) (1), Fa Jin : Face Pulls (4) |
| Arms | Biceps: BB Curl, DB Curl, DB Hammer Curl, EZ-Bar 777s, EZ-Bar Curl (all 2) · Triceps: DB Skullcrusher, EZ-Bar 777s, EZ-Bar Skullcrusher (all 2) · Forearms: Dead Hang (2) |
| Core | Flexion: Ab Wheel, Cable Crunch, Decline Weighted Situp, Weighted Leg Raise (all 2) · Isometrics: Front Support, Plank (both 2) |

## Tiers

| Tier | Name | Meaning | Accumulation schema | Default rest |
|---|---|---|---|---|
| 1 | **T1** | Primary heavy compound. The lift the session is built around. | 3–4 sets × 4–6 reps | 180 s |
| 2 | **T2** | Supporting compound or main accessory. | 3–4 sets × 6–8 reps | 120 s |
| 3 | **T3** | Lighter accessory / isolation. | 3–4 sets × 8–12 reps | 90 s |
| 4 | **Fa Jin** | Explosive primer for a muscle, done before its T1. | **Count only**: done at 2 sets, no ladder (D21) | 90 s |

Tier is a property of the exercise, not of the set. What a set *did* in a session is its **phase** (program-defined). A T2 exercise can be a warm-up one day and a supporting T2 the next.

Cardio exercises carry a tier in the bank (3), but the `cardio` group overrides it: cardio is never laddered and never part of a phase.

## Tracking types

| `tracking_type` | Logged fields | Accumulation unit |
|---|---|---|
| `weight_reps` | weight_kg, reps | reps at a weight |
| `reps` | reps (bodyweight) | reps at weight = 0 ("BW") |
| `time` | duration_s | seconds (open question O1) |
| `weight_time` | weight_kg, duration_s | seconds at a weight (O1) |
| `cardio` | duration_s, distance_m, setting | none |

See [set-accumulation](set-accumulation.md) for how each one maps to a schema.
