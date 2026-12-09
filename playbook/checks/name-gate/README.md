# IP / copy NameGate (portable QA helper)

A reusable version of the gate the anime card game uses: shipped text may describe a likeness, but it never contains an exact copyrighted character, place or thing name.

| File | Purpose |
|---|---|
| `NameGate.luau` | The detector: word-bounded, case-insensitive matching with an exact-case list for English-word collisions (`Todo`, `Guts`), plus Luau string-literal scanning that skips comments. |
| `copy_hygiene_config.example.luau` | Copy to `tests/copy_hygiene_config.luau` and fill: banned names, saved-compat ids, extra copy rules, roots. |
| `test_copy_hygiene.template.luau` | Copy to `tests/test_copy_hygiene.luau`: the gate run over a repo. |
| `test_name_gate.luau` | Self-test of the detector: `lune run test_name_gate.luau`. |

## Adopt it in a game repo

1. Copy `NameGate.luau` to `src/shared/Config/NameGate.luau` (or the repo's shared config folder).
2. Copy the config example to `tests/copy_hygiene_config.luau` and fill `banned` from the project's own private title-to-source mapping. Add a token only when it is a real franchise/character/place name.
3. Copy the test template to `tests/test_copy_hygiene.luau`. If the paths differ, change the two requires and `roots` in the config.
4. Run it from the repo root: `lune run tests/test_copy_hygiene.luau`.
5. Add that line to `tools/verify.sh` (or your gate list), so it runs on every build.

## Rules that keep the gate honest

- It detects names; it never renames, deletes or replaces art. Which characters, worlds and names a game uses is the owner's call.
- Keep any title-to-source mapping private. Public text uses original titles.
- `savedCompatIds` are only ids already inside player saves. Never add a new id to dodge a hit: rename the display text instead.
- A hit in an internal id is fixed by changing the id or adding a display name, not by weakening the gate.
- When the gate is wrong (a false positive), fix the matching (word boundary, case list) and add the case to the self-test.
