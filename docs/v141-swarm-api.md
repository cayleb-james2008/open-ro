# v1.41.0 Swarm-by-default API

Swarm is the default execution model for **every** OpenRO chat task. One public board
is the only source of truth; there are no private worker-to-worker channels. The
Director decomposes work and never edits files. This document gives the lead exact
route shapes and wiring points. All types live in `src/swarm_default.rs`.

## Wiring (lead-owned files)

1. `src/lib.rs`: add `pub mod swarm_default;` (alphabetical among the `pub mod` lines).
2. `src/server.rs`: register the routes below near the existing `crate::teamwork::route(...)`
   dispatch (~line 2013), reusing the loopback/CSRF checks already applied there. Handlers
   call the pure functions and serialize with `serde_json`. Keep state in `Shared` as
   `Mutex<HashMap<String, SwarmState>~~>` keyed by run id (or persist JSON under `data_dir`).
3. `frontend/src/App.tsx`: keep the app shell at **exactly 4 center tabs**
   Studio / Swarm / Assets / Ship. Chats dock stays the plain-language entry point.
   In the `centerTab === "swarm"` branch render `<SwarmBoard snapshot={...} onPost={...} />`
   from `./app/SwarmBoard`. `onPost` posts `@director <text>` to the same public board.
   No theme control in this component — appearance is Settings-only (#67).

## Pure functions (all deterministic; no clock, no network)

| Function | Signature | Purpose |
|---|---|---|
| `plan_from_chat` | `(task: &str) -> SwarmPlan` | Size + decompose into disjoint briefs and role roster |
| `classify_size` | `(task: &str) -> TaskSize` | `small_scoped_fix` or `full_studio` |
| `validate_disjoint` | `(&[OwnershipBrief]) -> Result<(), SwarmError>` | Reject overlapping owns / self conflicts |
| `plan_to_state` | `(plan: SwarmPlan) -> Result<SwarmState, SwarmError>` | Seed the single public board (fails closed on overlap) |
| `apply_board_event` | `(&mut SwarmState, BoardEvent) -> Result<PublicPost, SwarmError>` | Post / Claim / Submit / Verify / Write |
| `bounce_to_author` | `(&mut SwarmState, &str, &str) -> Result<PublicPost, SwarmError>` | Tester bounce; after 3 bounces escalates to Director |
| `monitor_tick` | `(&mut SwarmState) -> Vec<PublicPost>` | Sleep idle, wake on @mention, wake one blocking member |
| `dissolve_if_complete` | `(&mut SwarmState) -> Option<DissolutionSummary>` | Close only when every card is verified |
| `board_snapshot` | `(&SwarmState) -> BoardSnapshot` | REST/SSE payload |
| `post_to_worker` | `(&mut SwarmState, from, to, text) -> PublicPost` | Always appends one public post with @mention |

## Sizing and roster

- **Small scoped fix**: Director + 1 Worker + Tester, one brief.
- **Full studio**: Director, Builder, Coder, Designer, Tester x2 (~1 per 2`4 workers),
  Tycoon (monetization), Growth (store/marketing), Monitor (watchdog). Six disjoint
  authoring briefs; Tester, Director and Monitor own no files.

## JSON shapes

`SwarmPlan`: `{ goal, size, director, briefs: OwnershipBrief[], roster: Member[] }`

`OwnershipBrief`: `{ id, title, owner, role, verifier, owns: string[], must_not_touch: string[],
  done_criteria, status, mention_thread: number[], bounce_count, wake_pending }`

`Member`: `{ name, role, state: "active"|"sleeping", cursor_seq, current_brief: string|null }`

`BoardSnapshot`: `{ goal, size, director, posts: PublicPost[], briefs, roster, dissolved, dissolution }`

`PublicPost`: `{ seq, tick, author, kind, text, mentions: string[], task_id, is_done, is_bounce }`

`DissolutionSummary`: `{ goal, brief_count, bounce_total, final_seq, tick }`

`BoardEvent` (tagged enum, field `type`):

- `{"type":"post","author":"human","text":"@director ..."}`
- `{"type":"claim","task_id":"t1","member":"builder"}`
- `{"type":"submit_for_verification","task_id":"t1","verifier":"tester"}`
- `{"type":"verify","task_id":"t1","verifier":"tester","passed":true}`
- `{"type":"write","member":"builder","paths":["src/server/Main.luau"]}`

## Routes

All routes are loopback-only and use the project's existing same-origin guard.

- `POST /api/swarm/default/plan` — body `{ "task": string }`; response `SwarmPlan`.
  Creates a state keyed by the returned run id; seeds the board.
- `GET /api/swarm/default/board?id=<run>` — response `BoardSnapshot`.
- `POST /api/swarm/default/event?id=<run>` — body `BoardEvent`; response
  `{ "post": PublicPost }` or `{ "error": string }` (HTTP 400 on `SwarmError`).
- `POST /api/swarm/default/bounce?id=<run>` — body `{ "task_id": string, "reason": string }`;
  response `{ "post": PublicPost }`.
- `POST /api/swarm/default/monitor-tick?id=<run>` — body `{}`; response
  `{ "posts": PublicPost[], "tick": number }`. Scheduler calls this on a fixed interval.
- `POST /api/swarm/default/dissolve?id=<run>` — body `{}`; response
  `{ "summary": DissolutionSummary | null }`.
- `GET /api/swarm/default/stream?id=<run>` — SSE. Event names `board`, `brief`,
  `roster`, `dissolved`; `data` is the corresponding JSON object from `BoardSnapshot`.

## Antigravity /swarm parity (2026-11-28)

The default swarm is no longer a static board simulation. `POST /plan` binds the
typed plan to a real `/api/teamwork` run: the coordinator is the active chat,
each named worker/tester/tycoon/growth/monitor/narrator becomes a real concurrent
agent thread with its own brief and @mention wakeup, and every worker post on
the Teamwork board is mirrored onto the single public Swarm board (human and
director echoes are skipped, so the log stays unique). Human posts and bounces
made on the Swarm board are forwarded to the Teamwork board, so steering reaches
the real workers. A bounded server-side monitor thread ticks every 3 seconds
(Antigravity's cron-style monitor), so the board advances without a browser tab.

`POST /plan` accepts an optional `project_id`; without it the active project
is used. The response adds `team_run_id` and `open_board` (`/swarm?id=<run>`)
alongside `id` and `board`. Local desktop direction still wins over
Antigravity's shared-copy default: authoring lanes must use isolated worktrees
under `/home/cayleb/Work/scratch/`; never push, never force-push, kill only
tracked PIDs.

## Invariants (must hold after wiring)

1. No brief is owned by Director, Tester or Monitor; `Write` by any of them returns `ForbiddenWrite`.
2. Two briefs may never own the same or nested path; `plan_to_state` rejects overlap.
3. Every message, bounce and wake is appended to `posts`; there is no second channel.
4. `monitor_tick` advances `tick` by one; identical event sequences produce identical snapshots.
5. `dissolve_if_complete` returns `Some` only when all cards are `verified`.
6. UI wording stays plain: no internal jargon in user-facing text (#155), no theme toggle outside Settings (#67).
