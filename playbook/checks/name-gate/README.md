---
type: check
status: active
updated: 2026-12-10
---

# Project copy checks

This optional helper checks project-configured copy terms and internal labels. Its name list is empty by default. Follow the selected game's preset and the owner's decisions when choosing project-specific checks; preserve existing internal IDs and character choices.

Copy `NameGate.luau`, the example configuration, and the test template into corresponding project folders when needed. Configure only the project's approved terms and source roots, then run `lune run tests/test_copy_hygiene.luau`. Run `lune run test_name_gate.luau` from this directory to check the detector.

The detector matches word boundaries, supports case-sensitive exceptions, and scans Luau string literals while skipping comments. Correct false positives in the matcher and add an example to its self-test.
