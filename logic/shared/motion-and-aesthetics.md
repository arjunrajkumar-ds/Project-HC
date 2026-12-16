# Motion and aesthetics (shared)

How `/train` should *feel*: every animation, what triggers it, and how big it is. The goal is that logging a set feels good, that earning progress feels earned, and that rare milestones feel rare. Components are described in [ui-components](ui-components.md). This file covers their motion and look.

## 1 · Principles

1. **Gold means earned.** Gold (`--gilt`) only appears on progress the user has banked: passes, mastery, completed slots, met goals. It's never decoration. Group colours carry identity, and grey carries "not yet".
2. **Intensity scales with rarity.** Logging a set happens about 25 times a session, so it gets a 400 ms flick. Mastering a weight happens a few times a year, so it gets a full ceremony. Never spend a big moment on a common event.
3. **Anticipation, then payoff.** The best dopamine comes just *before* the reward: show what the next set will earn while you're typing it, then deliver it on tap.
4. **Cascades beat single hits.** One set that banks three rungs should *cascade* across three cells (staggered), not flash once.
5. **Never block the hand.** Animations up to L2 run concurrently with input. L3/L4 ceremonies can be skipped with a tap and never steal focus from the rest timer.
6. **Queue, don't overlap.** When one log triggers several moments (pass → slot done → gate met), they play in sequence on one timeline, each starting as the previous one peaks.
7. **Physics, not tweens.** Things that appear spring in with overshoot. Things that fill use ease-out-expo. Things that draw use a draw curve. Nothing moves linearly except sheens.

## 2 · The reward ladder

| Level | Rarity | Events | Budget | Ingredients |
|---|---|---|---|---|
| **L0 · touch** | every tap | Button press, stepper ±, chip select | ≤ 120 ms | Scale to 0.96 and back, highlight flash |
| **L1 · set logged** | ~25 / session | A set saved | ≤ 450 ms | Pillar segment draws on with a bright tip · set row slides in · rest ring starts · odometer tick on the set count |
| **L2 · earned** | ~5 / session | **Rung pass** (new tally stroke) · Fa Jin done · standing goal met · T2 pass | ≤ 900 ms | Tally strokes cascade (120 ms stagger) with a glint · **embers** fly from the cell to the `+n passes` counter, which rolls up · goal diamond pops with a ring of light · T2 comet orbit |
| **L3 · milestone** | 1–3 / session | **T1 slot complete** · **finish gate met** · **rung mastered** (5th stroke) | ≤ 1.6 s | Shockwave ring · ring flash + ✓ spring · sync pulse of both pillars · strike draws through four strokes then the cell floods gold with a bloom · gate column flips to solid with a sheen · a haptic double tap where supported |
| **L4 · ceremony** | rare | **Session finished** · **weight mastered** · all three standing goals in one session | 2.5–4 s, skippable | Full-screen moment (see § 5) |

## 3 · Anticipation

These are cues that something is *about* to be earned:

| Cue | When | Look |
|---|---|---|
| **Clinch preview** | The weight and reps entered (before tapping Log) would complete a new rung pass today | The Log button label changes to `LOG · CLINCHES 3×5`, a gold hairline traces the button border, and the target tally cell in the card pulses softly |
| **One-away glow** | A rung is one pass from mastery at the working weight (T1 2/3, T2/T3 4/5) | That cell breathes (2.4 s loop, low amplitude). The caption reads "3×6 · one pass from mastery" |
| **Last set of the slot** | The next qualifying set would complete a T1 slot | The middle-ring gap segment shimmers. The pillar's centre count shows `2/3 →` |
| **Gate one away** | Only one requirement is left | The remaining gate row breathes |
| **Clock pressure** | A cycle group goes from due to overdue mid-session | One soft notch ticks onto the clock card (no sound) |

## 4 · Event choreography

Timelines in ms from the tap that saved the set.

**Set logged that also passes a rung and completes T1 #1** (the common big moment):

```
0     L0   Log button press scale
40    L1   middle-ring segment draws on (450, draw curve) · row slides in (220)
300   L2   tally strokes cascade into the card's rung track (3 × 320, 120 stagger)
420        embers: 6–10 particles arc from each new stroke → "+3 passes" counter (650, ease-in)
900        counter rolls 0 → +3 (odometer, 300)
1000  L3   pillar flash + shockwave (850) · ✓ springs in (550, overshoot 1.7)
1350       haptic [12, 40, 18] where supported
1500       goal strip updates (if any) with L2 diamond pop
```

