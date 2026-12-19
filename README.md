# <img src="docs/logo.svg" alt="" width="28" height="28" align="absmiddle" /> Open-Ro

**Workflows, skills and scripts that let a coding agent make and grow Roblox games.**

[start here](Home.md) &nbsp;·&nbsp; [playbook](playbook/PLAYBOOK.md) &nbsp;·&nbsp; [skills](skills/openro-quality/) &nbsp;·&nbsp; [checks](playbook/checks/README.md) &nbsp;·&nbsp; [website](https://cayleb-james2008.github.io/open-ro/) &nbsp;·&nbsp; MIT

Open-Ro is a playbook you hand to your own agent. Each method is written down as a note, and many come with code that does the work or checks it. The folder is also an [Obsidian](https://obsidian.md) vault, so you can read and edit it as linked notes.

It is for people who build Roblox games with agents such as Claude Code, Codex, OpenCode or Antigravity, and who want the game tested, polished and kept alive after the first draft. Roblox's own tools can make that draft. Open-Ro starts there.

It is not an IDE. The playbook is the product. A Rust app (`openro-rs`) lives in the same repository as the author's local service for Discord, digests and a few CLI tools; [see below](#the-local-app).

## Install

Send the repository to your agent:

```text
Read playbook/PLAYBOOK.md in https://github.com/cayleb-james2008/open-ro and follow it to finish and grow <your game>.
```

Or clone it yourself:

```sh
git clone https://github.com/cayleb-james2008/open-ro.git
```

[INSTALL.md](INSTALL.md) has the steps an agent follows, including the Python packages the scripts use.

## How it works

The agent:

1. Gets oriented at [Home.md](Home.md), which links every note.
2. Reads the [standing rules](playbook/rules/standing-rules.md) and your game's notes. The rules in the repository are the author's own, so change them to yours.
3. Picks a workflow from the [playbook](playbook/PLAYBOOK.md) and loads the skills it names.
4. Proves the result with real captures and [checks](playbook/checks/README.md).
5. Writes back what shipped and what it learned, so the next run starts further ahead.

The standing rules let tested game updates ship without asking and keep spending, price changes, ads and public posts behind your approval. Read them before the first run.

The author runs this loop with [Fleet](https://github.com/cayleb-james2008/fleet), a shared harness for coding agents. It is optional.

## Highlights

| What | How it works | Where |
| --- | --- | --- |
| **Player panel** | Cheap vision models play your game in real Studio play as different kinds of player. You get one ranked report of where they got stuck or left. Their reasons for staying or spending are modeled, not measured. | [workflow 24](playbook/workflows/24-player-panel.md) |
| **Game feel gate** | A session that knows nothing about the game looks at the screen before and after a tap and says what happened. A second one marks it. | [workflow 26](playbook/workflows/26-game-feel-gate.md) |
| **Asset fan-out** | One fresh worker per model, icon, effect or screen, then a different one scores it. | [asset jobs](skills/openro-quality/asset-jobs/SKILL.md) |
| **Video to motion** | A few seconds of video of a person becomes an R15 or R6 animation, with a film strip to compare. | [video to motion](skills/openro-quality/video-to-r6/SKILL.md) |
| **Open Cloud** | Publish a place and run Luau in it without opening Studio, using your own API key. Test game first. | [roblox_cloud.py](scripts/roblox_cloud.py) |
| **Update runs** | Play it, rank the problems, fix each with a check that fails first, compare, publish as your rules allow, record the lesson. | [workflow 23](playbook/workflows/23-update-run.md) |
| **Map building** | Plan on a grid, walk it as gray boxes, then dress it and hide the edge of the world. | [workflow 25](playbook/workflows/25-map-build.md) |
| **Thumbnails and ads** | Original thumbnail concepts tested on click-through before spending, with a spend cap. | [workflow 05](playbook/workflows/05-ads.md) |
| **Source intake** | A video or repository you send is saved, mined for lessons and built into each game it fits. | [workflow 27](playbook/workflows/27-source-intake.md) |

## Everything else

| Area | Workflows |
| --- | --- |
| Design | [core loop](playbook/workflows/38-core-loop-design.md), [economy and balance](playbook/workflows/01-economy-and-balance.md), [monetization](playbook/workflows/37-monetization.md), [art pipeline](playbook/workflows/02-art-pipeline.md), [UI taste](playbook/workflows/13-ui-taste-and-presets.md), [3D models and effects](playbook/workflows/22-object-modeling-and-vfx.md) |
| Safety and quality | [server authority and saves](playbook/workflows/36-server-authority-and-saves.md), [mobile UI and performance](playbook/workflows/40-mobile-ui-and-performance.md), [policy and localization](playbook/workflows/42-policy-moderation-localization.md), [QA and playtest](playbook/workflows/03-qa-and-playtest.md), [polish loop](playbook/workflows/03b-polish-loop.md), [test suite](playbook/workflows/20-game-test-suite-meta-workflow.md), [deep single-player audit](playbook/workflows/21-synthetic-persona-playtest.md) |
| Release | [packaging and asset parity](playbook/workflows/11-release-packaging.md), [update cadence](playbook/workflows/10-update-cadence.md), [gameplay video](playbook/workflows/09-gameplay-video.md) |
| Growth | [analytics and onboarding](playbook/workflows/39-analytics-and-onboarding.md), [live-ops safety](playbook/workflows/41-live-ops-safety.md), [launch loop](playbook/workflows/07-launch-loop.md), [live ops](playbook/workflows/04-weekly-update-and-liveops.md), [short-form clips](playbook/workflows/12-short-form-and-attribution.md), [Discord](playbook/workflows/06-discord.md), [ask your game](playbook/workflows/08-ask-your-game.md) |

The [playbook](playbook/PLAYBOOK.md) has the full list.

## Layout

| Path | What is there |
| --- | --- |
| [`playbook/`](playbook/PLAYBOOK.md) | The playbook: rules, workflows, checks, personas, per-game presets and state, Luau modules and templates. |
| [`skills/openro-quality/`](skills/openro-quality/) | One folder per skill, each with a `SKILL.md`. |
| [`decisions/`](decisions/README.md) | The owner's rulings, one `ART-*.md` file each. |
| [`scripts/`](scripts/) | Python tools the workflows run, with their tests. |
| [`docs/`](docs/) | Long-form notes, API contracts, ADRs and the [website](https://cayleb-james2008.github.io/open-ro/). |
| `src/`, `frontend/`, `service/`, `tests/` | The local app, its UI, its Discord hub and its Rust tests. |
| `Home.md`, `*.base`, `.obsidian/app.json` | The Obsidian vault: map of content and saved views. |

## What you need

- A coding agent that can read files and run commands, and your own model access.
- Python 3 and ffmpeg for most scripts. `pip install -r scripts/requirements.txt` installs the Python packages.
- Roblox Studio for playtests. The automated playtest drivers are built for Linux with Studio running on a virtual display.
- For publishing from the command line, a Roblox Open Cloud API key limited to your own games.

## Tests

The `live-pack` workflow runs these on every change to the playbook, skills, scripts or tests:

```sh
python3 scripts/validate_pack.py
python3 scripts/vault_lint.py
python3 scripts/verify_invariants.py --skip-games
pytest -q scripts tests
```

`rust-test` runs `cargo test` for the local app, and `check-ui` builds the app and drives its UI in headless Chromium.

## Limits

- Some methods depend on services you may not have, such as image and video generators. Each workflow says what it uses.
- A few notes describe the author's own games, paths and machine. Treat them as worked examples.
- The player panel's reasons for staying or spending are modeled, not measured.
- Playtest automation is Linux-first.

## The local app

Open-Ro began as a desktop game maker written in Rust. It stopped being a product on 2026-12-09, because Roblox Build and Studio's own agents now make the first draft ([why](playbook/PARKED.md)). The author still runs it locally and keeps it maintained, because some workflows call it: the Discord manager and digest ([workflow 06](playbook/workflows/06-discord.md)), `pixel-slice` and `watch-map`. It gets no public releases; the downloads on the releases page are older builds. To build it from source, see [INSTALL.md](INSTALL.md#the-local-app).

## Links

[Changelog](CHANGELOG.md) &nbsp;·&nbsp; [Security](SECURITY.md) &nbsp;·&nbsp; [Contributing](CONTRIBUTING.md) &nbsp;·&nbsp; [Code of Conduct](CODE_OF_CONDUCT.md)

[MIT](LICENSE).
