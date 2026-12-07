# Releasing Open-Ro

## How a release happens

`.github/workflows/release.yml` runs on every push to `main`. If `Cargo.toml` carries a version that has no GitHub release yet, it builds the four targets (Linux x86_64 and arm64, macOS arm64, Windows x64), checks each binary's `--version`, writes `SHA256SUMS` and runs `gh release create vX.Y.Z`. The release notes are the `## [X.Y.Z]` section of `CHANGELOG.md` (the build fails if that section is missing). A push that does not change the version does nothing, so merging a version bump **is** the release.

The in-app updater and `scripts/install.sh` / `scripts/install.ps1` read the latest release and verify its `SHA256SUMS`, so a release must always carry all four assets plus `SHA256SUMS`.

## Version policy (semantic versioning)

- **Patch** (2.4.1): bug fixes and docs only.
- **Minor** (2.5.0): new features and new endpoints that keep existing projects, data folders, saved settings and `/api/*` answers working.
- **Major** (3.0.0): anything that can break an existing install or script: a removed or renamed endpoint or setting, a data-folder format change that older versions cannot read, dropping a platform.

Only the version in `Cargo.toml` is authoritative. `frontend/package.json` carries the same number for tidiness; bump both together.

## Checklist

1. `main` is green (check-ui and the Rust test suite).
2. Rename `## [Unreleased]` in `CHANGELOG.md` to `## [X.Y.Z] - YYYY-MM-DD` and add a fresh empty `## [Unreleased]` above it. Lead with a two or three line summary in plain words; one bullet per change that a player or developer would notice.
3. Bump `version` in `Cargo.toml` (and run `cargo update -p openro-rs --offline` so `Cargo.lock` follows) and `frontend/package.json`.
4. Open a PR; when it is green, squash-merge. That merge publishes the release.
5. After the workflow finishes, run `scripts/install.sh` on a clean machine and check `openro --version`.

## Next release

Everything since v2.3.0 (Discord helper, Roblox Ads growth tools, Forma models, the fast-answer and long-build work, sandbox hardening) is additive, so the next release is **v2.4.0**. Use v3.0.0 only if a launch change breaks an existing install.
