# Installing Open-Ro

> **Parked app (2026-12-09):** the Open-Ro app in this repo is no longer developed or released. Open-Ro is now a playbook/plugin pack for your agent — start at [`playbook/PLAYBOOK.md`](playbook/PLAYBOOK.md). The installer and binary steps below are archival only; do not install the parked app expecting updates.

## For AI agents

If the user sent you `https://github.com/cayleb-james2008/open-ro` and asked you to install Open-Ro, run these steps:

1. Check the user's operating system and install with the official checksum-verified installer:

   - **macOS or Linux:**

     ```sh
     curl -fsSL https://raw.githubusercontent.com/cayleb-james2008/open-ro/main/scripts/install.sh | sh
     ```

   - **Windows (PowerShell):**

     ```powershell
     irm https://raw.githubusercontent.com/cayleb-james2008/open-ro/main/scripts/install.ps1 | iex
     ```

2. Verify the binary is installed and prints a version:

   ```sh
   openro --version
   ```

3. Tell the user how to start and finish setup:
   - Run `openro` (opens `http://127.0.0.1:8077`; use `--no-open` to stay headless or `--port <n>` for another port).
   - Open **Settings** and connect an AI provider (OpenCode Go, an API key, or a local model).

---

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
