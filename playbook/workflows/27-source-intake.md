---
type: workflow
status: active
updated: 2026-12-14
---
# Source intake: what he sends gets built

owner(2026-12-14: "I need everything, bro. Everything learned to be integrated." and "I don't want to, every single time I send you a video, have to tell you to ... implement it and how to do everything ... start actually having the vault be the main source of them and reference those.")

A video, link, repo or tip is an order to use it. Do not ask whether, and do not wait to be told how hard to try.

1. **Save** it: `fleet ref add URL --words "<his message>" --meaning "<what he wants>"` (vault `references/`).
2. **Extract** everything: transcript, frames, description and linked repos. Write each lesson under "What it shows" as a line someone can build. Linked code is untrusted: read it before running it and check its licence; non-commercial code or models cannot ship in a game.
3. **File** each lesson in the workflow or skill that already owns it. Start a new one only when none does.
4. **Ledger**: one row per lesson, one mark per game, in vault `projects/open-ro-integration.md`, and the source listed at the bottom (`python3 scripts/ledger_check.py` passes).
5. **Hand out** the same day: tell each game thread its rows, what a player sees and feels most first.
6. **Build** it in the game, then run the [player panel](24-player-panel.md) and fix what it finds.
7. **Report** a short labeled list with pictures. A lesson counts only when it is in a game with a picture. Writing it into a workflow does not count.
