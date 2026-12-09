# <img src="docs/logo.svg" alt="" width="28" height="28" align="absmiddle" /> Open-Ro

> **Update 2026-12-09:** Roblox Build and Studio's agents now make the first draft for free, so Open-Ro is now a **playbook**: the workflows, skills and rules agents follow to finish, grow and run a Roblox game. Start at [`playbook/PLAYBOOK.md`](playbook/PLAYBOOK.md). The app below is parked (kept, not developed or released); see [`playbook/PARKED.md`](playbook/PARKED.md).

**An agent swarm that builds your Roblox game ideas end to end, running locally on your computer.**

[docs](https://cayleb-james2008.github.io/open-ro/) &nbsp;·&nbsp; single local binary &nbsp;·&nbsp; sandboxed builds &nbsp;·&nbsp; [install guide](INSTALL.md) &nbsp;·&nbsp; [releases](https://github.com/cayleb-james2008/open-ro/releases) &nbsp;·&nbsp; MIT

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/hero-dark.png" />
    <img src="docs/screenshots/hero-light.png" alt="Open-Ro while an agent team builds a sky island obby: the request and task list in the chat, and a map of the agents working on the right" width="100%" />
  </picture>
</p>

Type your game idea and a team of agents builds the scripts, screens, art, playtests, and Discord community setup while you approve publishing, prices, and spending. Open-Ro is free, open source, and young; [open an issue](https://github.com/cayleb-james2008/open-ro/issues) if you hit a rough edge.

## Install

**Send this repo to your agent:**

```text
Install Open-Ro from https://github.com/cayleb-james2008/open-ro
```

Agents follow [INSTALL.md](INSTALL.md), run the checksum-verified installer for your OS, verify `openro --version`, and guide you to Settings.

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

## How it works

1. **Your idea goes in.** Describe the game in the chat, or pick a starter (`"Make a lava obby with checkpoints"`, `"Build a coin tycoon with a shop"`, `"Why does my sword script throw an error? Fix it."`).
2. **The swarm builds.** Agents split scripting, UI, art, and checks while you watch progress live.
3. **You approve.** Publishing, prices, Discord actions, and ad spend wait for your explicit yes.

## Gallery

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

## Requirements and safety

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
- **Verification suite:**

```sh
cargo test --locked
```

</details>

## Links & license

[Releases](https://github.com/cayleb-james2008/open-ro/releases) &nbsp;·&nbsp; [Changelog](CHANGELOG.md) &nbsp;·&nbsp; [Security](SECURITY.md) &nbsp;·&nbsp; [Contributing](CONTRIBUTING.md) &nbsp;·&nbsp; [Code of Conduct](CODE_OF_CONDUCT.md) &nbsp;·&nbsp; [API notes](docs/API-V011.md)

[MIT](LICENSE). Use it, fork it, ship it.
