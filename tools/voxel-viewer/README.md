# voxel-viewer — three.js preview/grading for `model.vox.json`

Reads an open-ro voxel model (`size`, `palette`, `faces`, `voxels`
`[x,y,z,part, six face-colour indices, glow?]`) and renders it instantly in
the browser: one `BufferGeometry`, one draw call. A quad is emitted per
exposed voxel face (interior faces skipped); vertex colours are
`palette x FACE_TONE x AO`, where `FACE_TONE` is voxel_forge's per-direction
tone and AO is the classic per-vertex voxel ambient occlusion (same
`_corner_ao`/`AO_LEVELS` as the Blender atlas, diagonal flipped per quad).
Glow voxels (`voxel[10]`) render at raw palette brightness (no tone, no AO).
Colours are display-space (no gamma lift), so front faces show the sheet's
own palette values. three.js and puppeteer-core are installed locally in
`node_modules/` — the page works fully offline via the tiny local server
below (ES modules + fetch cannot load from `file://`, so use the server).

This is the forge's standard preview step (`voxel_forge.py run --preview threejs`,
the default); see "How the forge calls it" below. The game itself stays on Roblox --
this viewer is for assets/preview/grading only.

## Open it

    cd /home/cayleb/Work/projects/open-ro/tools/voxel-viewer
    npm run serve -- --model /home/cayleb/Work/projects/snipe-for-anime-pixel/art/3d/nami-voxel/model.vox.json
    # then open http://127.0.0.1:18791/?view=front

Without `--model`, pass any model under /home/cayleb/Work/projects as
`?model=<absolute-or-relative path>` (the server also defaults to the
`--model` file at `/model.json`). Drag to orbit, wheel to zoom, buttons
bottom-left switch views.

Views (`?view=`): `front` `side` `back` (orthographic, Blender framing:
yaw 0/90/180, ortho height = model height x 1.25), `turntable` (animated,
pitch 12 deg; `?angle=deg&still=1` freezes one frame), `game` (perspective,
6-stud character from 20 studs, FOV 70, yaw 25/pitch 10), `scope`
(60 studs, FOV 26.3 — same framing, compressed perspective), `phone`
(game view at window size; capture uses 844x390), `sheet` (front/side/back
side by side, 3 x `?size=` px, default 480). `?size=` sets the square
render size. Models are always shown in the rest pose (no rig).

## Capture the grading PNGs headlessly

    node capture.mjs <model.vox.json> <outDir> --views <cut-views-dir> --size 480