**Mastery (5th pass on a rung):**

```
0     strike draws left → right across four strokes (380)
300   cell floods gold (500) with bloom 0 → 10 px → 0
450   12 embers burst radially and settle
700   caption swaps to "MASTERED 3×6" in a gold band that opens from the centre (600)
```

## 5 · L4 ceremonies

### Session finished ("Dusk"), the one finish moment (D36)

1. The pillars **converge** to the centre and merge into one gold ring (600 ms, ease-in-out).
2. The ring **sweeps** a full revolution as the receipt rises from below (spring).
3. Clock arcs for the groups trained **rewind** to zero with a whoosh blur (500 ms each, staggered).
4. Totals **odometer-roll**: working sets, working kg, passes banked.
5. The receipt's T1 rung tracks **replay** today's strokes (§ 4 cascade, no embers).
6. If any rung was mastered, that cell gets the mastery bloom again and a `MASTERED` stamp.
7. A tap anywhere skips to the end state.

### Weight mastered (every rung ≥ 5 at a weight)

1. Every cell on the track lights up left → right (60 ms stagger), then the whole track blooms.
2. The **next-weight chip splits into two buttons**, `+5 kg` and `+10 kg`, which spring apart and pulse gently.
3. Choosing one: the chip flies to the weight field, the weight ticks up, and the track resets to empty cells at the new weight. A ghost of the old track fades out beneath it.
4. Stored as `engagement.next_weight_kg` (D31).

### All three standing goals met

The goal card's `COMPLETE` band opens, the diamonds light in sequence, and a single gold sheen crosses the card. No full screen.

## 6 · Aesthetic system

**Direction: "dark gilt instrument".** Near-black ink surfaces, hairline borders, monospace labels, tabular numerals. Gold is the only warm light source, and it's always earned. The game-styled surfaces (rung track, goal card, ceremonies) add a faint film grain so they feel physical.

| Token | Value | Use |
|---|---|---|
| `--gilt-hi` | `#fff1cf` | Leading tips, embers, new-stroke glint |
| `--gilt` | `#e6b877` | Earned progress, mastery fill |
| `--gilt-lo` | `#c8964f` | Gold gradient base |
| `--ink` | `#121212` | Game-styled card surface |
| `--ink-line` | `#2b2722` | Hairlines on ink |
| `--grain` | SVG `feTurbulence` at 3–4% opacity | Ink cards, ceremonies |
| Group colours | `MG_COLORS` | Pillars, clock arcs, coverage rows |

| Motion token | Value |
|---|---|
| `--t-xs` / `--t-s` / `--t-m` / `--t-l` / `--t-xl` | 120 / 220 / 450 / 850 / 1400 ms |
| `--ease-spring` | `cubic-bezier(.3, 1.7, .5, 1)` (overshoot) |
| `--ease-expo` | `cubic-bezier(.16, 1, .3, 1)` (fills, slides) |
| `--ease-draw` | `cubic-bezier(.3, .7, .2, 1)` (stroke-dashoffset) |

Type: Inter for names and numbers (tabular figures), JetBrains Mono for labels (caps, 0.12–0.16 em tracking). Ceremonies use Inter 700 caps with 0.04 em tracking. A display serif is a possible later upgrade (needs a font file).

## 7 · Implementation rules

- Animate **transform, opacity, filter, stroke-dashoffset** only. Never layout properties.
- One shared **effects layer** (`<canvas>` fixed over the page, `pointer-events: none`) for embers and bursts. Particles are pooled, with at most 120 live, using `requestAnimationFrame`, and idle when empty.
- Animation code reads a diff between the previous and new state, so only *new* things animate (no replay on re-render or refresh). Page load and day switches are silent.
- **Haptics:** `navigator.vibrate` where available (Android). iOS Safari has no web vibration, so it's skipped silently.
- **Sound:** off by default. An optional WebAudio pack (soft tick on L1, two-note chime on L3, chord on L4) is a later toggle.
- **`prefers-reduced-motion`:** every animation jumps to its end state, embers are disabled, and ceremonies become a 200 ms cross-fade.
- **Budget:** 60 fps on an iPhone 12-class device. L1 must not delay the next tap.
