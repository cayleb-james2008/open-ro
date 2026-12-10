# Release packaging and asset parity
Skills: `launch-loop`, `monetization-and-pages`. Tool: `scripts/release_parity.py`.
Release and upload authority: `../rules/standing-rules.md` and the selected game preset; prepare local artifacts first and ask where authorization is required.
1. **One lock per game.** `assets.lock.json` at the project root maps each logical asset key to its file path, sha256, byte size and uploaded `assetId`. A missing id means "not uploaded yet"; nothing else does.
2. **Upload incrementally.** `python3 scripts/release_parity.py pending --lock assets.lock.json` lists the queue. Upload only those, then record each id: `record --lock ... --key <key> --asset-id <id>`. The lock keeps a `.bak`; overwriting a different existing id needs `--force` and a written reason in `state/<game>.md`.
3. **Parity before every publish.** Run the game's `tools/build_release.py` (or whatever writes the asset mapping), then `python3 scripts/release_parity.py check --lock assets.lock.json --root . --mapping <mapping.json> --assets-dir assets --strict`. It fails on a changed or missing file, a reused asset id, a mapping that disagrees with the lock, an unhashed entry or an orphan file. Red blocks the publish.
4. **Never hand-edit ids into the mapping.** The mapping comes from the lock; if they disagree, the upload is wrong, not the checker.
5. **Same gate in every game repo.** Record the lock path and the last green check date in `state/<game>.md`, so the next release starts from a known-good lock.
