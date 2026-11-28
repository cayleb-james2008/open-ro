# Asset Forge v1.40.0

A first-class, reusable **Reference-Blended Sheet -> Image-to-3D -> Blender
Polish** pipeline. The core lives in `src/asset_forge.rs` and is pure Rust:
no HTTP, no GUI, no credentials, no `/tmp` work files.

## Stage machine

```
Idle -> Sheet -> ImageTo3D -> BlenderPolish -> Qc -> Approved
                    ^                             |
                    |                             v
                    +----------- Rejected <--------+
```

`plan_stage(from)` returns the natural next stage;
`ensure_transition(from, to)` validates any explicit jump. The table in
`valid_transitions` is the only source of truth. An illegal jump returns
`invalid forge transition X -> Y`. `Approved` is terminal. A rejected asset
may go back to `Sheet` for rework.

## Actions

All actions are handled by
`handle_forge_action(&mut ForgeManager, action, body, project_dir)`. The
server wrapper may accept them over `POST /api/projects/:slug/assets/forge/<action>`.

| Action | Transition | What it does |
|---|---|---|
| `forge/reference` | none | Decodes a base64 PNG/JPEG/WebP into `<project>/art/forge/<key>/refs/`, hashes it. |
| `forge/sheet` | Idle/Rejected -> Sheet | Assembles a secret-free orthographic prompt, writes `sheet-prompt.txt`, records an optional supplied sheet and its sha256. Returns `generate_request` for the existing `/api/art/generate` route. |
| `forge/mesh` | Sheet -> ImageTo3D | Probes the image-to-3D provider, spawns it by exact PID with a bounded timeout, finds `mesh.glb`/`mesh.obj`, records hash + provider. |
| `forge/polish` | ImageTo3D -> BlenderPolish | Runs `/usr/bin/blender -b --python src/bin/asset_forge_polish.py`, writes `polished.glb`, `polish-audit.json`, and an 8-angle `contact-sheet.png`. |
| `forge/qc` | BlenderPolish -> Qc | Runs the repo's GLB/OBJ geometry metrics against `taste.dna.json` 3D gate. |
| `forge/approve` | Qc -> Approved | Requires `qc.passed == true`. |
| `forge/reject` | Qc -> Rejected | Records a redacted reason; rework returns to Sheet. |
| `forge/status` | none | Stage, legal next stages, artifact paths, QC summary. |
| `forge/manifest` | none | Full provenance manifest, also written to `art/forge/<key>/manifest.json`. |

## Prompt assembly

`build_sheet_prompt(mode, tokens, reference)` is pure and testable.

* `character_sheet`: accepts `subject`, `meme`, `rig` (R6/R15),
  `base_sheet` (a bundled/project Roblox front/side/back orthographic
  turnaround), and an optional reference image path or note. Produces a
  3-cell FRONT/SIDE/BACK neutral-grey sheet prompt with Roblox-safe stylized
  proportions and an explicit copyright-safe negative list.
* `prop_tool_sheet`: accepts `subject`, `dimensions` (width/depth/height
  in Roblox studs), `style_tokens`, and an optional nested `dna` object read
  from `taste.dna.json`. Explicitly formats the sheet for image-to-3D
  generators (single isolated object per cell, flat background, no perspective).

Every free-text fragment is length-capped and passed through a redactor that
removes key/secret/token/password patterns, `sk-`/`AIza` prefixed values and
long hex blobs. Provider credentials are never read, written into prompts,
manifests, logs or errors, or invented.

## Image-to-3D provider

`ImageTo3dProvider` is an enum with two plug points:

* `LocalTripoSr` (default) probes `OPENRO_TRIPOSR_ROOT` (default
  `/home/cayleb/Work/scratch/img2mesh`), its `venv/bin/python`,
  `TripoSR/run.py` and the cached Hugging Face `stabilityai/TripoSR`
  weights. Missing pieces produce `image-to-3D provider unavailable: ...`.
  The command is the proven local CPU path:
  `python run.py <sheet> --device cpu --pretrained-model-name-or-path stabilityai/TripoSR --mc-resolution 128 --model-save-format glb --no-remove-bg --output-dir <work>`.
  `--no-remove-bg` is the default because the forge sheet already has a
  neutral grey background and rembg would need a network download. Set
  `remove_background: true` to override.
* `Hosted` is present as an explicit plug point and deliberately returns
  `provider unavailable`; no hosted credentials or off-machine uploads are
  enabled.

Children are spawned with `Command::spawn`, polled by exact PID, and killed
only by that PID on timeout. stdout/stderr go to a log file inside the project
so pipes cannot deadlock. Timeouts: 240 s for mesh, 300 s for Blender.

## Blender polish

`src/bin/asset_forge_polish.py` is checked in and embedded via
`include_str!` so the binary is standalone. Headless only:
`blender --background --factory-startup --python-exit-code 1 --python <script> -- <input> <out> [target_span] [resolution] [angles]`.

It normalises uniform scale to a target span (default 2 studs), moves the
ground pivot so the exported glTF has `Y=0` (Blender is Z-up, glTF export is
Y-up), runs bmesh remove-doubles/dissolve-degenerate/recalc-normals, applies a
conservative decimate (ratio >= 0.5, only above 12k triangles), keeps all
materials/images untouched, exports `polished.glb` with kwargs filtered
against the installed Blender RNA, renders 8 orthographic angles and writes
`polish-audit.json`. Nothing is written outside the output directory.

## Provenance manifest

`<project>/art/forge/<key>/manifest.json` contains schema, key, mode, stage,
prompt (text/reference/redacted tokens), provider name + version, input/output
roles with sha256 hashes, timestamps, every stage outcome with from/to/action,
QC result and `secret_free: true`. Writes are atomic (tmp + rename).

## Verification evidence (observed 2026-11-28)

* `cargo test --test v140_asset_forge`: 12 passed, 0 failed.
* `cargo check`: finished successfully.
* `tsc --noEmit`: no errors.
* Headless Blender 5.2.2 LTS smoke test on the real TripoSR `mesh.obj`:
  `ASSET_FORGE_POLISH_OK`, `polished.glb`, 8 frames, audit with
  26076 -> 13036 triangles, ground Y=0, scale factor 1.92178.

Because `src/lib.rs` is owner-managed, the Rust commands were executed in a
scratch mirror at `/home/cayleb/Work/scratch/openro-v1.40.0-verify` with only
`pub mod asset_forge;` added there; no owned file in the real repo was changed.

## Known gaps

* Sheet raster creation still goes through the existing `/api/art/generate`
  route; the panel assembles the prompt and returns the exact request body
  instead of duplicating provider plumbing or inventing credentials.
* No HTTP-level e2e test was added by this agent (the lead owns `server.rs`).
* The full gate suite, `sloplint --scope app --render`, and browser probe were
  not run here.
