# What changed

The newest version is on top. `./ro update` gets it, and your games in `my-games/` are never touched. If you edited an Open-Ro file directly, `KEPT` and `CHANGED HERE` show where your copy is.

## 4.1.0

### Highlights

- **Growth-focused Roblox ads (`./ro ads`).** Added `--goal plays|long-plays` (mapping `long-plays` -> `LONG_PLAYS`), conditional `PREVIEW_VIDEO` creative attachment when an approved preview video exists in the ads library, and click-to-play conversion reporting with a `<25%` high-CTR bait warning.
- **Starter retention & monetization helpers (`starter/src/server/Core/Growth.luau`).** Added `core.growth` with `friendBoost`, server-wide gift buff timers (`grantBuff`, `buff`, `buffMultiplier`, `activeBuffs`), and safe `ConfigService:GetConfigForPlayerAsync` experiment lookups (`experiment`).
- **`Player.Presence` pre-roll wait hardening.** Hardened `starter/src/server/Core/Sessions.luau` with a nil-safe fallback ahead of the February 15, 2027 `Player.Presence` rollout.
- **Sharper build, check, launch, and grow guides.** Added concise patterns for Starter Packs (3+ items), Forever Packs, Server-Wide Gift Buffs, `ConfigService` experiments, `LONG_PLAYS`/`PREVIEW_VIDEO` ads, tablet-vs-phone drop-off, session logs, and comeback notification caps (max 3).

## 4.0.0

### Highlights

- **Modern LLM harness architecture.** Rewrote [AGENTS.md](AGENTS.md) and [START.md](START.md) around session-bounded vertical slices (`./ro today` -> build -> `./ro check` -> `./ro play` -> inspect shots -> `notes.md`), compaction-proof `notes.md` state, trust-ladder ordering, model-tier routing, and cold independent verification.
- **Leaner playbook (62 -> 37 files, 27 core guides).** Replaced all 11 genre recipe docs with one dense [genre-traps.md](playbook/2-build/genre-traps.md), merged overlapping build/check/launch/grow guides, removed formula algebra from [polish.md](playbook/3-check/polish.md), and kept every non-obvious Roblox trap.
- **2027 Roblox API checks.** `./ro check` now catches client `Character:Destroy()` (`RejectCharacterDeletions`), `GetProductInfoAsync(...).ProductId`, and non-`LocalPlayer` client `PlayerOwnsBundleAsync` calls.
- **Multi-host agent packaging.** Added root [INSTALL.md](INSTALL.md), `.claude-plugin/plugin.json`, and sharpened `skills/open-ro/SKILL.md`.
- **Clearer launch & existing-game flows.** Upright real gameplay videos come first before ads; `ad credit` and `spending limit` are defined upfront with the DIY ads link; existing games highlight switching off Studio API Services at the top for both link and folder paths.

### Breaking Changes

- Removed the background OS scheduler command and daemon code. Open-Ro is now strictly session-bounded — resume anytime with `./ro today`.
- Consolidated playbook paths under `playbook/` (see [playbook/PLAYBOOK.md](playbook/PLAYBOOK.md) for current paths).

### Install

```sh
git clone --depth 1 https://github.com/cayleb-james2008/open-ro ~/Documents/open-ro
cd ~/Documents/open-ro && ./ro start
```

Or send your agent: `Install Open-Ro from https://github.com/cayleb-james2008/open-ro`. See [INSTALL.md](INSTALL.md).

### Verification

- Docs links, guide headers, CLI command references, and 2027 API deadline checks verified in CI via `python3 -B -m unittest discover -s tests -q`.
- 2/2 public cold stranger runs passed (new-game vertical slice + 2027 API bug injection + `.rbxl` build; existing-game byte-identical import + bad-link/token handling + `$20 -> ~$7` warning + zero background scheduler).
- `gh-hygiene audit .`: `90/100` (`PASS=26 WARN=0`, zero working-tree failures); `actionlint` and `zizmor` clean; 213/213 relative links valid; 248/248 code files `<= 300` lines.
- Live external services (social posting, real Discord bot, real ad spend) and real Windows/Mac hardware remain tracked in README under *What is tested, and what is not*.

## 3.0.0

Open-Ro is a new thing. It used to be a desktop app. Now it is a folder you send to your own AI app, which does the work with it.

### New

- **One link and a rough idea to start.** The agent follows [START.md](START.md): it decides the details itself, studies the top games, builds and keeps improving. A game you already have, on Roblox or in a folder, is welcome too: a folder is copied and yours is left as it is.
- **One command for everything,** on Windows, Mac and Linux: `./ro`. It fetches the free tools it needs by itself.
- **Games that begin with the hard parts done.** Saving, buying, menus, settings and protection against cheaters already work in an empty game. A guide for each bigger part, such as rounds, pets, quests and enemies, tells the agent how to build one that holds up.
- **It looks at its own work.** Every version is played in Roblox Studio at the size of a phone and of a computer, with pictures, errors and a check of the screen. A game made of blocks does not pass: what players look at has to be made models.
- **Short videos and stories.** Roblox characters act out a story on a stage in Studio, a voice reads it, and it is posted to TikTok, YouTube and Instagram after a yes.
- **A Discord server that looks after itself,** and Roblox ads inside a limit that only you can set.
- **Guides in plain words.**

### Gone

- The desktop app. Its last version was 2.5.0, and its code is in the history before this version.
