---
type: workflow
status: active
updated: 2026-12-15
---

# Core loop design
Skills: `trending-simulator-systems`, `game-feel-juice`, `launch-loop`.
proposed(claude, 2026-12-15): the method below is a suggestion, not an owner gate. Roblox facts carry their source; owner rules are in [standing rules](../rules/standing-rules.md).

Write this into `state/<game>.md` before building. Numbers and pacing targets: [01 Economy](01-economy-and-balance.md).

## Three loops
| Loop | Answer in one line each |
|---|---|
| 30 seconds | What the player does, the risk or skill in it, what they get, what they see and hear |
| One session | The goal they reach today, the next one they can see, what ends a session on a high |
| One day | Why come back: offline earnings, streak, quest, event, restock, something half finished |

Build the 30-second loop first and play it until it is fun on a phone before adding anything.

## Money flow
List every currency with its **sources** (what gives it) and **sinks** (what takes it). A currency with no sink inflates; a sink with no visible reward feels like a tax. Simulate the typical and dedicated player before tuning by hand (template: `tools/sim_economy.luau`).

## Long game
- **Rebirth:** what resets, what stays (paid items, collection, codes always stay), the permanent gain, and when the first one comes.
- **Collection:** a visible index with silhouettes, sets and rewards; duplicates are worth something.
- **Social:** what is better with friends and what others can see (gear, base, board, shared event). Home ranking counts days played with friends ([discovery](https://create.roblox.com/docs/discovery)).
- **Events:** [32 Events](32-events.md). **Goals:** [31 Achievements](31-achievements.md).

## Check
A new player can say the loop in two sentences after one minute. A fresh reviewer names the next goal from any screen. If they cannot, cut or clarify before adding.
- **First reward and first offer:** Play from a fresh start with real input. A visible reward must land within the first few turns, no prompt may block or repeat without a response, and the first shop view must show something affordable with the starting balance. Use one currency name and symbol from tutorial to shop, and label real-money prices as Robux. If the first reward never arrives or the cheapest offer is out of reach, fix that before adding layers.
