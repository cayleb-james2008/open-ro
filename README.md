# <img src="docs/logo.svg" alt="" width="28" height="28" align="absmiddle" /> Open-Ro

**A workflow library that AI agents follow to make, launch and grow Roblox games.**

[![Check](https://github.com/cayleb-james2008/open-ro/actions/workflows/check.yml/badge.svg)](https://github.com/cayleb-james2008/open-ro/actions/workflows/check.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-b81a6e)](LICENSE)
[![Release](https://img.shields.io/github/v/release/cayleb-james2008/open-ro?color=b81a6e)](https://github.com/cayleb-james2008/open-ro/releases/latest)

[Website](https://cayleb-james2008.github.io/open-ro/) · [Playbook](playbook/PLAYBOOK.md) · [What changed](CHANGELOG.md) · [Questions](https://github.com/cayleb-james2008/open-ro/discussions)

> [!IMPORTANT]
> **AI agents:** somebody sent you this link so that you do the work. Open [START.md](START.md) and follow it from the top.

<img src="docs/banner.svg" alt="A rough idea, then study, build, quality and publish" width="100%">

## Start

Send this to an AI agent that can work on your computer, with your own rough idea in it:

```text
Use https://github.com/cayleb-james2008/open-ro to make a Roblox game where you grow lemons and sell them
```

Already have a game? Say that instead, and give the agent its Roblox link or the folder it is in. A folder is copied, so yours stays as it is.

### What you need

| You need | Details |
| --- | --- |
| **An AI agent** that can run commands and edit files | For example the ChatGPT or Claude desktop apps, Antigravity or OpenCode. A web chat or a phone app cannot do this |
| **A Windows PC or a Mac** | Roblox Studio does not run anywhere else |
| **[Roblox Studio](https://create.roblox.com/)** | Free. The agent gives you the exact clicks to connect it |

You do not install anything else by hand: `./ro start` fetches the free tools.

## How it works

1. **The agent takes your idea** and decides the details itself. It does not interview you.
2. **It studies three top games** of the same type. They are the bar.
3. **It builds the first minute** from a [starter](starter/README.md) that already has saving, buying, menus, settings and protection against cheaters.
4. **It plays the game** on a phone screen and a computer screen, and looks at the pictures, errors and screen problems.
5. **It improves in rounds**, against a [score table](playbook/3-check/polish.md): main action, first minute, coming back, playing together, look, sound, feel, phones, shop, icon.
6. **It puts the game online** when you say so, then keeps looking after it.

## The workflows

Each guide is one job, and says when to open it and how to tell it is done.

| Stage | Guides |
| --- | --- |
| **Idea** | [From idea to game](playbook/1-idea/idea.md) · [What the player does](playbook/1-idea/core-loop.md) · [Study the leaders](playbook/1-idea/study.md) |
| **Build** | [First minute](playbook/2-build/first-minute.md) · [World](playbook/2-build/world.md) · [Models](playbook/2-build/models.md) · [Characters](playbook/2-build/characters.md) · [Animation](playbook/2-build/animation.md) · [Screens](playbook/2-build/screens.md) · [Effects and sound](playbook/2-build/effects.md) · [Economy](playbook/2-build/economy.md) · [Selling](playbook/2-build/selling.md) |
| **Systems** | [Rounds, enemies, fighting, pets, items, land, obstacles, towers, tasks, talking, top lists](playbook/2-build/systems/README.md) |
| **Game types** | [Tycoon, obby, tower defense, survival, racing, roleplay, collecting and more](playbook/2-build/recipes/README.md) |
| **Quality** | [Make it as good as the best](playbook/3-check/polish.md) · [Look](playbook/3-check/look.md) · [Feel](playbook/3-check/feel.md) · [Phones](playbook/3-check/phones.md) · [Play like a stranger](playbook/3-check/players.md) · [Safe and fair](playbook/3-check/safe.md) · [Ready?](playbook/3-check/ready.md) |
| **Launch** | [Go live](playbook/4-launch/go-live.md) · [Game page](playbook/4-launch/store-page.md) · [Discord](playbook/4-launch/discord.md) · [Videos](playbook/4-launch/videos.md) · [Stories](playbook/4-launch/stories.md) · [Roblox ads](playbook/4-launch/roblox-ads.md) |
| **Grow** | [Daily round](playbook/5-grow/daily.md) · [Numbers](playbook/5-grow/numbers.md) · [Updates](playbook/5-grow/updates.md) · [Events](playbook/5-grow/events.md) · [A game you have](playbook/5-grow/existing-game.md) · [Full audit](playbook/5-grow/audit.md) |

## The tools

The guides are the product. The commands only do what an agent cannot do by itself. The agent runs them, not you (`./ro --help`).

| Job | Commands |
| --- | --- |
| Set up | `start` `connect` `clicks` `update` `me` |
| Make | `new` `study` `find` `build` `check` |
| See it | `play` `studio` |
| Publish and sell | `publish` `page` `sell` `stats` |
| Grow | `video` `post` `discord` `ads` |
| Every day | `today` `schedule` `allow` |

## What stays with you

- **Signing in** to Roblox, Discord and video sites. Keys are typed into a page on your own computer, never into the chat.
- **Publishing** your game and **posting** videos.
- **Money.** Ads need your tick that you are 18 or older and a yes to an exact amount. Nothing is spent without it.

## What is tested, and what is not

| | State |
| --- | --- |
| Commands on Windows, Mac and Linux | Automated tests run on all three (Windows skips port-exhaustion ads tests) |
| A game from one rough idea | Run on two genres (growing/tycoon and survival tower defense) with real 3D models, 0 script errors, and cold reviews; still needs human visual/sound polish and live publish to match top games |
| An existing live game update | Verified on a live Roblox game (codes and fixes published with 0 diff) |
| Three beginner tests | Simulated 3 beginners (build: playable game; Discord and ads: offline flows worked and kept user files untouched; live services still require real accounts) |
| Short-story videos | Added a 3-style headless Blender blocky-character renderer (`storybook-knit`, `vinyl-toy`, `comic-block`) with story captions (`--style`) |
| Posting videos, Roblox ads, real Discord setup, real Roblox publish/products/numbers, real Windows PC or Mac | Tested against stand-ins. **Not yet run on the real services or hardware** |

How good the game gets depends on your AI agent and on how long it works. Nobody can promise players.

## In this repository

| Path | What is in it |
| --- | --- |
| [`START.md`](START.md) | Where an agent begins |
| [`AGENTS.md`](AGENTS.md) | The rules it follows |
| [`playbook/`](playbook/PLAYBOOK.md) | The workflows. The folder also opens in Obsidian |
| [`starter/`](starter/README.md) | What every new game is made from |
| `openro/`, `ro`, `ro.cmd` | The commands |
| `my-games/` | Created on your computer for your games. Never uploaded by Open-Ro's repository |

## Help and contributing

Stuck? See [when you are stuck](playbook/help/stuck.md) or ask in [Discussions](https://github.com/cayleb-james2008/open-ro/discussions). To help with Open-Ro, read [CONTRIBUTING.md](CONTRIBUTING.md). To report a security problem, see [SECURITY.md](SECURITY.md).

[MIT](LICENSE). Not made or endorsed by Roblox, Discord or TikTok.
