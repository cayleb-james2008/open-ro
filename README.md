# <img src="docs/logo.svg" alt="" width="28" height="28" align="absmiddle" /> Open-Ro

**An open-source Roblox game-shipping playbook, 25-skill quality pack, and deterministic QA toolchain for coding agents.**

[playbook](playbook/PLAYBOOK.md) &nbsp;·&nbsp; [QA gates](playbook/checks/README.md) &nbsp;·&nbsp; [skills](skills/openro-quality/) &nbsp;·&nbsp; [docs](https://cayleb-james2008.github.io/open-ro/) &nbsp;·&nbsp; [releases](https://github.com/cayleb-james2008/open-ro/releases) &nbsp;·&nbsp; MIT

Roblox Build and Studio's own agents can generate a first playable draft for free. Open-Ro picks up after that draft: economy tuning, reference-backed art and UI, real desktop and mobile Studio playtesting, deterministic Luau quality checks, asset upload parity, gameplay preview videos, live ops, ads, and Discord setup. Publishing, prices, ad spend, and public posts remain gated on explicit owner approval ([`playbook/rules/standing-rules.md`](playbook/rules/standing-rules.md)).

## Quick start

Paste this one-line launcher into any agent that can read repository files (OpenCode, Claude Code, Codex, Antigravity):

```text
Read playbook/PLAYBOOK.md in the open-ro repo and follow it to finish and grow <game name>.
```

The agent reads [`playbook/PLAYBOOK.md`](playbook/PLAYBOOK.md), loads the standing rules and game state, pulls the exact skill folders named on each workflow, and verifies builds against the deterministic gates below before asking for approval to ship.

## Workflows

| Focus | Workflow |
| --- | --- |
| Economy, pacing, and balance | [`playbook/workflows/01-economy-and-balance.md`](playbook/workflows/01-economy-and-balance.md) |
| Icons, UI, character art, thumbnails, pixel sprites | [`playbook/workflows/02-art-pipeline.md`](playbook/workflows/02-art-pipeline.md) |
| Studio playtest, mock audits, and UI checks | [`playbook/workflows/03-qa-and-playtest.md`](playbook/workflows/03-qa-and-playtest.md) |
| Weekly update and live ops | [`playbook/workflows/04-weekly-update-and-liveops.md`](playbook/workflows/04-weekly-update-and-liveops.md) |
| Ads planning and pacing | [`playbook/workflows/05-ads.md`](playbook/workflows/05-ads.md) |
| Discord community setup and updates | [`playbook/workflows/06-discord.md`](playbook/workflows/06-discord.md) |
| Launch loop: scout, measure, grow or kill | [`playbook/workflows/07-launch-loop.md`](playbook/workflows/07-launch-loop.md) |
| Single-question game diagnostics | [`playbook/workflows/08-ask-your-game.md`](playbook/workflows/08-ask-your-game.md) |
| Gameplay preview video (Home & game page) | [`playbook/workflows/09-gameplay-video.md`](playbook/workflows/09-gameplay-video.md) |
| Update cadence and rollout (daily / 3-day / weekly) | [`playbook/workflows/10-update-cadence.md`](playbook/workflows/10-update-cadence.md) |
| Release packaging and asset parity | [`playbook/workflows/11-release-packaging.md`](playbook/workflows/11-release-packaging.md) |
| Short-form organic clips and attribution codes | [`playbook/workflows/12-short-form-and-attribution.md`](playbook/workflows/12-short-form-and-attribution.md) |

QA templates: [`e2e-walkthrough-matrix.md`](playbook/workflows/templates/e2e-walkthrough-matrix.md) and [`game-feature-map.md`](playbook/workflows/templates/game-feature-map.md) (user-POV feature map covering Core Summon/Roll, Battle/Tower, AFK Rejoin, Update Log/Codes, and Shop/Progression at `1920x1080` and `844x390`).

## Deterministic checks and QA toolchain

All ship gates live under [`playbook/checks/`](playbook/checks/README.md) and [`scripts/`](scripts/):

| Check | Path | What it catches |
| --- | --- | --- |
| `NameGate` | [`playbook/checks/name-gate/NameGate.luau`](playbook/checks/name-gate/NameGate.luau) | Scans Luau string literals (skipping comments) against project-configured copy terms while preserving internal save IDs ([guide](playbook/checks/name-gate/README.md)) |
| `verify_captures.py` | [`scripts/verify_captures.py`](scripts/verify_captures.py) | Validates real Studio screenshots: PNG signature, chunk CRCs, pixel variance (rejects blank/flat frames), and exact desktop (`1920x1080`) or mobile (`844x390`, `844x448`) viewports |
| `luau_slop_audit.py` | [`scripts/luau_slop_audit.py`](scripts/luau_slop_audit.py) | Read-only Trust Pyramid audit for Luau repos: >1,000-line non-test files, production `RunService:IsStudio()` mocks, legacy `wait()` / tiny or clustered `task.wait()` hacks, `--!nocheck` / `luacheck: ignore` / `:: any` bypasses, workaround comments, duplicate entry scripts/remote handlers, and missing user-POV feature maps ([guide](playbook/checks/luau-quality/README.md)) |
| `release_parity.py` | [`scripts/release_parity.py`](scripts/release_parity.py) | Proves `assets.lock.json`, local asset files (SHA-256 and byte size), and uploaded `rbxassetid://` mappings match before publish |
| `gameplay_video.py` | [`scripts/gameplay_video.py`](scripts/gameplay_video.py) | Records, trims, and verifies real gameplay preview clips so static stills or slow intro cards never ship as video |
| `tiktok_machine.py` + `flow_omni_video.py` | [`scripts/tiktok_machine.py`](scripts/tiktok_machine.py) | On-demand 4–6 post Roblox TikTok batch workflow (ChatGPT Image Gen keyframes + Google Flow Omni 1.2 Flash 9:16 clips + FFmpeg CTA end-cards + per-video attribution codes + fail-closed account & credit guards) |
| `validate_pack.py` | [`scripts/validate_pack.py`](scripts/validate_pack.py) | CI integrity gate checking playbook workflow links, the 25-folder skill registry, referenced script paths, and the parked-tool baseline |

### Run checks and tests

```sh
# Validate playbook links, skill registry, and script paths
python3 scripts/validate_pack.py

# Run the full Python check test suite
pytest -q scripts/

# Audit a Roblox/Luau game repo (human-readable Trust Pyramid report or --json)
python3 scripts/luau_slop_audit.py /path/to/roblox-game
python3 scripts/luau_slop_audit.py /path/to/roblox-game --json

# Verify desktop and mobile Studio playtest screenshots
python3 scripts/verify_captures.py check capture-desktop.png --viewport desktop
python3 scripts/verify_captures.py check capture-mobile.png --viewport mobile

# Verify release asset lockfile and uploaded Roblox asset mapping
python3 scripts/release_parity.py check --lock assets.lock.json --root /path/to/roblox-game
```

## Quality skill pack

[`skills/openro-quality/`](skills/openro-quality/) contains 24 focused skill folders loaded directly by workflows:

- **Art and UI:** `reference-first-craft`, `anime-art-forge`, `pixel-sprite-forge`, `icon-craft-bar`, `polished-hud`, `ui-style-lock`, `ui-style-recipes`, `ui-critic-rubric`, `placeholder-art-slots`, `content-safety`
- **3D modeling and world craft:** `reference-to-roblox-model`, `forma-modeling`, `hero-forge-quality`, `vfx-model-pipeline`, `world-craft-bar`
- **Gameplay and QA:** `roblox-craft-bar`, `aaa-roblox-workflows`, `studio-pipeline`, `game-feel-juice`, `trending-simulator-systems`
- **Growth and live ops:** `launch-loop`, `ads-optimizer`, `monetization-and-pages`, `watch-and-map`

---

## Desktop IDE (v2.5.0, archived)

> The standalone Rust + React local desktop IDE (`src/`, `frontend/`, `v2.5.0`) is preserved in this repository as an archived build; active development focuses on the playbook, skills, and QA toolchain above. See [`playbook/PARKED.md`](playbook/PARKED.md) for the timeline and scope notes.

**An agent swarm that builds Roblox game ideas end to end in a single local binary with sandboxed script execution.**

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/hero-dark.png" />
    <img src="docs/screenshots/hero-light.png" alt="Open-Ro desktop IDE while an agent team builds a sky island obby: the request and task list in the chat, and a map of the agents working on the right" width="100%" />
  </picture>
</p>

### How it works

1. **Your idea goes in.** Describe a game in the chat or pick a starter (`"Make a lava obby with checkpoints"`, `"Build a coin tycoon with a shop"`, `"Why does my sword script throw an error? Fix it."`).
2. **The swarm builds.** Agents split scripting, UI, art, and checks while you watch progress live.
3. **You approve.** Publishing, prices, Discord actions, and ad spend wait for your explicit yes.

### Gallery

<table>
  <tr>
    <td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/ship-readiness-dark.png" /><img src="docs/screenshots/ship-readiness-light.png" alt="A game built from one chat message, with the Ship tab showing what is ready and what is left" width="100%" /></picture></td>
    <td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/viewport-webgl-dark.png" /><img src="docs/screenshots/viewport-webgl-light.png" alt="Code review of the scripts the agent wrote, line by line" width="100%" /></picture></td>
  </tr>
  <tr>
    <td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/gui-designer-dark.png" /><img src="docs/screenshots/gui-designer-light.png" alt="Overview of the agent team and what each agent is doing" width="100%" /></picture></td>
    <td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/liveops-dark.png" /><img src="docs/screenshots/liveops-light.png" alt="Setting up a Discord server for the game from the chat" width="100%" /></picture></td>
  </tr>
</table>

### Install or build the archived desktop binary

**Send this repo to your agent** (follows [`INSTALL.md`](INSTALL.md), verifies checksums, checks `openro --version`):

```text
Install Open-Ro from https://github.com/cayleb-james2008/open-ro
```

**Or install with one line:**

- **macOS & Linux:**

  ```sh
  curl -fsSL https://raw.githubusercontent.com/cayleb-james2008/open-ro/main/scripts/install.sh | sh
  ```

- **Windows (PowerShell):**

  ```powershell
  irm https://raw.githubusercontent.com/cayleb-james2008/open-ro/main/scripts/install.ps1 | iex
  ```

| Platform | Binary from [latest release](https://github.com/cayleb-james2008/open-ro/releases/latest) |
| --- | --- |
| Windows (64-bit) | `openro-rs-x86_64-pc-windows-msvc.exe` |
| macOS (Apple silicon) | `openro-rs-aarch64-apple-darwin` |
| Linux (64-bit) | `openro-rs-x86_64-unknown-linux-gnu` |
| Linux (ARM64) | `openro-rs-aarch64-unknown-linux-gnu` |

<details>
<summary>Manual download, checksums, and first-run OS warnings</summary>

1. Download the file for your computer from [Releases](https://github.com/cayleb-james2008/open-ro/releases/latest) and verify its hash against `SHA256SUMS`:
   - **Windows:** `Get-FileHash .\openro-rs-x86_64-pc-windows-msvc.exe`
   - **macOS:** `shasum -a 256 openro-rs-aarch64-apple-darwin`
   - **Linux:** `sha256sum openro-rs-x86_64-unknown-linux-gnu`
2. On macOS or Linux run `chmod +x openro-rs-*` and launch `./openro-rs-*` (`http://127.0.0.1:8077`).
3. Unsigned-binary prompts on first run (only bypass after confirming `SHA256SUMS`):
   - **Windows:** click **More info** -> **Run anyway**.
   - **macOS:** run `xattr -d com.apple.quarantine ~/Downloads/openro-rs-aarch64-apple-darwin` or allow in **System Settings > Privacy & Security**.
   - Use `--no-open` for headless start, `--port <n>` for another port, or `--data-dir <dir>` to override storage.

</details>

<details>
<summary>Build from source</summary>

Requires **Rust** and **Node.js**:

```sh
npm --prefix frontend ci && npm --prefix frontend run build
cargo build --release --locked
./target/release/openro-rs
```

Tests: see [Contributing](CONTRIBUTING.md).

</details>

### Requirements and safety (desktop IDE)

- **Free & local.** Projects, settings, and keys stay in `~/.local/share/openro` (Linux), `~/Library/Application Support/OpenRO` (macOS), or `%APPDATA%\OpenRO` (Windows).
- **Bring your own model.** Connect [OpenCode Go](https://opencode.ai/go) (default), an API key, or a local model in Settings. Open-Ro never switches providers behind your back unless you configure a backup.
- **Roblox Studio optional.** Keeps a local place and exports `.rbxlx` without Studio; auto-detects Studio via Vinegar on Linux or configurable Studio MCP elsewhere. Publishing uses your own Roblox Open Cloud key.
- **Approval & sandbox gates.** Publishing, DataStore writes, Robux prices, and ad caps stay off until you approve them. On Linux with `bubblewrap`, agent scripts run with no network and only the project folder writable.

<details>
<summary>Troubleshooting</summary>

- **No model configured:** open Settings and connect one; Open-Ro refuses to guess without a model.
- **Port 8077 in use:** start with `--port 8078`.
- **No window opens:** start with `--no-open` and open the printed localhost URL.
- **Studio not detected:** open Studio first, or configure the Studio MCP command in Settings.
- **Bug reports:** [open an issue](https://github.com/cayleb-james2008/open-ro/issues) with `openro --version` and what you ran.

</details>

<details>
<summary>Architecture, evals, and security</summary>

- **Craft and verification standard:** [`docs/ROBLOX-CRAFT-CONSTITUTION.md`](docs/ROBLOX-CRAFT-CONSTITUTION.md) defines the 10 platform invariants checked across generated Lua scripts, 3D assets, UI scaling, and audio playback.
- **Process sandbox:** Agent-run scripts execute under bubblewrap on Linux with no network access and write permissions scoped strictly to the active project folder.
- **Fail-closed approvals:** Publishing live versions, updating DataStore keys, sending Discord announcements, and committing Roblox Ad spend stay blocked until explicit owner approval.
- **Rust verification suite:**

```sh
cargo test --locked
```

</details>

## Links & license

[Releases](https://github.com/cayleb-james2008/open-ro/releases) &nbsp;·&nbsp; [Changelog](CHANGELOG.md) &nbsp;·&nbsp; [Security](SECURITY.md) &nbsp;·&nbsp; [Contributing](CONTRIBUTING.md) &nbsp;·&nbsp; [Code of Conduct](CODE_OF_CONDUCT.md) &nbsp;·&nbsp; [API notes](docs/API-V011.md)

[MIT](LICENSE). Use it, fork it, ship it.