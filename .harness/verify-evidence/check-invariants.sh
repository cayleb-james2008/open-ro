#!/usr/bin/env bash
# v1.51.0 lead-owned invariant checks. Read-only. Fails closed.
set -u
WT=/home/cayleb/Work/scratch/openro-v1.51.0
MAIN=/home/cayleb/Work/projects/open-ro
fail=0
echo "== open-ro main checkout =="
head=$(git -C "$MAIN" rev-parse HEAD 2>/dev/null || echo MISSING)
dirty=$(git -C "$MAIN" status --porcelain 2>/dev/null | wc -l)
echo "HEAD=$head dirty_files=$dirty"
[ "$head" = "200f70e55c41901a88e6c73fa3ec4b9d1459c2b4" ] || { echo "FAIL: open-ro HEAD changed"; fail=1; }
[ "$dirty" -eq 0 ] || { echo "FAIL: open-ro dirty"; fail=1; }
echo "== parity gate script =="
if [ -n "$(git -C "$WT" diff -- src/bin/asset_forge_parity.py)" ]; then echo "FAIL: parity script modified"; fail=1; else echo "OK: parity script unchanged"; fi
echo "== off-limits IDs in worktree source/tests =="
changed=$(cd "$WT" && { git diff --name-only; git ls-files --others --exclude-standard; } 2>/dev/null | grep -v '^.harness/' | grep -vE '\.(md|json)$' | sort -u)
hits=0
for f in $changed; do
  [ -f "$WT/$f" ] || continue
  n=$(grep -cE '10771116814|112916648108736|10779567198|94903384555095' "$WT/$f" 2>/dev/null || true)
  if [ "$n" -gt 0 ]; then echo "offlimits in $f: $n"; hits=$((hits + n)); fi
done
echo "offlimits_hits_in_release_changes=$hits"
[ "$hits" -eq 0 ] || { echo "FAIL: off-limits IDs in release changes"; fail=1; }
echo "== verdict =="
[ "$fail" -eq 0 ] && echo "INVARIANTS_OK" || echo "INVARIANTS_FAIL"
exit "$fail"
