---
name: pixel-animate-local
description: Use when animating a pixel-art character, goon or boss for an Open-Ro game on the owner's own computer for free (no PixelLab, no paid API; NVIDIA or AMD ROCm, including Ryzen AI Max / Strix Halo), when PixelLab credits run out, when comparing a free route against PixelLab, when setting up ComfyUI and open video models for sprite animation. Same input (the 128 px master) and the same checks as the PixelLab route in pixel-animate-from-chatgpt.
---

# Pixel animation, free and local: open video model draws, code snaps to the master

Cayleb's art decisions are in `decisions/` at the repo root (ART-001 to ART-007: no paid PixelLab, 128/192 px, drawn poses, no ChatGPT frames, real IP in show outfits, clean frames, no clipping). Read them before starting; they outrank anything below that disagrees.

owner(2026-12-11): "try to reverse engineer the workflows so we can use them locally for free along the way"; "it should be part of open-ro's workflows for agents".

This is the free twin of the default route (PixelLab "Animate with text" from a 128 px master, see the top of `pixel-animate-from-chatgpt`). Nothing here copies, scrapes or calls PixelLab. It is built from open models and public docs, and it runs on the owner's GPU.

How it works, and why it gives real pixel art rather than smeared video:
1. The master sprite (128x128, drawn at full detail by the owner's image tools, the real character from the cast map and Pinterest image) is blown up by a whole number with no smoothing onto a flat key colour far from its palette (`pixel_from_video.py prep`).
2. An open image-to-video model draws the motion from that exact image. Default: LTX-2.5 first-last-frame only, with the start and end frame both set to the master, so idles loop and attacks return to the idle pose by construction. Every frame is drawn by the model; code never makes a pose.
3. `pixel_from_video.py convert` maps every clip frame back onto the master's own grid: each source pixel is snapped to the master's palette, each grid cell takes the majority colour, edge pixels nearer the key than the palette go clear (no green outlines), the background is flood-filled from the canvas edge, pose 1 is the master itself, one-frame colour flicker is removed, feet go back on the master's ground line. Then the usual `pixel_frames.py` checks, PNG sheet and grading GIF.
The video model gives motion and in-betweens; the master gives every colour and the pixel grid.

## Model and hosting picks (checked Dec 11 2026; owner: "be sure your using the top available local models/methods of hosting for our workflows that are most efficient")

owner(2026-12-11): "yes use ltx 2.5 instead"; "Nah just scrap wan 2.2, ltx 2.5 will def outplay that model." LTX-2.5 is the only local video model; Wan 2.2 is scrapped.

- **Motion, default: LTX-2.5 22B distilled (int8 convrot), first-last-frame template.** Lightricks' newest open-weight model, a few times faster per clip than Wan, distilled for few steps, with a first-last-frame template (ComfyUI docs suggest the same image as first and last frame with the `LTXVAddGuide` strength around 0.3 for a held camera; try 0.3 and the template's 0.7). Files per the ComfyUI LTX-2.5 page: `ltx-2.5-22b-distilled-transformer-comfy-int8-convrot`, `gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot`, `ltx-2.5-video-vae-bf16` (the lighter conv VAE softens detail; skip it). Skip the prompt enhancer and the audio parts. Frame count 33 (8n+1) and sizes in multiples of 32 work for both models.
- **Gate check before any LTX download.** The weights are gated on Hugging Face: Cayleb accepts Lightricks' license there and signs in himself; never click accept, never type or ask for his Hugging Face token (he runs `hf auth login` himself if the tool needs it). Then check: `hf auth whoami` shows an account, and fetching the transformer file's headers (`hf download <repo> <file> --dry-run`, or a HEAD request with that login) is not refused. If either fails, say in the report "LTX-2.5 waits on Cayleb accepting its license on Hugging Face", stop the local route for this round, and check again next run.
- **Masters stay with the owner's image tools** (ChatGPT, PixelLab).
- **Clip size is the biggest speed lever.** A 128 px master needs only 512x512 (x4) and 33 frames: about a third of the tokens of the usual 832x480x81 video, so each clip runs several times faster than published video benchmarks. Try 512x512 first, 640x640 (x5) if the snap loses detail. Bosses: 768x768 (192 x4).
- **Hosting: ComfyUI as one long-running server**, driven by `comfy_run.py`, so the models load once and every seed and action after reuses them. No per-clip reloads, no separate Python per run.

