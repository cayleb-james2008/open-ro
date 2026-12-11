---
name: pixel-animate-local
description: Use when animating a pixel-art character, goon or boss for an Open-Ro game on the owner's own computer for free (no PixelLab, no paid API; NVIDIA or AMD ROCm, including Ryzen AI Max / Strix Halo), when PixelLab credits run out, when comparing a free route against PixelLab, or when setting up ComfyUI and open video models for sprite animation. Same input (the 128 px master) and the same checks as the PixelLab route in pixel-animate-from-chatgpt.
---

# Pixel animation, free and local: open video model draws, code snaps to the master

owner(2026-12-11): "try to reverse engineer the workflows so we can use them locally for free along the way"; "it should be part of open-ro's workflows for agents".

This is the free twin of the default route (PixelLab "Animate with text" from a 128 px master, see the top of `pixel-animate-from-chatgpt`). Nothing here copies, scrapes or calls PixelLab. It is built from open models and public docs, and it runs on the owner's GPU.

How it works, and why it gives real pixel art rather than smeared video:
1. The master sprite (128x128, drawn at full detail by the owner's image tools, the real character from the cast map and Pinterest image) is blown up by a whole number with no smoothing onto a flat key colour far from its palette (`pixel_from_video.py prep`).
2. An open image-to-video model draws the motion from that exact image. Default: Wan 2.2 14B first-last-frame (FLF2V) with the start AND end frame both set to the master, so idles loop and attacks return to the idle pose by construction. Every frame is drawn by the model; code never makes a pose.
3. `pixel_from_video.py convert` maps every clip frame back onto the master's own grid: each source pixel is snapped to the master's palette, each grid cell takes the majority colour, edge pixels nearer the key than the palette go clear (no green outlines), the background is flood-filled from the canvas edge, pose 1 is the master itself, one-frame colour flicker is removed, feet go back on the master's ground line. Then the usual `pixel_frames.py` checks, PNG sheet and grading GIF.
The video model gives motion and in-betweens; the master gives every colour and the pixel grid.

## One-time setup on the owner's computer (needs his yes once: it installs ComfyUI and 40 to 75 GB of models)

1. Find the GPU: `nvidia-smi`, or on AMD `rocm-smi` (or `lspci | grep -iE "vga|display"` if neither exists). Report it, then pick the tier:
   - AMD Ryzen AI Max / Max+ (Strix Halo, gfx1151) with 64 to 128 GB unified memory, e.g. the owner's Evo X2 (Max+ 395, 128 GB): memory is not the limit, so run Wan 2.2 14B FLF2V at fp8 or bf16 (no GGUF needed), with the 4-step Lightning LoRAs because the iGPU is slower than a big NVIDIA card. Use the ROCm path below, not the NVIDIA one.
   - Other AMD Radeon with ROCm support: same as the NVIDIA tiers by VRAM, through the ROCm path below.
   - NVIDIA 24 GB or more: Wan 2.2 14B FLF2V, fp8 or Q8 GGUF.
   - NVIDIA 12 to 16 GB: Wan 2.2 14B FLF2V as Q4_K_M or Q5_K_M GGUF (QuantStack `Wan2.2-I2V-A14B-GGUF`, HighNoise + LowNoise) through the `ComfyUI-GGUF` custom node.
   - NVIDIA 8 to 10 GB: Wan 2.2 5B TI2V (`wan2.2_ti2v_5B_fp16`), start frame only. It cannot pin the last frame, so use it for attacks; for idles set `--loop` off and pick the stretch that returns closest to pose 1.
   - No usable GPU: stop and report; this route does not run on CPU in useful time.

   ROCm path (AMD on Linux), pick one:
   - Container, least setup on Strix Halo: the community `kyuz0/amd-strix-halo-comfyui-toolboxes` image (ComfyUI, ROCm and a Wan 2.2 14B I2V + Lightning workflow inside). `toolbox create strix-halo-comfyui --image docker.io/kyuz0/amd-strix-halo-comfyui:latest -- --device /dev/dri --device /dev/kfd --group-add video --group-add render --security-opt seccomp=unconfined`, then `toolbox enter strix-halo-comfyui`, `/opt/set_extra_paths.sh` so models live in the home folder, and `model_manager` for the models. Needs podman + toolbox on the host; if they are not installed, that is a system package install, so say so in the report and ask Cayleb before adding them. Use the `latest` image, not `dev`.
   - Native: AMD's own "Install PyTorch and ComfyUI on ROCm" guide on rocm.docs.amd.com, using the ROCm PyTorch wheels it names for gfx1151, in ComfyUI's own venv.
   - Either way start ComfyUI with `--bf16-vae --disable-mmap --cache-none` on gfx1151 (VAE decode out-of-memory, slow mmap above 64 GB and unified-memory churn are known there). Host prep for unified memory (how much the iGPU may use) is in the toolbox guide; changing kernel or BIOS settings is a device setting, so ask Cayleb first.
   - Report seconds per clip from `comfy_run.py`'s run.json so later agents know the real speed.
2. Install ComfyUI (GPL-3.0) in its own folder with its own Python venv. Open the built-in template `video_wan2_2_14B_flf2v` (search "Wan2.2 14B FLF2V") and let it list the model files: `wan2.2_i2v_high_noise_14B_*`, `wan2.2_i2v_low_noise_14B_*`, `umt5_xxl_fp8_e4m3fn_scaled`, `wan_2.1_vae`. All Wan 2.2 weights are Apache-2.0.
3. Speed: the lightx2v Wan 2.2 Lightning 4-step LoRAs (Apache-2.0) on both the high- and low-noise model, 4 to 8 steps total. Make the 20-step run once on the goblin to see what quality the shortcut costs.
4. Optional pixel-art LoRA: `styly-agents/Wan2-2-pixel-animate` (Apache-2.0; ships its own `wan2-2-video.json` ComfyUI graph). Its card is thin, so A/B it on the goblin against no LoRA and keep it only if the compare report says it helps.
5. Make the graph reusable: size 640x640 (128 x 5) or 768x768 (x6), length 33 (4n+1), fps 16. Put placeholders in: start image `{{START_IMAGE}}`, end image `{{END_IMAGE}}`, positive text `{{PROMPT}}`, negative `{{NEGATIVE}}`, seed `{{SEED}}`, length `{{LENGTH}}`. Replace the video save node with `SaveImage` so frames come back as PNGs. Export with Workflow > Export (API) to `workflows/comfy/wan22_flf2v_pixel.api.json` in open-ro and push it, so every agent after uses the same graph. Same for the 5B graph if that tier is used (`wan22_5b_i2v_pixel.api.json`).
SpriteKiln (GPL-3.0, github.com/brunocpf/spritekiln) is a free ComfyUI node pack that wraps a similar Wan 2.2 route with a model downloader; it is fine to borrow its graphs, but `pixel_from_video.py` stays the cleanup and gate so both routes are judged the same way.

## Per action (agents run this unattended once setup exists)

```
python3 scripts/pixel_from_video.py prep art/master/<name>.png -o work/<name>/prep --size 640x640
python3 scripts/comfy_run.py workflows/comfy/wan22_flf2v_pixel.api.json \
  --set START_IMAGE=work/<name>/prep/start_frame.png --set END_IMAGE=work/<name>/prep/start_frame.png \
  --set PROMPT="<motion line>" --set NEGATIVE="blurry, smooth shading, camera move, zoom, extra limbs, text, background scenery" \
  --set SEED=<1,2,3> --set LENGTH=33 -o work/<name>/<action>_s<seed>
python3 scripts/pixel_from_video.py convert work/<name>/<action>_s<seed> --master art/master/<name>.png \
  --prep work/<name>/prep/prep.json -o work/<name>/<action>_s<seed>/pixel --name <name>_<action> \
  --poses 16 [--loop for idles] --min-height 112 [--airborne 7,8 for jumps]
```
- Motion line: what moves and how, in plain words, camera locked, side view, same size ("pixel art goblin idle, chest rises, ears twitch, dagger hand sways, locked camera, side view"). Never name an anime character in a prompt; the master carries who it is.
- Three seeds per action. Read each `*_sheet.png` and `*_check.json` (PNG and JSON only; never the clip or GIF). Keep the seed whose check passes with the most motion and least drift. If none passes, try three more seeds or a tighter motion line before anything else.
- Poses: 16 by default with holds of 2 ticks at 24 fps; idles 8 to 12 are fine (`--poses 12`).
- Bosses: 192 canvas, `--size 768x768` (x4) or `960x960` (x5).

## Comparing with PixelLab (the goblin first)

```
python3 scripts/pixel_from_video.py compare --master art/master/dungeon_goblin.png -o work/compare_goblin_attack \
  --route pixellab=<pixellab frames folder> --route local=<local frames folder> [--route local_lora=...] --min-height 112
```
`compare.json` per route: check pass and problem count, identity (how close each pose's colour use is to the master, 1.0 = same; the worst pose matters most), off-palette share, change per frame (high = flicker or boil), foot jitter, height spread. `compare_sheet.png` puts each route in a row next to the master. Report the numbers in one line per route and send the owner both GIFs; his eyes decide. The local route becomes the default only when he grades it level with PixelLab on the goblin; until then it is the free backup.

## Limits to know
- Video models drift on small details (eyes, belt buckles) across frames; the majority snap fixes colour, not shape. Pick seeds by the worst-pose identity, not the average.
- Fast attacks can smear into a blur the snap turns into a blob: use more poses for that action or a slower motion line, and let the effect layer carry the swoosh (`pixel_frames.py fxsplit`).
- Video models need room: the master must leave at least 8 px of canvas around the sprite for weapons and jumps.
- The same content check applies before any Roblox upload; this route changes how frames are drawn, not what gets uploaded.
