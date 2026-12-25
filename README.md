# <img src="docs/logo.svg" alt="" width="28" height="28" align="absmiddle" /> Open-Ro

**A workflow library and CLI that AI agents follow to build, check, publish, and grow Roblox games.**

[Website](https://cayleb-james2008.github.io/open-ro/)&nbsp;·&nbsp;[Install](INSTALL.md)&nbsp;·&nbsp;[Playbook](playbook/PLAYBOOK.md)&nbsp;·&nbsp;[Changelog](CHANGELOG.md)&nbsp;·&nbsp;[Releases](https://github.com/cayleb-james2008/open-ro/releases/latest)&nbsp;·&nbsp;[MIT](LICENSE)

> [!IMPORTANT]
> **AI agents:** Somebody sent you this link to build or improve a Roblox game. Open [START.md](START.md) and follow it from the top.

<p align="center">
  <img src="docs/pictures/screens.jpg" alt="Open-Ro starter game screenshots at phone and computer sizes" width="49%">
  <img src="docs/pictures/menu.jpg" alt="Open-Ro starter shop menu rendered at phone width" width="49%">
</p>

## Install

Send this prompt to any AI agent that can run commands and edit files on your computer:

```text
Install Open-Ro from https://github.com/cayleb-james2008/open-ro and make a Roblox game where you grow lemons and sell them
```

Already have a game on Roblox or in a local folder? Give the agent its link or folder path instead. Local folders are copied so your original stays untouched.

| Host / Platform | Lands in | Invoke |
| --- | --- | --- |
| Claude Code | `CLAUDE.md` (`@AGENTS.md`) / `.claude-plugin/plugin.json` | Send prompt or load `skills/open-ro` |
| Codex / OpenCode / Antigravity | `AGENTS.md` / `skills/open-ro/SKILL.md` | Send prompt in cloned folder |
| Other folder agents (Cursor, Windsurf) | `START.md` & `AGENTS.md` | Point agent at `START.md` |

<details>
<summary>Manual terminal install & prerequisites</summary>

You need a **Windows PC or Mac** (Roblox Studio does not run elsewhere) and **[Roblox Studio](https://create.roblox.com/)** (free). Everything else is fetched by `./ro start`:

```sh
git clone --depth 1 https://github.com/cayleb-james2008/open-ro ~/Documents/open-ro
cd ~/Documents/open-ro
./ro start
```

Full deterministic agent steps, updates, and uninstall (keeping `my-games/`): [INSTALL.md](INSTALL.md).

</details>

<details>
<summary>Work on an existing game</summary>

- **On Roblox (or Studio-only):** `./ro new --link "https://www.roblox.com/games/ID/Name"`
- **Local folder (copied safely):** `./ro new --folder "path/to/game"`

Before testing, switch off **Enable Studio Access to API Services** in Studio so playtests never touch real player saves. See [existing game](playbook/5-grow/existing-game.md).

</details>

## How it works

1. **Session-bounded loop.** Every session starts with `./ro today` and stores plan, progress, defects, and scorecard in compaction-proof `my-games/<game>/notes.md`. Zero background timers or daemons.
2. **Study the leaders.** Finds three top games of the genre and saves reference shots in `bar/`.
3. **Build in vertical slices.** Starts from a [starter](starter/README.md) with saving, buying, menus, settings, and anti-cheat built in, using real 3D models (`./ro studio make` or script-stripped store models).
4. **Trust ladder.** Runs deterministic checks (`./ro check`, including 2027 Roblox API deadline rules) and `./ro play` at phone and computer sizes before any visual judgement.
5. **Cold independent verifier.** A fresh-context reviewer grades the 10-area scorecard against `bar/`, and blind subagents playtest from screenshots only.
6. **Launch & grow.** Goes live privately, then friends, then public. Free upright gameplay videos come first; Discord AutoMod stays on 24/7; Roblox ads stay strictly capped inside your approved spending limit.

## The workflows

Every guide starts with **Open this when** and **Done when**. Full map: [playbook/PLAYBOOK.md](playbook/PLAYBOOK.md).

| Stage | Guides |
| --- | --- |
| **Idea** | [Plan the game](playbook/1-idea/plan.md) · [Study the leaders](playbook/1-idea/study.md) |
| **Build** | [First minute](playbook/2-build/first-minute.md) · [Genre traps](playbook/2-build/genre-traps.md) · [World](playbook/2-build/world.md) · [Assets & motion](playbook/2-build/assets-and-motion.md) · [UI & signs](playbook/2-build/ui.md) · [Effects & sound](playbook/2-build/effects.md) · [Economy & shop](playbook/2-build/economy-and-shop.md) · [Systems](playbook/2-build/systems/README.md) |
| **Check** | [Craft, feel & phones](playbook/3-check/craft-and-feel.md) · [Polish scorecard](playbook/3-check/polish.md) · [Pretend players](playbook/3-check/players.md) · [Safe & fair](playbook/3-check/safe.md) · [Ready?](playbook/3-check/ready.md) |
| **Launch** | [Go live](playbook/4-launch/go-live.md) · [Store page](playbook/4-launch/store-page.md) · [Videos](playbook/4-launch/videos.md) · [Discord](playbook/4-launch/discord.md) · [Roblox ads](playbook/4-launch/roblox-ads.md) |
| **Grow** | [Session round](playbook/5-grow/daily.md) · [Updates & numbers](playbook/5-grow/updates-and-numbers.md) · [Events](playbook/5-grow/events.md) · [Existing game](playbook/5-grow/existing-game.md) · [Whole-game audit](playbook/5-grow/audit.md) |

## The tools

The agent runs these (`./ro --help`), not you:

| Job | Commands |
| --- | --- |
| Set up | `start` `connect` `clicks` `update` `me` |
| Make | `new` `study` `find` `build` `check` |
| See it | `play` `studio` |
| Publish & sell | `publish` `page` `sell` `stats` |
| Grow | `video` `post` `discord` `ads` |
| Session | `today` `allow` |

## What stays with you

- **Signing in** to Roblox, Discord, and video sites. Keys are pasted into a local page on your computer, never into chat.
- **Publishing** your game and **posting** videos.
- **Money.** Ads require your 18+ tick and explicit yes to an exact cap on `./ro allow`. Nothing is spent without it.

## What is tested, and what is not

| Area | Status |
| --- | --- |
| CLI & static checks on Windows, Mac, Linux | Automated unit and docs tests run across all three (includes 2027 Roblox API deadline checks) |
| Building from a rough idea | Demonstrated on growing/tycoon and survival tower-defense games with real 3D models and 0 script errors |
| Existing live game updates | Verified against a live Roblox game (fixes and codes published cleanly) |
| v4.0.0 cold stranger runs | **2/2 public cold agent runs passed** (new-game vertical slice with 2027 API bug injection & `.rbxl` build; existing-game byte-identical import, bad-link/token handling, honest `$20 -> ~$7` warning, free videos first, zero background scheduler) |
| Live social posting, Roblox ads, Discord setup, real Windows/Mac hardware | Tested against stand-ins; **not yet verified end-to-end on live external services or hardware** |

Nobody can promise player counts or revenue.

## Verify & Develop

```sh
python3 -B -m unittest discover -s tests -q
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). Questions go in [Discussions](https://github.com/cayleb-james2008/open-ro/discussions).

## License

MIT. Use it, fork it, ship it. Not made or endorsed by Roblox, Discord, or TikTok.
