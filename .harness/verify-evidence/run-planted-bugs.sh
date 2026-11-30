#!/usr/bin/env bash
# v1.52.0 lead-owned planted-bug / invariant evidence harness.
# Every line written to planted-bugs.log comes from an observed command exit.
set -uo pipefail
ROOT=/home/cayleb/Work/scratch/openro-v1.52.0
LOG="$ROOT/.harness/verify-evidence/planted-bugs.log"
export CARGO_TARGET_DIR=/home/cayleb/Work/scratch/cargo-target-openro-1520
: > "$LOG"
cd "$ROOT" || exit 1
status=0
say() { echo "$1" | tee -a "$LOG"; }
check() {
  local name="$1"; shift
  if "$@" >>"$LOG" 2>&1; then say "PASS $name"; else say "FAIL $name"; status=1; fi
}
check "I1_MAIN_CHECKOUT_CLEAN" bash -c 'test "$(git -C /home/cayleb/Work/projects/open-ro rev-parse HEAD)" = 200f70e55c41901a88e6c73fa3ec4b9d1459c2b4 && test -z "$(git -C /home/cayleb/Work/projects/open-ro status --porcelain)"'
check "I2_PARITY_BYTE_IDENTICAL" git diff --exit-code -- src/bin/asset_forge_parity.py
check "I3_NO_OFF_LIMITS_IDS" bash -c '! git diff -U0 -- src/studio_embed.rs src/playtest.rs src/asset_forge.rs src/teamwork.rs src/swarm_default.rs frontend/src/app/AssetForgePanel.tsx | grep "^+" | grep -E "10771116814|112916648108736|10779567198|94903384555095" && ! grep -RInE "10771116814|112916648108736|10779567198|94903384555095" tests/v152_*.rs 2>/dev/null'
check "I4_SECRET_FREE_CHANGED_SURFACES" bash -c '! git diff -U0 | grep "^+" | grep -E "sk-[A-Za-z0-9]{12,}|BEGIN (RSA|OPENSSH|EC) PRIVATE KEY"'
check "I5_OWNER_RULE_155" bash -c '! grep -RIn "Rune" frontend/src/app/AssetForgePanel.tsx'
check "A_PLANTED_BUGS" cargo test --offline --test v152_studio_capture_readiness
check "B_AUTOPRODUCE_FAIL_CLOSED" cargo test --offline --test v152_forge_autoproduce
check "C_SWARM_CONTRACT_DISCIPLINE" cargo test --offline --test v152_swarm_resume_and_contract
check "OWNERSHIP_TEST_FILES_PRESENT" bash -c 'test -f tests/v152_studio_capture_readiness.rs && test -f tests/v152_forge_autoproduce.rs && test -f tests/v152_swarm_resume_and_contract.rs'
if [ "$status" -eq 0 ]; then
  say OWNERSHIP_OK
  say ALL_PLANTED_BUGS_DETECTED
  say AUTOPRODUCE_FAIL_CLOSED
else
  say PLANTED_BUGS_INCOMPLETE
fi
exit "$status"
