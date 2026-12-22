# Muay Thai combos — five workout concepts (20 Dec 2026)

Five interactive prototypes for the combo library and drill workouts described in
[`docs/PLAN-muay-thai-combos.md`](../../PLAN-muay-thai-combos.md). Open `index.html`.

Double-clicking `index.html` mostly works, but serving the folder is more reliable for the fonts and the 3D figure.
The Claude app's browser pane needs it served: use the `muay-thai-combos` entry in `.claude/launch.json`. From a terminal:

```
python3 -m http.server 8792 --directory docs/wireframes/muay-thai-combos
```

| # | File | Flow | Look |
|---|---|---|---|
| 01 | `01-stadium.html` | **Fight Card**: plan round by round | Stadium night, red and blue corners |
| 02 | `02-poster.html` | **The Draw**: deal a card per round, keep or redraw | Risograph Thai fight poster |
| 03 | `03-yant.html` | **Practice**: one tap, SRS-guided modes | Sak Yant ink, line drawing |
| 04 | `04-broadcast.html` | **Run of Show**: drag a timeline | Ringside TV broadcast, telestrator |
| 05 | `05-chalk.html` | **Quick Dial**: glove-friendly, readable from the floor | Gym chalkboard |

Each one covers the same brief: **setup** (X minutes, mode, theme, suggested lineup) → **get ready** (mannequin
preview) → **live round** (huge text, spoken callouts, strike icons, mannequin loop) → **rest** (next-up preview)
→ **end-of-session rating** → **library**, **combo entry** (strike pad + shorthand) and **combo detail** (3D figure,
slow-mo, orbit, pro-clip rhythm).

## Side panel

- **Jump to**: any screen or round type (ladder, callout, freeflow with a surprise call, rest, rating).
- **Clock speed**: ×1 / ×8 (default) / ×30. The mannequin always runs in real time.
- **Voice callouts** use the browser's speech synthesis. **Bell + clacks** are synthesised with WebAudio.
- <kbd>space</kbd> pauses, <kbd>→</kbd> skips the phase. Drag any mannequin to orbit.

## Shared layer

| File | What |
|---|---|
| `combos.js` | Strike vocabulary (19 strikes, lead/rear), shorthand parser with aliases, SVG strike glyphs (open = lead, filled = rear), 11 seed combos. `1 2 3` and `1 2 rear roundhouse` keep their real exercise ids (62/63). |
| `engine.js` | Suggestion score (new + overdue + shaky + theme, with a "why"), plan builder for all modes (plus `mixed` and SRS-guided `auto`), the live `Session` clock (ready → round → rest, calls, 10-second clack, bells), voice, and spaced-repetition `rate` / `preview`. |
| `mannequin.js` | three.js fighter: capsules on a bone hierarchy, poses written as bone directions, a key pose per strike blended additively over the guard, foot grounding, rhythm bounce, limb flash on impact, optional motion trails. Four render styles: `solid`, `toon`, `outline`, `holo`. |
| `kit.js` / `kit.css` | Phone frame and demo panel (adapted from `logging-concepts`). |
| `vendor/` | `three.min.js` r149 and the woff2 fonts (Oswald, Anton, Kanit, Cormorant Garamond, Noto Serif Thai, Barlow, Caveat Brush, Permanent Marker). No CDN, so it works offline like the app. |

## Not real yet

- Dates are pinned to Sun 20 Dec 2026, and the library is in-memory seed data. Nothing touches `tracker.db`.
- Pro-clip timing is seeded by hand, and the `video:n` tags stand in for the MediaPipe pipeline in PLAN §6.
- The mannequin is orthodox only. Southpaw would be a mirror (`scale.x = -1`) plus swapping lead and rear.
