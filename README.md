# <img src="docs/logo.svg" alt="" width="28" height="28" align="absmiddle" /> Open-Ro

[![Checks](https://github.com/cayleb-james2008/open-ro/actions/workflows/check-ui.yml/badge.svg?branch=main)](https://github.com/cayleb-james2008/open-ro/actions/workflows/check-ui.yml)
[![Stars](https://img.shields.io/github/stars/cayleb-james2008/open-ro)](https://github.com/cayleb-james2008/open-ro/stargazers)
[![Latest release](https://img.shields.io/github/v/release/cayleb-james2008/open-ro)](https://github.com/cayleb-james2008/open-ro/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**An agent swarm that builds your Roblox game ideas end to end.** Type your idea, and a team of AI agents works on the scripts, screens, art, playtesting and a Discord for your players, while you approve the steps that matter.

It is free and open source, and runs on your own computer. It is also a young project, so expect rough edges, and [tell us](https://github.com/cayleb-james2008/open-ro/issues) when you hit one.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/hero-dark.png" />
    <img src="docs/screenshots/hero-light.png" alt="Open-Ro while an agent team builds a sky island obby: the request and task list in the chat, and a map of the agents working on the right" width="100%" />
  </picture>
</p>

## How it works

1. **Your idea goes in.** Describe the game in the chat, or pick a starter.
2. **The swarm builds.** Agents split the work and show you their progress.
3. **You approve.** Publishing, prices and spending wait for your yes.

## Quick start

Open the [latest release](https://github.com/cayleb-james2008/open-ro/releases/latest) and download the file for your computer.

| Your computer | File |
| --- | --- |
| Windows (64-bit) | `openro-rs-x86_64-pc-windows-msvc.exe` |
| Mac (Apple silicon) | `openro-rs-aarch64-apple-darwin` |
| Linux (64-bit) | `openro-rs-x86_64-unknown-linux-gnu` |
| Linux (ARM) | `openro-rs-aarch64-unknown-linux-gnu` |

**Or install with one line.** On Mac and Linux, paste this into Terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/cayleb-james2008/open-ro/main/scripts/install.sh | sh
```

On Windows, paste this into PowerShell:

```powershell
irm https://raw.githubusercontent.com/cayleb-james2008/open-ro/main/scripts/install.ps1 | iex
```

Both check the download against the published checksum before installing. Or do it by hand:

1. **Download** the file above. On Mac and Linux, make it runnable: `chmod +x openro-rs-*`.
2. **Run it.** Double-click it on Windows, or run it from a terminal on Mac and Linux. A window opens at `http://127.0.0.1:8077`.
3. **Connect an AI model** in Settings (see below), then type what you want to make.

### If Windows or Mac shows a warning

Open-Ro is not signed with a paid developer certificate, so Windows and Mac show a warning the first time. That is normal for free open-source apps. Only continue if you downloaded the file from the release page above (see [Check your download](#check-your-download)).

- **Windows** ("Windows protected your PC"): click **More info**, then **Run anyway**.
- **Mac** ("cannot be opened" or "cannot verify"): open **System Settings > Privacy & Security**, scroll down to the message about Open-Ro and click **Open Anyway**, then confirm. Or, in Terminal, run `xattr -d com.apple.quarantine ~/Downloads/openro-rs-aarch64-apple-darwin` (use the file you downloaded) and start it again.
- **Skip the warning entirely:** the one-line install above does not trigger it on Mac or Linux.

To start without opening a window, run it with `--no-open` and visit `http://127.0.0.1:8077` in your browser. `--port <number>` changes the port and `--data-dir <folder>` changes where your projects are kept (default: [your user data folder](#safety-and-approvals)).

### Check your download

The one-line install does this for you. By hand, print the file's checksum and compare it with the line for that file in `SHA256SUMS` on the release page. They must match exactly.

- **Windows** (PowerShell): `Get-FileHash .\openro-rs-x86_64-pc-windows-msvc.exe`
- **Mac:** `shasum -a 256 openro-rs-aarch64-apple-darwin`
- **Linux:** `sha256sum openro-rs-x86_64-unknown-linux-gnu`

## What you can say

Pick a starter or write your own. For example:

- "Make a lava obby with checkpoints."
- "Build a coin tycoon with a shop."
- "Add a daily reward and a VIP game pass."
- "Why does my sword script throw an error? Fix it."
- "Check whether this game is ready to publish."

A team of agents takes each build request. Next to the chat you can follow them, review the code they wrote, browse assets, and open the Ship tab for a readiness check before you publish.

## What it needs and what it costs

- **The app is free** and open source (MIT).
- **An AI model.** Open-Ro does not include one. Bring your own: an [OpenCode Go](https://opencode.ai/go) key (the easy default), another OpenAI-compatible provider with your key, or a model running on your own computer. Whatever the provider charges is between you and them.
- **On the current download (2.4.0)** there is no OpenCode Go button yet. In Settings, choose the OpenAI-compatible option, enter `https://opencode.ai/inference/go/openai/v1` as the address, `hy4-flash-free` as the model, and paste your key. If you have the Antigravity CLI installed, 2.4.0 picks it on its own. The next release makes OpenCode Go the default and drops Antigravity.
- **Roblox Studio is optional.** Without it, Open-Ro keeps the game in its own local place and exports a standard `.rbxlx` file you can open in Studio. A live Studio connection is auto-detected on Linux through Vinegar; on other systems you can point Settings at a Studio MCP command. Playing your game in Roblox itself needs Roblox, as usual.
- **Publishing and monetization** need a Roblox Open Cloud API key from your own account.

## Safety and approvals

- Everything runs on your computer. Your projects, settings and keys stay in the data folder: `~/.local/share/openro` on Linux, `~/Library/Application Support/OpenRO` on Mac, `%APPDATA%\OpenRO` on Windows (or `openro-data` if you already have one where you start it).
- The agent cannot publish a live version, change DataStore values, broadcast messages, or set Robux prices on its own. Those wait for your explicit yes.
- Prices stay unapproved until you approve them. The Discord and Roblox Ads tools can propose spending, but only you can approve it, and ads do not spend anything until you set a cap.
- Code the agent writes is checked before you ship, and the Ship tab shows what still needs attention.
- On Linux with bubblewrap installed, agent-written scripts run in a sandbox with no network and only your project folder writable.

More detail is in [SECURITY.md](SECURITY.md) and the [CHANGELOG](CHANGELOG.md).

## Troubleshooting

- **The chat says no model is configured.** Open Settings and connect one. Without a model the chat refuses to guess.
- **Port 8077 is in use.** Start with `--port 8078` (or any free port).
- **No window opens.** Start with `--no-open` and open the address in your browser.
- **Mac or Linux says permission denied.** Run `chmod +x` on the file first.
- **Studio is not detected.** That is fine, the local place works without it. Open Studio first and give it a few seconds, or use Settings to set the Studio connection.
- **Something else.** [Open an issue](https://github.com/cayleb-james2008/open-ro/issues) with your version (`openro --version` after the one-line install, or run the file you downloaded with `--version`) and what you typed.

## Build it yourself

You need Rust and Node.js.

```sh
npm --prefix frontend ci && npm --prefix frontend run build
cargo build --release --locked
./target/release/openro-rs
```

Tests: see [Contributing](CONTRIBUTING.md).

## More screenshots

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

## Links

[Releases](https://github.com/cayleb-james2008/open-ro/releases) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Code of Conduct](CODE_OF_CONDUCT.md) · [API notes](docs/API-V011.md)
