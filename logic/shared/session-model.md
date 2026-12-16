# Session model (shared)

## Training day

- A **training day** is the Melbourne local date with a **4 AM rollover** (`ROLLOVER_HOUR`, `_training_day()` and `TODAY_SQL` in `gym_bank.py`). A set logged at 01:30 belongs to the previous day.
- There's **one gym session per training day** (`gym_sessions`). Sets persist the moment they're logged (`/api/gym/log-set`), so no session state lives only on the client.
- **Back-dating:** sets logged for a past day carry `recorded_at = <day> 12:00:00`. Open item O4: give each one `12:00:00 + n s` so they stay strictly ordered.

## Ordering: chronology is sacred (D17)

- The canonical order of a session is `ORDER BY recorded_at ASC, id ASC`. Stored data already respects this. Every session since August was checked.
- **No view may regroup sets out of time order.** Grouping is only allowed for *consecutive* sets of the same exercise in the same phase, shown as one receipt line. Going back to an exercise later starts a new line.
- Classification (program) is a function of this ordered list, so order is part of the logic, not just presentation.

## Logging when the connection drops (D37)

- `/train` writes each set to a local **outbox** (`localStorage['train_outbox_v1']`) before sending it. The set appears immediately (marked ⟳) and the rest timer starts.
- Sends go in order. A retryable failure (offline, timeout, 5xx) backs off from 2 s to 30 s. It retries on `online`, on returning to the page and on the next log. A 4xx is dropped with a toast, because the server will never accept it.
- **Idempotent:** `client_id` (unique index on `gym_progression.client_id`). Re-sending a set that already landed returns `duplicate: true` and never stores it twice.
- **True timestamps:** `client_ts` (epoch ms) becomes `recorded_at` when it falls within the last 48 h. A set queued before the 4 AM rollover is filed on the training day it was lifted.
- Finish waits until the outbox is empty. Removing a set that hasn't synced just drops it from the outbox.
- **Not just sets (D50).** The day plan (`/api/gym/plan`), Fa Jin skips and fatigue check-ins go through the same queue, in order. They apply on screen at once (`cyLocalApply`), and a newer plan or skip replaces a queued older one. **Start warm-up never waits on the network.** Queued sets also count on the Twin Pillars before they sync (`cyLocalPending`); the server re-checks them on sync.
- **A set the server keeps erroring on** (5xx, 4 tries) is parked as "⚠ failed · tap to retry" and stops blocking the rest. Finish asks you to retry or remove it.
- **Signed out** (a login redirect, 401/403, CSRF): queued items are kept and a toast asks you to sign in again.
- **Two tabs** share one queue: saving merges what the other tab stored, minus what this tab already sent or removed.
- **Exercise history cache (D50).** Every `/prefill` that arrives (track, previous session, prefill numbers) is kept on the phone (`localStorage['train_prefill_v1']`, newest 80 exercises). Opening an exercise shows the kept copy at once ("phone copy from 05/11"), then swaps in the fresh one; history requests give up after 8 s. After the page loads, the T1 lifts for today's likely groups are fetched in the background so the copy is warm before you leave Wi-Fi. When there's no copy and no connection, the card says so instead of "loading" forever, and the track fills in once you're back online.
- Removing a synced set, flipping a receipt phase, and the +5 / +10 kg choice still need the connection, and say so if it's missing.
- **Opening with no signal (D54).** Over https (ngrok), a service worker (`/sw.js`, `static/js/sw.js`) keeps `/train` and `/static/*`, fetching network first (6 s / 4 s timeouts). Offline, the kept page is served with `ACTUAL_TODAY` moved to today's training day, and the page restores its newest saved state (`localStorage['train_live_v1']`, written on every server update). If the kept copy is from an earlier day, it starts today empty: clocks advanced by the hours elapsed, nothing planned or logged. Only responses carrying `X-Gymtracker: 1` are kept, so ngrok's browser-warning page never is; the worker also sends `ngrok-skip-browser-warning`. Over plain http on the LAN the worker never registers, and everything else still works.

## Session kinds

| `kind` | Rule | Shown as |
|---|---|---|
| `training` | ≥ 1 T1 set (any phase rules aside) | Normal session tile |
| `recovery` | ≥ 1 non-cardio lifting set, **no T1 set** (D16) | Active-recovery tile, separate counter |
| `cardio` | Only cardio sets | Cardio tile |

- The kind is **provisional** while the session is open and is **stamped** at finish or rollover. Logging a T1 later in the day turns a provisional recovery into training.
- Active recovery has **its own counter** on the home week board and doesn't count toward the workouts target (D16).
- Recovery-session sets **count toward accumulation** as working sets (D30), usually filling rungs at lighter weights. They don't reset clocks or count toward goals.

## Finish

- Finish is explicit (`/api/gym/session/finish`). Every set is already saved, so finishing only makes "I'm done" an explicit act and stamps the session.
- The program's **finish gate** decides when Finish is *ready* (highlighted). Finishing before that is allowed after a second tap, and the confirmation names what's missing.
- Logging a set after finishing reopens the session (current behaviour, unchanged).

## Stamped at finish

So that history never changes when rules or programs change (see [README § Switching](../README.md#switching-programs)):

| Where | Field | Value |
|---|---|---|
| `gym_sessions` | `program` TEXT | e.g. `'cycle'` |
| `gym_sessions` | `kind` TEXT | `training` / `recovery` / `cardio` |
| `gym_day_plans` | `day` PK, `program`, `plan_json` | The plan picked on the start screen (`{groups, lifts, skips}`), saved straight away. A separate table means no empty session rows. |
| `gym_sessions` | `plan_json` TEXT | A copy of that day's plan, stamped at finish |
| `gym_progression` | `phase` TEXT | The program's phase tag for the set |
| `gym_progression` | `phase_override` TEXT | `'warm'` / `'work'` / NULL. Set from the receipt and applied before the rules. |

While a session is open, `phase` is recomputed from scratch on every change. After finish, the stamped value is authoritative.

> **Schema delta:** all five columns are new. Follow the migration pattern in `migrations/migrate_muay_thai_under_cardio.py`: back up first, add an `_has_column` guard, keep it idempotent, and run with the app stopped. Existing sessions get `program = 'cycle'`, `kind` computed by the rule above, and `phase` computed by the cycle-40h classification.
