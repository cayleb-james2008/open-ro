---
type: workflow
status: active
updated: 2026-12-18
---

# 52 — Mock-up-first UI rebuild

owner(2026-12-18): "Add a playbook workflow "mock-up-first UI rebuild" and use it for every UI rebuild or polish pass from now on. Goal: Antigravity-v10 quality by default. Method: (1) render desktop 1920x1080 and phone 844x390 mock-ups from the game's real assets and the owner's reference screenshots; for a new direction show 3 real options and wait for the owner's pick. (2) Image-generate hero art (plaques with baked text, gems, buttons, packs) on flat magenta, chroma-key, wire it in; no code-drawn stand-ins. (3) Build to the mock-up's geometry; a recolor of the old layout fails. (4) Capture every screen at both sizes, open each image, list clipping, overlap, off-screen buttons, empty bands and text walls, fix and re-capture until the list is empty. (5) A fresh image-capable reviewer judges the captures. (6) A builder that can't read images must hand visual review to one that can; passing specs is never a visual pass. Done: the workflow is in the playbook and the next UI fix shows mock-up, captures and reviewer verdict."

Applies to **every UI rebuild or polish pass** on an Open-Ro game: new screens, restyles, layout repairs, HUD/modal polish, headers/plaques/buttons/icons/pack art, and any change a player sees. Run it **before** editing `src/**` or wiring UI art; no UI change ships without steps 1–6 below.
Related: [13 UI taste and presets](13-ui-taste-and-presets.md), [44 taste gate](44-taste-gate.md), [40 mobile UI and performance](40-mobile-ui-and-performance.md), [02 art pipeline](02-art-pipeline.md), [47 art testing](47-art-testing.md), [23 update run](23-update-run.md), skill `gemini-image-gen`.

## The method (in order — do not skip or reorder)

### 1. Mock-ups first — desktop 1920x1080 and phone 844x390, from real assets
- Render the target screens as flat images at both sizes: **1920x1080 desktop** and **844x390 phone**, built from the game's **real assets** (the current `art/**` files, real copy, real prices/odds/codes from the config) and the **owner's reference screenshots** (vault `references/`).
- Base each mock-up on a real capture where possible and draw the new layout over it with the real pictures; placeholder rectangles, generic gradient boxes, wrong-game art and unlabeled "slide" mock-ups do not count as mock-ups.
- **New direction** (a skin not yet approved): show **3 real options** — each desktop + phone with real assets and real copy — and **wait for the owner's pick** before building anything.
- **Polish pass** on an approved direction: one mock-up set (desktop + phone) in the approved skin; show it with the build plan.
- Save the mock-up files under `verify/mockups/<pass>/` and link them in the state note and the hand-off. The build is judged against these exact images.

### 2. Hero art: image-generated whole on flat magenta, chroma-keyed, wired
- Every new hero asset — header plaques with **baked text + icon**, gems, buttons, booster packs, emblems — is one **image-generated picture**, using the owner's go-to method: the Gemini browser agent via the `gemini-image-gen` skill (`bash ~/.agents/skills/gemini-image-gen/nb_batch.sh --jobs <jobs.json>`, references = existing approved art of the same game, one job per asset).
- Prompt asks for a flat pure **#FF00FF magenta** background, no glow, no outer drop shadow, nothing else in frame; the exact words spelled out in quotes; emblem included; one cohesive generated image (never text and button as separate layers).
- Chroma-key the magenta out (dominance matte + despill + premultiplied resize, trim to content, fixed width/pad matching sibling art — see `key_headers.py`), then upload and wire it through the repo's Roblox asset pipeline (`roblox_asset_upload.py`, `art/asset-map.json`, `art/write_art_ids.py`, `src/shared/ArtIds.luau`, the game's asset map).
- **No code-drawn stand-ins** for art that should be generated, and never split a baked plaque into a code pill plus separate `TextLabel`/icon layers (owner, 2026-12-18: *"Are you separating the text? ... You're not just generating it all together like you should be. Don't do that shit."*).

### 3. Build to the mock-up's geometry — a recolor of the old layout fails
- The built screen must match the mock-up's **geometry**: the same hierarchy, element placement, sizes, images and copy. Recoloring or nudging the old layout, or settling for "the closest layout we already have", fails.
- Every element and word in the mock-up exists in the build; if something cannot be built as drawn, produce a new mock-up instead of shipping a mismatch.

### 4. Capture every screen at both sizes, open each image, clear the defect list
- Capture **every changed screen** (plus any screen sharing the changed component) at **1920x1080** and **844x390** from the real built game (Studio Seat 2 through `studio_seat.py`; the repo's capture / proof script), saved under `verify/...`.
- **Open every image** and write the defect list per capture: clipping, overlap, off-screen buttons, empty bands, text walls, truncated or misplaced text, doubled labels, wrong art. Each item names its capture path.
- Fix and re-capture until the list is **empty**. Unit tests or gate output passing is not this step.

### 5. A fresh image-capable reviewer judges the captures
- After the final re-capture, a **fresh reviewer** (new context, image-capable model — never the builder) receives only: the owner ask, the mock-up images, the final captures. It opens each capture and judges: does the build match the mock-up; any clipping, overlap, off-screen button, empty band or text wall; typography, alignment, polish. It returns **PASS** or a numbered defect list with capture paths.
- A builder that cannot read images must hand visual review to one that can (an image-capable reviewer subagent); the builder's own reading of logs, specs or JSON is never a visual pass.

### 6. Report
- Hand back: mock-up links, final captures at both sizes, the reviewer's verdict (model + its notes), the defect list and how each item was closed, and the test/publish evidence.

## Done bar

A UI rebuild or polish pass is done only when all exist:
1. mock-ups at 1920x1080 and 844x390 rendered from real assets and owner references (3 real options + owner's pick for a new direction);
2. hero art image-generated whole on flat magenta (baked text/icon), chroma-keyed and wired — or an explicit note that no generated hero art was needed;
3. the build matches the mock-up geometry (screenshots or diff showing it);
4. fresh captures of every changed screen at both sizes, each opened, defect list empty;
5. a fresh image-capable reviewer's verdict on those captures;
6. state note updated with links to mock-up, captures and verdict.

**Passing specs is never a visual pass.**

## Checklist
- [ ] mock-ups rendered from the game's real assets at 1920x1080 and 844x390
- [ ] new direction: 3 real options shown, owner picked, before any build work
- [ ] hero art: one generated image each on flat #FF00FF magenta, chroma-keyed, wired; no code-drawn stand-in; no split text/button
- [ ] build matches the mock-up geometry (not a recolor of the old layout)
- [ ] every changed screen captured at both sizes; every image opened; defect list (clipping, overlap, off-screen buttons, empty bands, text walls) written and cleared
- [ ] fresh image-capable reviewer verdict attached
- [ ] builder that can't read images handed visual review to one that can
- [ ] mock-up + captures + verdict linked in the state note and the hand-off