## One-time setup on the owner's computer (Cayleb said yes on Dec 11 to ComfyUI and the free models)

1. Find the GPU: `nvidia-smi`, or on AMD `rocm-smi` (or `lspci | grep -iE "vga|display"` if neither exists). Report it, then pick the tier:
   - **AMD Ryzen AI Max / Max+ (Strix Halo, gfx1151), 64 to 128 GB unified memory, e.g. the Evo X2 (Max+ 395, 128 GB):** memory is not the limit, so LTX-2.5 22B fits as is (this iGPU has no fast fp8 or int4 math, so int8 saves memory but not time).
   - Other AMD Radeon with ROCm: as the NVIDIA tiers by VRAM, through the ROCm path.
   - NVIDIA 24 GB or more: LTX-2.5 int8.
   - NVIDIA 12 to 16 GB: LTX-2.5 int8 with ComfyUI offloading if it fits (time it).
   - NVIDIA 8 to 10 GB: LTX-2.5 int8 with offloading; report the limit if it cannot fit.
   - No usable GPU: stop and report; this does not run on CPU in useful time.
2. **ROCm path (AMD on Linux).** Kernel 6.18 or newer is needed for gfx1151; report the kernel (`uname -r`) and if it is older, stop and ask Cayleb, since a kernel change is a device setting.
   - Least setup: the community `kyuz0/amd-strix-halo-comfyui-toolboxes` container, `latest` image (ComfyUI and ROCm; use the LTX-2.5 template inside): `toolbox create strix-halo-comfyui --image docker.io/kyuz0/amd-strix-halo-comfyui:latest -- --device /dev/dri --device /dev/kfd --group-add video --group-add render --security-opt seccomp=unconfined`, `toolbox enter strix-halo-comfyui`, `/opt/set_extra_paths.sh` (models in the home folder), `model_manager`. Needs podman + toolbox on the host; if they are missing, that is a system package install, so ask Cayleb first.
   - Native alternative: AMD's "Install PyTorch and ComfyUI on ROCm" guide on rocm.docs.amd.com, with the ROCm PyTorch wheels it names for gfx1151, in ComfyUI's own venv.
   - Start ComfyUI with `--bf16-vae --disable-mmap` (VAE out-of-memory and slow mmap above 64 GB are known on gfx1151). Leave `--cache-none` off for batch runs so the models stay loaded; add it back only if memory runs out.
   - Attention speed on gfx1151: ComfyUI's PyTorch attention passes strided q/k/v views to SDPA, which hits a slow path there (kyuz0 toolboxes issue 30: about 3.7x faster with `.contiguous()` on q, k and v in `attention_pytorch`). Time one 4-step clip, apply that one-line change in the container's ComfyUI copy, time again, keep the faster, and note both times. If a Triton FlashAttention backend works on the box, time it too and keep the fastest stable one.
3. **NVIDIA path:** ComfyUI portable or git install in its own venv with the CUDA PyTorch it names; `ComfyUI-GGUF` only for the GGUF tiers.
4. LTX-2.5 (after the gate check passes): open ComfyUI's LTX-2.5 first-last-frame template and let it list the model files above. On Strix Halo int8 weights save memory but not time, so if a bf16 LTX transformer is offered, time both.
5. Make the graph reusable: size `{{WIDTH}}`x`{{HEIGHT}}` (512x512 first), length 33, frame rate as the template sets it. Placeholders: start image `{{START_IMAGE}}`, end image `{{END_IMAGE}}`, positive `{{PROMPT}}`, negative `{{NEGATIVE}}`, seed `{{SEED}}`, length `{{LENGTH}}`. Replace the video save node with `SaveImage` so frames come back as PNGs. Workflow > Export (API) to `workflows/comfy/ltx25_flf2v_pixel.api.json` in open-ro, and push it.
6. Write the measured seconds per clip, GPU, kernel, image tag and attention choice into `workflows/comfy/README.md` so later agents start from the fastest known setup.
The cleanup and gate stay in `pixel_from_video.py`, so every local route is judged the same way.

