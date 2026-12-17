---
type: adr
status: accepted
updated: 2026-12-17
---

# ADR-0003: Trust Ladder Consolidation & `factory.py` Decomposition Plan

- **Status:** Accepted (Phase 2 Complete, 2026-12-17)
- **Door:** Two-Way
- **Primary Sources:** [`scripts/factory.py`](../../scripts/factory.py), [`scripts/validate_pack.py`](../../scripts/validate_pack.py), [`scripts/vault_lint.py`](../../scripts/vault_lint.py), [`playbook/factory.json`](../../playbook/factory.json), [`CODING_STANDARDS.md`](../../CODING_STANDARDS.md)

## Context

`scripts/factory.py` has grown to `1,845` lines and combines CLI routing, gate execution and JSON summarization, game status assessment, template scaffolding, Discord digest generation, and manifest helpers in one file. Meanwhile, Open-Ro's repo-level invariants are split across separate commands (`validate_pack.py`, `vault_lint.py`), leaving strategic spine presence, god-file growth, machine-specific `/home/<user>` path leaks, and 2027 Roblox API deadlines unchecked by a single deterministic gate.

## Decision

1. **Single Repo-Level Invariant Gate (`scripts/verify_invariants.py`):**
   - Consolidate fast offline repo checks into one deterministic script wired into [`playbook/factory.json`](../../playbook/factory.json):
     1. Pack integrity (`scripts/validate_pack.py`)
     2. Vault links, frontmatter, and `.base` syntax (`scripts/vault_lint.py`)
     3. Strategic Context Spine presence (`GLOSSARY.md`, `SCOPE.md`, `CODING_STANDARDS.md`, `docs/adr/0001..0003`)
     4. God-file line ceiling on `scripts/factory.py` (`<= 1,550` lines)
     5. Zero `/home/<user>` machine paths across active docs, ADRs, rules, workflows, presets, decisions, and non-test scripts
     6. 2027 Roblox API deadline static scan (`scripts/roblox_deadline_audit.py`) across active game repositories
2. **Staged Deep-Module Decomposition of `scripts/factory.py`:**
   - **Phase 1 (Active):** Lock the `1,900`-line ceiling in `scripts/verify_invariants.py` and ship standalone `scripts/roblox_deadline_audit.py` + `scripts/verify_invariants.py` with full pytest suites.
   - **Phase 2 (Implemented, 2026-12-17):** Extracted gate planning, execution, JSON summarization, and report storage (`gate_plan`, `execute_gate`, `run_gate_set`, `summarize_gate_output`, `read_latest_gate`, `print_gate_report`) into [`scripts/factory_gates.py`](../../scripts/factory_gates.py) with [`tests/test_factory_gates.py`](../../tests/test_factory_gates.py), reducing `factory.py` from `1,845L` to `1,472L` (`<= 1,500L`) and tightening `FACTORY_MAX_LINES` from `1900` to `1550` in [`scripts/verify_invariants.py`](../../scripts/verify_invariants.py).
   - **Phase 3 (Subsequent Seams):** Extract scaffolding & registry updates (`scaffold`, `register_game`, `template_dir`) into `scripts/factory_scaffold.py` and game evidence assessment (`assess_game`, `player_evidence`, `next_after_checks`) into `scripts/factory_assess.py`, lowering the `factory.py` ceiling to `<= 1,100` lines while preserving every CLI subcommand and exit code.
3. **Deletion Test Discipline:** Only extract seams with clear data boundaries and direct unit tests; keep small shared helpers (`atomic_write`, `slugify`, `load_games`) together rather than fracturing into trivial files.

## Consequences

- Agents run one command (`python3 scripts/verify_invariants.py`) before claiming repo work complete.
- `scripts/factory.py` cannot silently accumulate new monolith features past `1,550` lines.
- Upcoming 2027 Roblox breaking changes (`RejectCharacterDeletions`, `PlayerOwnsBundleAsync`, `GetProductInfoAsync.ProductId`) move from prose radar notes (Trust Ladder L0) to automated static checks (Trust Ladder L2).
