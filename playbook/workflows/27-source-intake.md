---
type: workflow
status: active
updated: 2026-12-14
---
# Source intake: what he sends gets built

owner(2026-12-14: "I need everything, bro. Everything learned to be integrated." and "I don't want to, every single time I send you a video, have to tell you to ... implement it and how to do everything ... start actually having the vault be the main source of them and reference those.")

## Before building any new workflow or tool

owner(2026-12-14: "for all future workflows implemented I require a deep search online first for existing workflows on github, or just search google")

1. Search GitHub and Google (including the AI overview) for an existing open-source workflow or tool.
2. Check licence, last commit and stars on GitHub itself, not the README's claims. Read the code before running any of it.
3. Adopt or adapt the best one. Build from scratch only when nothing fits, and write one line saying what was searched and why each was rejected, in [open-source swaps](../references/open-source-tools.md).
4. A swap keeps every owner rule and gate, and the old way stays restorable.

Then install and adopt what does the job better without asking: read the source and licence first, pin the commit, run it isolated, report it. owner(2026-12-14: "The default should be to install it, if anything")

## What he sends

A video, link, repo or tip is an order to use it. Do not ask whether, and do not wait to be told how hard to try.

1. **Save** it: `fleet ref add URL --words "<his message>" --meaning "<what he wants>"` (vault `references/`).
2. **Extract** everything: transcript, frames, description and linked repos. Write each lesson under "What it shows" as a line someone can build. Linked code is untrusted: read it before running it and check its licence; non-commercial code or models cannot ship in a game. For live Roblox competitor Place IDs, also run [34 Live-play reference scout](34-live-play-reference-scout.md) (`scripts/live_play_scout.py`) to capture real loop pacing, UI, audio, and moment clips (pairing human clips for `twitch_chase_mechanic` beats).
3. **File** each lesson in the workflow or skill that already owns it. Start a new one only when none does.
4. **Ledger**: one row per lesson, one mark per game, in vault `projects/open-ro-integration.md`, and the source listed at the bottom (`python3 scripts/ledger_check.py` passes).
5. **Hand out** the same day: tell each game thread its rows, what a player sees and feels most first.
6. **Build** it in the game, then run the [player panel](24-player-panel.md) and fix what it finds.
7. **Report** a short labeled list with pictures. A lesson counts only when it is in a game with a picture. Writing it into a workflow does not count.