## Per action (agents run this unattended once setup exists)

```
python3 scripts/pixel_from_video.py prep art/master/<name>.png -o work/<name>/prep --size 512x512
# LTX-2.5 graph
python3 scripts/comfy_run.py workflows/comfy/ltx25_flf2v_pixel.api.json \
  --set START_IMAGE=work/<name>/prep/start_frame.png --set END_IMAGE=work/<name>/prep/start_frame.png \
  --set PROMPT="<motion line>" --set NEGATIVE="blurry, smooth shading, camera move, zoom, extra limbs, text, background scenery" \
  --set SEED=<1,2,3> --set LENGTH=33 --set WIDTH=512 --set HEIGHT=512 -o work/<name>/<action>_s<seed>
python3 scripts/pixel_from_video.py convert work/<name>/<action>_s<seed> --master art/master/<name>.png \
  --prep work/<name>/prep/prep.json -o work/<name>/<action>_s<seed>/pixel --name <name>_<action> \
  --poses 16 [--loop for idles] --min-height 112 [--airborne 7,8 for jumps] [--planted for idles and attacks that don't step]
```
- Motion line: what moves and how, in plain words, camera locked, side view, same size ("pixel art goblin idle, chest rises, ears twitch, dagger hand sways, locked camera, side view"). Never name an anime character in a prompt; the master carries who it is.
- Three seeds per action. Read each `*_sheet.png` and `*_check.json` (PNG and JSON only; never the clip or GIF). Keep the seed whose check passes with the most motion and least drift. If none passes, try three more seeds or a tighter motion line before anything else.
- Poses: 16 by default with holds of 2 ticks at 24 fps; idles 8 to 12 are fine (`--poses 12`).
- Bosses: 192 canvas, `--size 768x768` (x4).
- Run every seed and action for one character in one sitting against the same ComfyUI server, so the models load once.

## Puppet-guided route (LTX-2.5 Union Control): the free match for PixelLab

owner(2026-12-11): "im not gonna be buying a plan so wee need a free, unlimited generation, pixellab equivalent ... fills the frames in between redrawwing the character ... so we have full control over the process e2e ... it has to stay a consistent quality."

