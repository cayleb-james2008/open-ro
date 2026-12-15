---
type: workflow
status: active
updated: 2026-12-14
---

# Weekly update and live ops
Skills: `launch-loop`, `monetization-and-pages`, `game-feel-juice`.
Release and announcement authority: `../rules/standing-rules.md` and the selected game preset.
1. Pick the update from the funnel numbers and player feedback, not from a feature wish list. Run each idea past the core player in `state/<game>.md` (see `07-launch-loop.md`): feedback from players outside that type is how games bloat, so it waits unless it also serves the core player. Size it to add about an hour of endgame.
2. Build, pass `03-qa-and-playtest`, and prepare the release. Publish only under the authority for the selected game.
3. Prepare the announcement with `06-discord`; ask before posting. Record what actually shipped or was posted and the observed numbers a day later in `state/<game>.md`.
4. Each update ships with its event ([32 Events](32-events.md)) and its new goals ([31 Achievements](31-achievements.md)). Same cadence every week. Cadence and community are the moat, not the first draft.
5. The full ladder (small patches daily, a big update every 3 days, weekly rhythm, and the Discord post for every update) is in `10-update-cadence.md`.
6. **Design updates for D7/D30 session variability, not monotonous grind:** monotonous loops spike and collapse. Prioritize changes that make tomorrow's session feel meaningfully different (timed bosses, rotating featured banners/merchants, fresh realm mechanics, rare spawn FOMO, and social/competitive stakes), and extract reusable simulator systems, UI patterns, and audio kits back into Open-Ro so every subsequent game launches stronger and faster.
7. **In-game top-bar Update Log (owner direction, 2026-12-10, label changed 2026-12-14):** every game ships with a compact top-bar `UPDATES` button opening a game-styled **Update Log** modal with three tabs (`Latest`, `All Updates` card grid backed by the game's own real art, and `Codes` with 1-click redeem) plus a `Show once per update` toggle. Players see dates, never version numbers. owner(2026-12-14): "for V63, change that shit. I don't know why it's versioned. Make it update."