System Chromium (`/usr/bin/chromium`, puppeteer-core, no download) writes:
`front_ortho.png`, `side_ortho.png`, `back_ortho.png`, `turntable_00..07.png`,
`turntable_sheet.png`, `compare_front.png`, `compare_views.png` (via
`composite.py`, the same pair layout as voxel_forge's sheet command),
`game.png`, `scope.png`, `sheet.png`, `phone_game.png` (844x390), and
`timings.json`. `--views` is the model's `views/` dir (front/side/back.png)
for the compare images; omit it to skip compare_. `--size` is the square render
size (default 480; `phone_game.png` stays 844x390).

## How the forge calls it

`voxel_forge.py run` defaults to `--preview threejs`. After the build and the
exported-file check it runs, as its `preview` step:

    node tools/voxel-viewer/capture.mjs <out>/model.vox.json <out>/renders --views <out>/views-r6 --size <run --size>

(`<out>/views` instead of `views-r6` with `--no-look`.) The capture's own
composite makes `turntable_sheet.png`/`compare_front.png`/`compare_views.png`;
the forge `sheet` step then completes the same images (plus `turntable.gif`).
Alongside the Blender names (`front_ortho.png`, `side_ortho.png`,
`back_ortho.png`, `turntable_00..07.png`) each run also gets `game.png`,
`scope.png`, `phone_game.png`, `sheet.png` and capture `timings.json` in
`<out>/renders/`. To spin a model yourself in the browser, use "Open it" above
with the built `<out>/model.vox.json`.

- `--preview blender`: today's behaviour unchanged -- Cycles `render` + `sheet`
  (includes the idle frames). Use it when Cycles-identical grading is wanted.
- `--idle` (with `--preview threejs`): also runs the Blender render after the
  capture, for `idle_00..15.png`/`idle_sheet.png`/`idle.gif` when the animation
  needs grading. Shared static names are then Blender's; `game.png`/`scope.png`/
  `phone_game.png`/`sheet.png` remain the three.js ones. (There is no idle
  grading without Blender: the viewer renders the rest pose only.)
- Fallback: if the capture cannot run -- node or Chromium missing, capture
  script missing, or capture exits non-zero -- the forge runs the Blender
  render+sheet instead and records it in `<out>/run.json`
  (`settings.preview_effective: "blender"`, top-level `preview_fallback` with
  the reason, and a failed `preview` step). A build never ends without
  preview images unless `--no-render` was given.
- `--no-render`: no preview images at all; the run stops after the checks
  (`preview_effective: null`).
- `run.json` records `settings.preview`/`settings.idle`/
  `settings.preview_effective` and a top-level `preview` object
  (`requested`/`effective`/`fallback`/`reason`/`idle`) either way.
- Batch: `voxel_batch.py` job keys `preview` (default `threejs`) and `idle`
  mirror these flags (also `--preview`/`--idle` on its single-job shorthand).
  They ride in job `settings`, hence in the batch `inputs_sha256`, but are
  excluded from `_settings_match` (like `size`), so a preview-only change
  does not force a model rebuild.

Measured on forge runs of the new Nami sheet (`sheet-r6big.png`, 96 voxels,
same model fingerprint both ways): `preview` step 1.0 s (capture
`totalMs` 851) vs Blender `render` 20.6 s; every shared static PNG has
identical dimensions, ortho silhouette IoU front 0.991 / side 0.983 /
back 1.000 (turntable frames differ a little more: Blender shoots them in
the first idle pose, the viewer in rest pose).

## Measured (this machine, headless Chromium + SwiftShader)

| model | voxels | faces/tris, calls | page fetch+build | nav -> first PNG | nav -> full 3D set | total incl. browser launch + sheet composite | Blender Cycles `render` step (run.json) |
|---|---|---|---|---|---|---|---|
| nami-voxel | 53,804 | 16,536 / 33,072, 1 | 118 ms | 208 ms | 439 ms | 877 ms | 19.4 s |
| sung-jinwoo-voxel | 86,563 | 21,276 / 42,552, 1 | 132 ms | 222 ms | 462 ms | 976 ms | 21.1 s |

The 3D set is the ortho trio + 8 turntable frames + game/scope/sheet/phone
(15 PNGs). Against the 25.0 s Cycles figure quoted for the current path
that is ~55x to the full set, ~110x to first PNG; against these models'
actual run.json render steps (19.4 s / 21.1 s) ~44-46x to the full set.
The forge's Blender render also produces 16 idle-animation frames; the
viewer is static (rest pose from model.vox.json), so those are not replaced.

## How it compares to the Blender render

Same framing and silhouette in the ortho views (measured vs each model's
existing renders: front/side/back silhouette IoU 0.97-0.98 at zero offset,
mean abs. colour error over foreground pixels 19-32/255). Remaining
differences, all from Cycles' lighting, which the viewer does not simulate
(no lights, no shadows — the baked FACE_TONE x AO replaces flat faces):

- No sun/world light: Blender front faces are sun-lifted above palette
  (e.g. Nami skin palette [254,202,166] renders [255,236,197] in Blender,
  exactly [254,202,166] here; hair [250,122,48] vs Blender [255,150,76]).
  Near-black palettes stay near-black here (Sung Jinwoo front MAE 31.6,
  the worst case) whereas Blender lifts them. For grading against the
  reference sheet this is arguably truer, but it is not Cycles-identical.
- No soft self-shadowing beyond baked AO, and MSAA edges instead of the
  Cycles filter: foreground pixel count is ~2-3 % lower, mainly edge AA.
- Background is the Blender renders' flat (228,230,233) instead of the
  world gradient.

Captured evidence from the two runs above is in `out/nami-voxel/` and
`out/sung-jinwoo-voxel/`; `out/_glowtest/` is a synthetic 1-voxel glow
model proving glow faces skip tone/AO (raw (200,100,50) vs the non-glow
twin's top face (208,104,52) at tone 1.04).