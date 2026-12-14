#!/usr/bin/env python3
"""Fail when a source he sent has no line in the integration ledger (playbook/workflows/27-source-intake.md)."""
import re
import sys
from pathlib import Path

VAULT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "Work/vault"

ledger = (VAULT / "projects/open-ro-integration.md").read_text()
missing = [p.name for p in sorted((VAULT / "references").glob("*.md"))
           if re.search(r"^url:", p.read_text(), re.M) and p.name not in ledger]
print("\n".join(missing))
print(f"ledger_check: {'FAIL, %d sources not listed' % len(missing) if missing else 'PASS'}")
sys.exit(1 if missing else 0)
