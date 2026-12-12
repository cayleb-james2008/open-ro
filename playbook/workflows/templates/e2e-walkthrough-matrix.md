---
type: template
status: active
updated: 2026-12-10
---

# End-to-end walkthrough matrix (template)

Copy into the game's task folder (or `state/<game>.md`) and fill it for THIS build. Every row needs evidence: a verified capture path, a log line or a video timestamp. "Pass" with no evidence is not a pass.

## Build under test
- Game / place:
- Build or commit:
- Studio version, date:
- Viewports: desktop 1920x1080, mobile 844x390 (and 844x448 if the phone UI changes)

## Mock audit (do this before the matrix)
Search the paths under test for `RunService:IsStudio()`, `studio`, `mock`, `stub`, `fake`, `if test`.

| Mock / branch | File:line | What it hides | Proven for real where |
|---|---|---|---|
|  |  |  |  |

A row with "proven for real where" empty blocks the release.

## Flows

| # | Flow | Desktop | Mobile | Evidence | Notes |
|---|---|---|---|---|---|
| 1 | Boot to lobby |  |  |  |  |
| 2 | Every screen opens and closes |  |  |  |  |
| 3 | Every button pressed once |  |  |  |  |
| 4 | Summon / core action |  |  |  |  |
| 5 | Battle win |  |  |  |  |
| 6 | Battle lose |  |  |  |  |
| 7 | Tower floor advance |  |  |  |  |
| 8 | Tower floor fail |  |  |  |  |
| 9 | Auto-restart after a win |  |  |  |  |
| 10 | Auto-restart after a fail |  |  |  |  |
| 11 | Auto-restart through a transient wait |  |  |  |  |
| 12 | Inter-battle timer (Skip on) |  |  |  |  |
| 13 | Inter-floor timer (Tower) |  |  |  |  |
| 14 | AFK toggle on / off |  |  |  |  |
| 15 | AFK idle -> rejoin |  |  |  |  |
| 16 | AFK teleport fails -> retry / fallback |  |  |  |  |
| 17 | Rejoin keeps the save |  |  |  |  |
| 18 | Backgrounded window, 10+ minutes |  |  |  |  |

## Timer sync record
For each timer, note what the UI showed and what the server actually waited.

| Timer | UI said | Server waited | Delta | Pass (<1s) |
|---|---|---|---|---|
|  |  |  |  |  |

## Captures
All captures verified with `python3 scripts/verify_captures.py check <png> --viewport desktop|mobile`:

| Capture | Viewport | SHA-256 | What it proves |
|---|---|---|---|
|  |  |  |  |

## Sign-off
- Playtest Agent report (hint only), attached where:
- Open bugs, each with a reproduction:
- Publish blocked by:
