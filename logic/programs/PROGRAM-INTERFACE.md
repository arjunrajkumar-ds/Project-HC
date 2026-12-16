# Program interface

A **program** decides how a scheme-engine session runs. `cycle` is the first. `ppl` will be the second. Each one implements the contract below. Everything it needs beyond that comes from the shared services.

## Rules every program must follow

1. **Pure.** Every function is deterministic, given the ordered set list, the day plan and a history snapshot. There's no hidden client state (the old `sessionStorage` stage state goes away).
2. **Only reflects what's logged** (D9). Nothing advances without a logged set, apart from explicit skip and override actions, which are themselves stored.
3. **Chronology is an input** ([session-model](../shared/session-model.md)). The same sets in a different order can classify differently.
4. **Shared rules are read-only.** A program may *ask* whether a rung passed, but never redefines a pass.
5. **Stamped at finish.** The program's output (phases, kind) is written to the session so history is stable.

## Contract

```python
class Program(Protocol):
    key: str                     # 'cycle' | 'ppl'
    label: str                   # shown in settings
    config: ProgramConfig        # constants (see each program's README)

    # ── before the session ────────────────────────────────────────────
    def recommend(self, now: datetime, history: History) -> Recommendation:
        """What to train today: ranked focus groups and a suggested lift per slot."""

    def make_plan(self, picks: list[str], lifts: dict[str, int] | None) -> DayPlan:
        """Persisted to gym_sessions.plan_json. Seeds names; never constrains logging."""

    # ── during the session ───────────────────────────────────────────
    def classify(self, sets: list[Set], plan: DayPlan) -> list[PhaseTag]:
        """One tag per set, same order. Applies phase_override first."""

    def phase_state(self, tagged: list[TaggedSet], plan: DayPlan) -> PhaseState:
        """Per phase/slot: sets, passes, done | skipped | n/a | pending, display name."""

    def finish_gate(self, state: PhaseState) -> Gate:
        """ready: bool, missing: list[str]. Drives the Finish button and confirmation copy."""

    def standing_goals(self, tagged, plan) -> list[Goal]:
        """Bonus targets. Never part of the gate."""

    def picker_scope(self, state, plan) -> PickerScope:
        """Which exercises the 'Change exercise' sheet lists up front; the rest via search."""

    # ── at finish ────────────────────────────────────────────────────
    def session_kind(self, tagged) -> Literal['training', 'recovery', 'cardio']:
        """Usually the shared rule; a program may only make it stricter."""

    ui: UIBindings
```

## Shared services a program may call

| Service | Provides |
|---|---|
| `bank` | Exercises with tier, group, function, tracking type, engagement (`get_gym_bank_grouped`) |
| `accumulation.day_passes(ex, sets)` | Rung passes for one exercise on one day ([set-accumulation](../shared/set-accumulation.md)) |
| `accumulation.history(ex)` | Banked passes per weight, working weight, you-are-here |
| `recency.hours_since(group, tier=None)` | Hours since the last set matching the filter (needs `recorded_at` precision, not days) |
| `recency.rotation(group, tier)` | Exercises ordered least-recent first (never logged first) |
| `session.ordered_sets(day)` | The canonical chronological list |

## UI bindings

How a program fills the [shared components](../shared/ui-components.md):

| Component | Binding the program supplies |
|---|---|
| Group clock | `groups`, `hours` source, `threshold_h`, rank |
| Pillars tracker | Pillars (one per slot): inner/middle/outer layer sources; side columns; standing-goal strip |
| Rung track | Which exercises show one (e.g. slot lifts) |
| Receipt | Slot boxes, gate row, phase tag labels and colours |
| Standing-goal card | Goal rows |
| Week board | Day glyph from `kind` and slots; coverage grid rows |

## Where it lives in code (proposed)

```
gymtracker/programs/
├─ __init__.py          # PROGRAMS = {'cycle': Cycle40h(), 'ppl': ...}; get_program(profile)
├─ base.py              # Protocol + dataclasses (DayPlan, PhaseTag, PhaseState, Gate, Goal)
├─ cycle_40h.py
└─ ppl.py
gymtracker/accumulation.py   # shared: rungs(), day_passes(), history()
```

`get_live_session_state()` calls `program.classify` / `phase_state` / `finish_gate` / `standing_goals` and ships the results to the template. This replaces `_stage_for()` and the client-side `stageState()`.
