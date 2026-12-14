---
type: workflow
status: active
updated: 2026-12-14
---

# Update cadence and rollout
Skills: `launch-loop`, `game-feel-juice`, `monetization-and-pages`.
Release and announcement authority: `../rules/standing-rules.md` and the selected game preset.
The owner's plan (2026-12-09): small patches daily, a big update every 3 days (half week), a weekly release rhythm while competitors ship biweekly. Every update goes to that game's Discord.
Owner, 2026-12-14: "we're gonna start going for one a day. It should be massive." A large patch a day replaces the ladder for games he names; how to run one: `23-update-run.md`.
1. **Cadence ladder.** Daily: small patches (fixes, balance, small content). Every 3 days: one big update (a feature, a mode, a content pack; size it with `04-weekly-update-and-liveops`). Weekly: the public release rhythm and the recap. Never skip a slot silently; if a slot has nothing, say why in the log.
2. **Prepare each announcement for the game's own Discord.** Ask before posting; a release need not wait for an unapproved announcement. Before writing, open `state/<game>.md`, name the game and its server/channel mapping, and check they match (see `06-discord.md`). Use the templates in `discord-announcement-templates.md` for the #announcements channel and the update-log channel. Never cross-post one game's news into another game's server, and never use a shared default.
3. **Small patches: one rollup post a day**, not a post per fix. Headline, up to six one-line bullets (what changed, what it affects), the play link, and a question. No ping for routine fixes.
4. **Big updates: a dedicated post** with the headline, the highlights and the play link, plus an update log with the specific changes and fixes. Ping only the opt-in Update role. A sneak peek the day before and a "LIVE" post when it ships is the whole event; no countdown spam.
5. **Weekly recap.** What shipped, what is next, one line of thanks. This is what keeps the weekly rhythm visible against the biweekly competition.
6. **Record it.** After each post, log what shipped, the Discord message, and the numbers a day later in `state/<game>.md`.
7. This applies to every game made from here on: each game gets its own Discord, its own cadence log, and the same daily / 3-day / weekly ladder unless the owner says otherwise.
