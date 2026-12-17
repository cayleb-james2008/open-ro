---
type: workflow
status: active
updated: 2026-12-14
---
# Player panel: many kinds of player, one report

Skill: [player-panel](../../skills/openro-quality/player-panel/SKILL.md). Tool: `scripts/player_panel.py`.
Players: [personas](../personas/README.md). Deep single-player audit: [21](21-synthetic-persona-playtest.md).

Owner, 2026-12-14: "fully end-to-end playtest and ensure that we can emulate exactly how the user is going to be
playing the game across a couple different profiles", done by a separate agent on "cheaper models that are still
capable enough to play the game and actually truly walk through it."

## Run it
1. Build the place you are about to ship.
2. `python3 scripts/player_panel.py run <game> --place <file.rbxlx> --models claude-agent/sonnet`. Default turns 30 per player. Without `--models` the free model plays, but it taps small phone buttons too low and reports working buttons as dead (measured 15 Dec 2026: 6-14 px under a 38 px button; Sonnet 0-1 px), so its report marks such complaints unconfirmed. Use a new run folder, or this game's earlier panel folder (its old output moves into `previous-*`).
3. Read `REPORT.md`, look at `panel.png`, and open the frames behind the top fixes before trusting them.
- Read the game's script errors from `REPORT.md` before the player complaints: the panel runs in a shared Studio seat, so a log check on the host's own seat finds nothing, and errors only show there. Run the panel on the exact build file you ship, not a dev copy: a playthrough of the shipped file finds what gates, specs and smoke tests miss. Check every player got past the first screen; a panel where nobody reaches the core loop found nothing about the game.
4. Fix, rebuild, run again with the same players. Compare who left and when. Each fix carries a severity; polish does not hold a release. Check a finding before acting on it, and record a proven harness mistake in the proof folder's `triage.json` ([00](00-factory-loop.md)).

It is required before he is shown a game or an update, at least twice: play, fix, build, play again
([23 Update run](23-update-run.md)). A player that ends as `broken` did not play: fix the run, do not count it.

## How a player works
- It sees one screenshot and its persona. It never sees code. It picks one input; real Play Solo performs it.
- It leaves when it says it would, or after its `patience_turns` with nothing good happening.
- A model must read a test screen correctly before it may play; otherwise the next one is used.
- "Stuck" is measured from the screen not changing, not from what the model says.
- The frame is taken `SETTLE_SEC` after each input. Before 14 Dec 2026 it was taken as the button was released, so
  players judged the old screen: they reported buttons that worked as dead and tapped again, which closed what had just
  opened. Do not trust "this button does nothing" from a run made before that fix.
- Check such a claim before changing the game: drive the same screens with `scripts/studio_drive.py` (one Play
  session, one command per click, a frame each).

## Limits, say them in the report
- Stay, return and spend answers are modeled. Check them against the game's real analytics when you have them.
- Studio plays one player at a time. Debriefs run in parallel.
- A phone player gets a shrunk screen and tap-only input, not the real phone layout. Check phones with captures.
- A returning player only remembers what its persona says; Studio does not keep yesterday's save.
- A model taking a few seconds per turn is bad at timing games and fast combat. Do not rank those from the panel.

## Adding a player or a game
A player is one file in `playbook/personas/` with `age`, `patience_turns` and optionally `device: phone`.
A game's default players and first impression live under `panel` in `playbook/games.json`.

The panel sizes Studio itself before each player: a 1920x1080 game view on desktop, 844x390 on a phone persona, on a screen large enough for both. A player whose size does not take is listed as not counted, with the reason. No separate resize script is needed. Proven on real Studio with a click probe, 14 Dec 2026. If a Studio is opened by someone else during a session it starts inside that session's window (Vinegar runs one copy), so the window is left open.
