# Installing Open-Ro

Open-Ro is a playbook your agent reads. There is no app to install.

## For AI agents

If the user sent you `https://github.com/cayleb-james2008/open-ro` and asked you to install or set up Open-Ro:

1. Clone it: `git clone https://github.com/cayleb-james2008/open-ro.git`
2. For the scripts, install Python 3 and ffmpeg, then `pip install -r scripts/requirements.txt` in a virtual environment.
3. Read [`playbook/PLAYBOOK.md`](playbook/PLAYBOOK.md). Ask which game to work on, and have the user check [the standing rules](playbook/rules/standing-rules.md), which are the author's own.

## The parked desktop app

Everything below is archival. The app is [parked](playbook/PARKED.md) and gets no updates. Do not install it unless the user asks for the old app by name.

## Prebuilt binaries

Download directly from the [latest release](https://github.com/cayleb-james2008/open-ro/releases/latest) and compare against `SHA256SUMS`:

| Platform | Asset | Checksum command |
| --- | --- | --- |
| Windows (64-bit) | `openro-rs-x86_64-pc-windows-msvc.exe` | `Get-FileHash .\openro-rs-x86_64-pc-windows-msvc.exe` |
| macOS (Apple silicon) | `openro-rs-aarch64-apple-darwin` | `shasum -a 256 openro-rs-aarch64-apple-darwin` |
| Linux (64-bit) | `openro-rs-x86_64-unknown-linux-gnu` | `sha256sum openro-rs-x86_64-unknown-linux-gnu` |
| Linux (ARM64) | `openro-rs-aarch64-unknown-linux-gnu` | `sha256sum openro-rs-aarch64-unknown-linux-gnu` |

On macOS or Linux, make the downloaded binary executable with `chmod +x openro-rs-*`.

### First-run OS warnings (manual downloads)

Open-Ro releases are not signed with a paid developer certificate. Verify the file hash against `SHA256SUMS` before bypassing OS prompts (the one-line installer verifies checksums and avoids macOS Gatekeeper quarantine):

- **Windows ("Windows protected your PC"):** click **More info**, then **Run anyway**.
- **macOS ("cannot be opened"):** run `xattr -d com.apple.quarantine ~/Downloads/openro-rs-aarch64-apple-darwin` or allow it in **System Settings > Privacy & Security**.

## Build from source

Requires **Rust** and **Node.js**:

```sh
git clone https://github.com/cayleb-james2008/open-ro.git
cd open-ro
npm --prefix frontend ci && npm --prefix frontend run build
cargo build --release --locked
./target/release/openro-rs
```