First-last-frame alone lets the model invent the motion, which is where incoherent attacks come from. This route designs the motion first and has the model only redraw it:
1. **Rig (once per character).** `pixel_puppet.py grid <master> -o grid.png` draws the master with a coordinate grid. An agent reads it and writes `rig.json`: joints in master pixels (`pelvis chest neck head_top f_shoulder f_elbow f_hand b_shoulder b_elbow b_hand f_hip f_knee f_foot b_hip b_knee b_foot`, optional `weapon_tip`), `facing` (`left` or `right`), and `regions` (`{"bone": "head", "box": [x0, y0, x1, y1]}`, inclusive, later wins) for pixels the nearest-bone rule gets wrong (big heads, capes, held weapons). `pixel_puppet.py check <master> --rig rig.json -o check/` writes `rig_sheet.png` (each bone's pixels in one colour, joints marked) and `rig_check.json`; read the sheet and fix regions until every part moves with the right bone. Keep the rig next to the master in the game repo.
2. **Action (shared by every character).** `actions/*.json` in this skill: keys at `t` 0 to 1 with bone angles in degrees relative to rest (clockwise on screen positive, authored facing left; each bone adds to its parent), `root` `[dx, dy]` in art pixels, optional `f_foot`/`b_foot` offsets, `ease` (`linear`, `in`, `out`, `inout`) for the move into that key, and `back` (bones drawn behind the body for that key). Legs use IK, so feet stay planted while the body bobs or lunges. Frames: 33 (or 32 with `loop`, which adds the closing frame). Shipped: `idle_breathe`, `attack_smash`. New actions copy one of these; keep big-headed chibis' weapons in front of the face, since anything behind the head disappears.
3. **Canvas (once per character, after its actions are chosen).** `pixel_puppet.py canvas <master> --rig rig.json --action actions/idle_breathe.json --action actions/attack_smash.json [...every action] -o art/<name>_canvas` poses every frame of every action, finds how close the art comes to the canvas edge, and writes a padded `master.png` (same art, transparent border copied in, never resampled, in steps of 8 px) with the matching shifted `rig.json` and `canvas.json`. Use that master and rig for every later step of every action, so swings and effects keep 2 px clear of the edge and all actions share one canvas in game. The goblin needs 8 px (144x144): its club already reaches 1 px from the 128 px edge at rest.
4. **Control clip.** `pixel_puppet.py render <master> --rig rig.json --action actions/<a>.json --prep work/<name>/prep/prep.json -o work/<name>/<a>_ctl` (prep the padded master with `--size 640x640 --scale 4`). Writes `control_{rgb,depth,edges}.mp4`, `puppet_sheet.png` (the puppet's own poses at 128 px) and `control.json`. Read `puppet_sheet.png`: the poses must read as the action before any model time is spent. It exits 1 when any frame comes within 2 px of the canvas edge, with the fix in `control.json`: rerun step 3 with every action. These frames are guides only; they are never shipped.
5. **Redraw.** `comfy_run.py workflows/comfy/ltx25_union_control_pixel.api.json --set START_IMAGE=<prep start_frame.png> --set CONTROL_VIDEO=<ctl>/control_depth.mp4 --set PROMPT="<motion line>" --set SEED=<1,2,3> --set LENGTH=33 --set WIDTH=640 --set HEIGHT=640 --set LORA_STRENGTH=1.0 --set CONTROL_STRENGTH=<0.6 to 1.0> -o work/<name>/<a>_u_s<seed>`. The master is the first frame (identity); the control clip sets where every limb is on every frame (motion); the model draws the in-betweens with shading and squash that a puppet can't. Try depth first, then edges; keep what the checks and the owner prefer.
6. **Snap and judge** exactly as above, with the padded master: `pixel_from_video.py convert` (also fails a frame where the model drew more than 4 art px outside the canvas), then `compare` against PixelLab's frames for the same action.

Needs on the desktop: Lightricks' ComfyUI-LTXVideo custom nodes (`LTXICLoRALoaderModelOnly`, `LTXAddVideoICLoRAGuide`) and `ltx-2.3-22b-ic-lora-union-control-ref0.5.safetensors` in `models/loras` (gated on Hugging Face like the base model: Cayleb accepts it himself). The 2.3 LoRA is the right one for 2.5: Lightricks' own 2.5 Union Control graph loads it on `ltx-2.5-22b-distilled-transformer-bf16`, and there is no 2.5 Union LoRA. That graph uses bf16, so try the installed int8 convrot first and, if the LoRA fails to load or its keys don't match, switch to the bf16 transformer from `Lightricks/LTX-2.5`. The official reference graph is `example_workflows/2.5/LTX-2.5_ICLoRA_Union_Control_Distilled.json` in that node pack.

## Omni route (Google Flow, Gemini Omni 1.2 Flash)

owner(2026-12-11): "I'm 100% fine with us using Omni 1.2 from Google for video models"; "You can use it through Google Flow. We were already using it earlier through the browser."

Same padded master, convert and checks as the puppet route, with no puppet clip; the drawing moves from local LTX-2.5 to Omni 1.2 Flash in Flow, run in Cayleb's own browser on his plan (no API, no new spending). As of Dec 11 Flow offers Omni 1.2 Flash only; no non-Flash Omni 1.2 was found.
- **Size.** Flow draws 16:9 or 9:16, at 360p or 720p only. Default to 360p: prep the padded master at `--size 640x360 --scale 2` (the 144 px canvas sits 288 px tall with room), which also writes `start_frame.png`, the master on flat magenta at Flow's size. owner(2026-12-11): "Why don't we go with lower quality than 720p ... it's a pixel art game, and also that's a lot of it'll save on credits". 2 video pixels per art pixel is the least that works: a clean round trip of the goblin puppet clip through `convert` came back the same at 360p as at 720p (speckle 0.15 vs 0.14, palette kept), but model blur hits harder at 360p. Redo a clip at 720p (`--size 1280x720 --scale 4`) only when its 360p result fails the speckle or palette-loss check, or the reviewer finds 1 px lines (outline, teeth, eye) smeared.
- **Image to video is the default.** owner(2026-12-11): "Why is it not doing a image to video?"; the puppet clip "was definitely not good enough to be a reference ... like no motion." Use Flow's Frames mode with `start_frame.png` as the start frame and a motion prompt; for a looping idle also set it as the end frame. The driver does this: `python3 scripts/flow_omni_video.py "<prompt>" -o <char>_<action>_omni_s1.mp4 --mode frames --start-image <prep>/start_frame.png [--end-image <prep>/start_frame.png] --model omni --aspect 16:9 --resolution 360p --max-clip-credits 8` (`--dry-run` first shows the credit cost). Prompt in one line: the action with its beats (wind-up, hold, strike, impact, recover), side view facing the way the master faces, locked camera, no zoom or pan, same character and size, flat magenta background, crisp pixel art with no blur, no new objects, effects or text, feet planted except where the action steps. The model invents the motion, so the convert checks (foot slide, scale drift, palette loss, clipping) carry the judging; run three seeds and keep the best that passes.
- **Video to video, kept only as a note.** Uploading the puppet `control_rgb.mp4` as a v2v edit was the first plan. Dropped as the default on his word above: the goblin attack moves only the arm and club (body shift 2 px or less) and ends back on the rest pose, so slowed to 4 s it reads as standing still. Revisit only with a bigger puppet action.
- **Cost.** Flow credits per second for the first 10 s: 1 at 360p, 3 at 720p. A 4 s clip is about 4 credits at 360p and 12 at 720p, an 8 s clip 8 and 24; two actions with three seeds each is 24 to 48 at 360p.
- **After Flow.** `pixel_from_video.py convert <clip.mp4> --prep <the 360p prep.json> --master <padded master.png> --name <char>_<action>_omni --poses 16 --min-height 112 --planted` (idle also `--loop`), then `compare` against PixelLab and the LTX results, and log each clip with `art_runlog.py add --route omni-i2v --seconds <wall time from Generate to download> --generations 1`. Report seconds per clip next to the check results and the reviewer's verdict.

## How a run is set up, judged and logged

The coordinator (Dec 11), from practices Cayleb had it adopt from talks he sent.

**The goal a worker gets.** One character's actions as clean pixel animation at the master's quality, because these frames go into a live game in front of players and he grades them by eye. It is done when every automatic check below passes on the final frames and the fresh review at the end passes them. How the worker gets there (seeds, strengths, depth or edges, more poses) is its call. The deterministic parts are plain scripts: `pixel_puppet.py` (rig, canvas, render), `pixel_from_video.py` (prep, convert, compare), `pixel_frames.py` (check, pad, sheet). One worker can run the whole chain; there is no separate agent per step and no extra double-check step between them.

**Checks are fixed before the run.** The worker that makes the art doesn't edit the checks, their thresholds or the reviewer's criteria. If a check looks wrong, it says so in its report and leaves it as it is. Changes to checks come from Cayleb's corrections, made outside a run.

**Every correction Cayleb has made is a pass/fail check** where code can test it:
- In `pixel_frames.py check` (so also in `convert` and `compare`): green or key fringe (`keyResidue`), soft alpha, off-palette pixels, ghosting (two poses overlaid), repeated drawn frames, feet off the ground line, scale drift, 2x-grid "half detail", height below the rules, see-through holes.
- With `--master`: palette loss (a frame keeps under 70% of the master's main colours), soft or blurry pixels boiled into speckle (lone pixels more than twice the master's rate), and with `--planted` feet sliding more than 4 px from the master's stance (a weapon striking the ground beside the feet doesn't count).
- Nothing clips out of frame (owner, Dec 11: "I wanna ensure no clipping of any effects outta frame/characters"): every frame keeps 2 px clear of the canvas edge (`edgeGap`), the model may not draw more than 4 art px past the canvas (`convert`), the puppet refuses an action that comes too close (`render`), animated UI fails when a glow or spark reaches an edge the master leaves clear (`ui_motion_forge.py build`, `edgeClip`), and `pixel_loop_forge.py pixelfx render` refuses an effect that touches its canvas edge. The PixelLab goblin fails this one: its attack touches the left edge in frames 10 to 13 (the club is cut off) and the 128 px master leaves only 1 px. PixelLab frames need a canvas with room as well (the padded master from step 3 as its input).
- Invented outfits and wrong characters can't be tested by code past palette loss and off-palette colours: that is the reviewer's job.

**When a new correction comes in, remove what allowed it first, then add the check.** Clipping is the example: `pixel_puppet.py canvas` gives each character enough canvas for its widest action, so the swing can't leave the frame, and the check catches anything left.

**The fresh review at the end.** Before anything reaches Cayleb, a reviewer that never saw the build grades the final frames. Where a different frontier model is available (Cayleb's desktop has Antigravity with Gemini), the reviewer runs on that model rather than the one that built the work, so it doesn't share the builder's blind spots; otherwise a fresh subagent of the same model. It reads the raw frame PNGs, the contact sheets and the check JSON the scripts wrote, not the worker's summary, against the master and PixelLab's frames for the same action, and lists what fails (identity, outfit, motion read, flicker, drift, clipping), judged against the rulings in `decisions/`. Any problem it or the worker diagnoses is reported with its root cause and a confidence percentage. Only results it passes go to him, as side-by-side GIFs with one plain line each.

**Run log.** After each run: `python3 scripts/art_runlog.py --log art/runs.jsonl add --character <name> --action <a> --route <e.g. puppet-depth-0.6> --seconds <wall time> --generations <model clips made> --check <the run's check JSON>` (records which checks failed). After Cayleb grades it: `art_runlog.py kept --id <run id> --verdict kept|redo --words "<his words>"`. `art_runlog.py show` gives each route's pass and kept rate, which is how routes and settings earn the default.

## Comparing with PixelLab (the goblin first)

```
python3 scripts/pixel_from_video.py compare --master art/master/dungeon_goblin.png -o work/compare_goblin_attack \
  --route pixellab=<pixellab frames folder> --route local=<local frames folder> [--route local_lora=...] --min-height 112
```
`compare.json` per route: check pass and problem count, identity (how close each pose's colour use is to the master, 1.0 = same; the worst pose matters most), off-palette share, change per frame (high = flicker or boil), foot jitter, height spread. `compare_sheet.png` puts each route in a row next to the master. Report the numbers in one line per route and send the owner both GIFs; his eyes decide. The local route becomes the default only when he grades it level with PixelLab on the goblin; until then it is the free backup.

## Limits to know
- Video models drift on small details (eyes, belt buckles) across frames; the majority snap fixes colour, not shape. Pick seeds by the worst-pose identity, not the average.
- Fast attacks can smear into a blur the snap turns into a blob: use more poses for that action or a slower motion line, and let the effect layer carry the swoosh (`pixel_frames.py fxsplit`).
- Video models need room: use the padded master from `pixel_puppet.py canvas` (or `pixel_frames.py pad --fit <frames>` for other routes), never a master whose art touches its edge.
- The same content check applies before any Roblox upload; this route changes how frames are drawn, not what gets uploaded.
