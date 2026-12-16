# Workout logic

The specification for how `/train` thinks: how a session is shaped, how each logged set is classified, when something counts as done, and what gets recommended next. **These docs are the source of truth.** When the code or a wireframe disagrees with them, either fix the code or update the doc first.

| | |
|---|---|
| **Active program** | `cycle`: the 48-hour cycle (`CYCLE_HOURS`) |
| **Planned program** | `ppl`: push / pull / legs (stub only) |
| **Status** | **Implemented** (3 Nov 2026): `gymtracker/accumulation.py`, `gymtracker/programs/`, `/train` (`static/js/train_cycle.js`, `static/css/train_cycle.css`), home week board. Tests: `tests/test_cycle_40h.py`. Not yet built: the PPL program and a program switcher UI. |
| **Wireframe** | [`docs/wireframes/train-phase-bar.html`](../docs/wireframes/train-phase-bar.html) (v3) |
| **Last updated** | 7 Nov 2026 |

## Layout

```
logic/
├─ README.md                    ← this file: layering, glossary, status
├─ DECISIONS.md                 ← every decision, dated, with the question it answered
├─ shared/                      ← true for EVERY program; programs may not override these
│  ├─ exercise-model.md         ← groups, functions, tiers, tracking types
│  ├─ set-accumulation.md       ← schemas, rungs, passes, mastery (the progression system)
│  ├─ session-model.md          ← training day, ordering, session kinds, what is stamped at finish
│  ├─ fatigue.md                ← load per group, effort, systemic load, learned recovery, spikes
│  ├─ motion-and-aesthetics.md  ← the reward ladder: every animation, its trigger and intensity
│  └─ ui-components.md          ← reusable visual components and how programs bind to them
└─ programs/
   ├─ PROGRAM-INTERFACE.md      ← the contract a program implements
   ├─ cycle/                ← the cycle, CYCLE_HOURS apart (active)
   │  ├─ README.md              ← philosophy, session shape, config
   │  ├─ cycle-clock.md         ← the cycle clocks and T1 recommendation
   │  ├─ session-flow.md        ← start → plan → in-session → finish, picker scoping
   │  ├─ classification.md      ← set → phase rules, with worked examples
   │  └─ completion-and-goals.md← phase completion, finish gate, standing goals, active recovery
   └─ ppl/
      └─ README.md              ← stub: what PPL must define
```

## Layering: engine → program → shared

```
profile ──▶ ENGINES['scheme']          (existing registry in app.py: routes, nav, home partial)
              └─▶ program: cycle_40h | ppl   (NEW: user-switchable; decides the logic on /train)
                    └─▶ shared/*          (exercise bank, set accumulation, sessions, UI components)
```

- **Engine** (existing, `ENGINES` in `gymtracker/app.py`) decides *which surfaces exist* for a profile. `scheme` is Arjun's and `ladder` is Gayathri's. It doesn't change here.
- **Program** (new) decides *how a scheme session is run*: which groups are the focus, what the phases are, what "done" means, what's recommended. Both programs use the same `/train` route, exercise bank, accumulation and UI components. Only the rules and the bindings differ.
- **Shared** rules hold no matter which program is active. A set's rung passes, for example, never depend on the program.

### Switching programs

- Stored per profile: `profiles.training_program` (`'cycle'` by default; rows written before
  D55 say `cycle_40h`, which `programs.LEGACY_KEYS` still resolves).
- Switching takes effect from the **next** session. A session in progress keeps the program it started with.
- History never reclassifies. At finish (or at the 4 AM rollover), each session stamps its `program`, its `kind`, and every set's `phase` (see [session-model](shared/session-model.md#stamped-at-finish)). Old receipts therefore keep showing the logic they were trained under.
- Shared state carries across a switch: rung passes, mastery, recency and the cycle clocks all come from raw sets, not from program state.

## Glossary

| Term | Meaning |
|---|---|
| **Group** | A muscle group in the bank: chest, back, legs, shoulders, arms, core (+ cardio, handled separately). |
| **Function** | A movement pattern inside a group, e.g. chest *Press* or *Fly*. Comes from `gym_functions`. |
| **Tier** | An exercise's role. T1 = primary compound, T2 = supporting, T3 = accessory, T4 = Fa Jin primer. See [exercise-model](shared/exercise-model.md). |
| **Schema** | An exercise's accumulation ladder: a range of sets × a range of reps (or seconds). Set by tier. |
| **Rung** | One prescription in a schema, e.g. `3×5`. |
| **Pass** | One training day on which a rung's full prescription was met at one weight. |
| **Mastered** | A rung with ≥ 3 passes (T1) or ≥ 5 passes (T2/T3) at a weight. |
| **Phase** | The role a logged set played in *this* session: `warm`, `fj1/fj2`, `t1a/t1b`, `t2`, `goal:<group>`. Set by the program's classification. |
| **Slot** | A required position in the session: T1 #1 and T1 #2 in `cycle`. |
| **Plan** | The day's chosen groups and lifts, picked on the start screen. It seeds recommendations but never constrains logging. |
| **Standing goal** | A bonus target that applies every session (SH / AR / CO in `cycle`). It never blocks Finish. |
| **Active recovery** | A session with lifting sets but no T1. |
| **Training day** | Melbourne local date with a 4 AM rollover. |
