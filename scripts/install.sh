#!/bin/sh
# Install OpenRO on Linux or macOS:
#   curl -fsSL https://raw.githubusercontent.com/cayleb-james2008/open-ro/main/scripts/install.sh | sh
# Puts `openro` in ~/.local/bin (override with OPENRO_INSTALL_DIR). Checks the download first.
set -eu

repo="cayleb-james2008/open-ro"
dir="${OPENRO_INSTALL_DIR:-$HOME/.local/bin}"

case "$(uname -s)-$(uname -m)" in
  Linux-x86_64) target=x86_64-unknown-linux-gnu ;;
  Linux-aarch64 | Linux-arm64) target=aarch64-unknown-linux-gnu ;;
  Darwin-arm64) target=aarch64-apple-darwin ;;
  Darwin-x86_64) echo "OpenRO has no build for Intel Macs yet. It needs an Apple Silicon (M1 or newer) Mac." >&2; exit 1 ;;
  *) echo "OpenRO has no build for $(uname -s) $(uname -m). On Windows, use install.ps1 instead." >&2; exit 1 ;;
esac

if command -v curl >/dev/null 2>&1; then fetch() { curl -fsSL "$1" -o "$2"; }
elif command -v wget >/dev/null 2>&1; then fetch() { wget -q "$1" -O "$2"; }
else echo "Need curl or wget to download OpenRO. Install one and run this again." >&2; exit 1; fi

if command -v sha256sum >/dev/null 2>&1; then sum() { sha256sum "$1" | cut -d' ' -f1; }
elif command -v shasum >/dev/null 2>&1; then sum() { shasum -a 256 "$1" | cut -d' ' -f1; }
else echo "Need sha256sum or shasum to check the download." >&2; exit 1; fi

base="https://github.com/$repo/releases/latest/download"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

echo "Downloading OpenRO for $target ..."
fetch "$base/openro-rs-$target" "$tmp/openro" || { echo "Download failed. Check your internet connection and try again." >&2; exit 1; }
fetch "$base/SHA256SUMS" "$tmp/SHA256SUMS" || { echo "Could not download the checksum file." >&2; exit 1; }

want="$(grep " openro-rs-$target\$" "$tmp/SHA256SUMS" | cut -d' ' -f1)"
[ -n "$want" ] && [ "$(sum "$tmp/openro")" = "$want" ] || { echo "The download did not match its checksum, so it was not installed." >&2; exit 1; }

mkdir -p "$dir"
chmod +x "$tmp/openro"
mv "$tmp/openro" "$dir/openro"
echo "Installed $dir/openro"
case ":$PATH:" in
  *":$dir:"*) echo "Start it by typing: openro" ;;
  *) echo "Start it by typing: $dir/openro" ;;
esac
echo "It opens in its own window. If none appears, open http://127.0.0.1:8077 in your browser."
