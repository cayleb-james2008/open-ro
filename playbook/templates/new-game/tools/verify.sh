#!/usr/bin/env bash
# Every check for this game. No Studio or network needed once selene's Roblox std is cached.
set -euo pipefail
cd "$(dirname "$0")/.."

stylua --check src tests tools
selene src tests tools

for spec in tests/*.spec.luau; do
	name="$(basename "$spec" .spec.luau)"
	output="$(timeout 60 lune run "$spec" 2>&1)" || { echo "$output"; exit 1; }
	echo "$output"
	grep -q "^PASS $name (" <<<"$output" || { echo "FAIL $spec printed no PASS line"; exit 1; }
done

timeout 120 lune run tools/sim_economy.luau
python3 tools/check_names.py
mkdir -p build
rojo build default.project.json -o build/__GAME_SLUG__.rbxlx
echo "PASS verify"
