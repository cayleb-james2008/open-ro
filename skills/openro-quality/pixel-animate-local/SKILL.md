---
name: pixel-animate-local
description: Use when animating a pixel-art character, goon or boss for an Open-Ro game on the owner's own computer for free (no PixelLab, no paid API; NVIDIA or AMD ROCm, including Ryzen AI Max / Strix Halo), when PixelLab credits run out, when comparing a free route against PixelLab, or when setting up ComfyUI and open video models for sprite animation. Same input (the 128 px master) and the same checks as the PixelLab route in pixel-animate-from-chatgpt.
---

# Pixel animation, free and local: open video model draws, code snaps to the master

owner(2026-12-11): "try to reverse engineer the workflows so we can use them locally for free along the way"; "it should be part of open-ro's workflows for agents".

This is the free twin of the default route (PixelLab "Animate with text" from a 128 px master, see the top of `pixel-animate-from-chatgpt`). Nothing here copies, scrapes or calls PixelLab. It is built from open models and public docs, and it runs on the owner's GPU.

How it works, and why it gives real pixel art rather than smeared video:
1. The master sprite (128x128, drawn at full detail by the owner's image tools, the real character from the cast map and Pinterest image) is blown up by a whole number with no smoothing onto a flat key colour far from its palette (`pixel_from_video.py prep`).
2. An open image-to-video model draws the motion from that exact image. Default: LTX-2.5 first-last-frame, fallback Wan 2.2 14B first-last-frame (FLF2V), both with the start AND end frame both set to the master, so idles loop and attacks return to the idle pose by construction. Every frame is drawn by the model; code never makes a pose.
3. `pixel_from_video.py convert` maps every clip frame back onto the master's own grid: each source pixel is snapped to the master's palette, each grid cell takes the majority colour, edge pixels nearer the key than the palette go clear (no green outlines), the background is flood-filled from the canvas edge, pose 1 is the master itself, one-frame colour flicker is removed, feet go back on the master's ground line. Then the usual `pixel_frames.py` checks, PNG sheet and grading GIF.
The video model gives motion and in-betweens; the master gives every colour and the pixel grid.

## Model and hosting picks (checked Dec 11 2026; owner: "be sure your using the top available local models/methods of hosting for our workflows that are most efficient")

owner(2026-12-11): "yes use ltx 2.5 instead". Default is LTX-2.5; Wan 2.2 is the fallback.

- **Motion, default: LTX-2.5 22B distilled (int8 convrot), first-last-frame template.** Lightricks' newest open-weight model, a few times faster per clip than Wan, distilled for few steps, with a first-last-frame template (ComfyUI docs suggest the same image as first and last frame with the `LTXVAddGuide` strength around 0.3 for a held camera; try 0.3 and the template's 0.7). Files per the ComfyUI LTX-2.5 page: `ltx-2.5-22b-distilled-transformer-comfy-int8-convrot`, `gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot`, `ltx-2.5-video-vae-bf16` (the lighter conv VAE softens detail; skip it). Skip the prompt enhancer and the audio parts. Frame count 33 (8n+1) and sizes in multiples of 32 work for both models.
- **Gate check before any LTX download.** The weights are gated on Hugging Face: Cayleb accepts Lightricks' license there and signs in himself; never click accept, never type or ask for his Hugging Face token (he runs `hf auth login` himself if the tool needs it). Then check: `hf auth whoami` shows an account, and fetching the transformer file's headers (`hf download <repo> <file> --dry-run`, or a HEAD request with that login) is not refused. If either fails, say in the report "LTX-2.5 waits on Cayleb accepting its license on Hugging Face", run the Wan 2.2 fallback for this round, and check again next run.
- **Motion, fallback: Wan 2.2 I2V-A14B, first-last-frame graph.** Newest open-weight Wan image-to-video (Wan 2.5 to 3.0 are hosted-only; Wan2.2-Animate-2 needs a driving video, so it does not fit a still master). Apache-2.0, no gate, strong character consistency, both ends pinned to the master. With the lightx2v Lightning 4-step LoRAs on the high- and low-noise models. Keep it installed: it is also the cross-check when LTX drifts on a character.
- **Optional pixel-art LoRA for Wan:** `styly-agents/Wan2-2-pixel-animate` (Apache-2.0). Its files are named animate_adapter and the card is thin, so A/B it once on the goblin and drop it unless `compare` says it helps.
- **Masters stay with the owner's image tools** (ChatGPT, PixelLab). If a local master route is ever wanted, the open pick is Qwen-Image-Edit-2511 (Apache-2.0) editing the Pinterest image into a 128 px master, then `pixel_frames.py native` and `palette`; prove it on the goblin before any use.
- **Clip size is the biggest speed lever.** A 128 px master needs only 512x512 (x4) and 33 frames: about a third of the tokens of the usual 832x480x81 video, so each clip runs several times faster than published video benchmarks. Try 512x512 first, 640x640 (x5) if the snap loses detail. Bosses: 768x768 (192 x4).
- **Hosting: ComfyUI as one long-running server**, driven by `comfy_run.py`, so the models load once and every seed and action after reuses them. No per-clip reloads, no separate Python per run.

## One-time setup on the owner's computer (Cayleb said yes on Dec 11 to ComfyUI and the free models)

1. Find the GPU: `nvidia-smi`, or on AMD `rocm-smi` (or `lspci | grep -iE "vga|display"` if neither exists). Report it, then pick the tier:
   - **AMD Ryzen AI Max / Max+ (Strix Halo, gfx1151), 64 to 128 GB unified memory, e.g. the Evo X2 (Max+ 395, 128 GB):** memory is not the limit, so LTX-2.5 22B fits as is, and Wan 2.2 14B runs at bf16/fp16 or fp8-scaled weights (this iGPU has no fast fp8 or int4 math, so GGUF and int8 save memory but not time). Lightning 4-step always.
   - Other AMD Radeon with ROCm: as the NVIDIA tiers by VRAM, through the ROCm path.
   - NVIDIA 24 GB or more: LTX-2.5 int8; Wan 2.2 14B fp8-scaled as fallback.
   - NVIDIA 12 to 16 GB: LTX-2.5 int8 with ComfyUI offloading if it fits (time it); otherwise Wan 2.2 14B as Q5_K_M or Q4_K_M GGUF (QuantStack `Wan2.2-I2V-A14B-GGUF`, HighNoise + LowNoise) through the `ComfyUI-GGUF` custom node.
   - NVIDIA 8 to 10 GB: Wan 2.2 5B TI2V (`wan2.2_ti2v_5B_fp16`), start frame only: attacks only; for idles turn `--loop` off.
   - No usable GPU: stop and report; this does not run on CPU in useful time.
2. **ROCm path (AMD on Linux).** Kernel 6.18 or newer is needed for gfx1151; report the kernel (`uname -r`) and if it is older, stop and ask Cayleb, since a kernel change is a device setting.
   - Least setup: the community `kyuz0/amd-strix-halo-comfyui-toolboxes` container, `latest` image (ComfyUI, ROCm and a Wan 2.2 I2V + Lightning workflow inside): `toolbox create strix-halo-comfyui --image docker.io/kyuz0/amd-strix-halo-comfyui:latest -- --device /dev/dri --device /dev/kfd --group-add video --group-add render --security-opt seccomp=unconfined`, `toolbox enter strix-halo-comfyui`, `/opt/set_extra_paths.sh` (models in the home folder), `model_manager`. Needs podman + toolbox on the host; if they are missing, that is a system package install, so ask Cayleb first.
   - Native alternative: AMD's "Install PyTorch and ComfyUI on ROCm" guide on rocm.docs.amd.com, with the ROCm PyTorch wheels it names for gfx1151, in ComfyUI's own venv.
   - Start ComfyUI with `--bf16-vae --disable-mmap` (VAE out-of-memory and slow mmap above 64 GB are known on gfx1151). Leave `--cache-none` off for batch runs so the models stay loaded; add it back only if memory runs out.
   - Attention speed on gfx1151: ComfyUI's PyTorch attention passes strided q/k/v views to SDPA, which hits a slow path there (kyuz0 toolboxes issue 30: about 3.7x faster Wan 2.2 with `.contiguous()` on q, k and v in `attention_pytorch`). Time one 4-step clip, apply that one-line change in the container's ComfyUI copy, time again, keep the faster, and note both times. If a Triton FlashAttention backend works on the box, time it too and keep the fastest stable one.
3. **NVIDIA path:** ComfyUI portable or git install in its own venv with the CUDA PyTorch it names; `ComfyUI-GGUF` only for the GGUF tiers.
4. LTX-2.5 (after the gate check passes): open ComfyUI's LTX-2.5 first-last-frame template and let it list the model files above. Wan 2.2 (always, as fallback): open the built-in template `video_wan2_2_14B_flf2v` (search "Wan2.2 14B FLF2V") and let it list `wan2.2_i2v_high_noise_14B_*`, `wan2.2_i2v_low_noise_14B_*`, `umt5_xxl_fp8_e4m3fn_scaled`, `wan_2.1_vae`; add the Lightning 4-step LoRA on both models. On Strix Halo int8 weights save memory but not time, so if a bf16 LTX transformer is offered, time both.
5. Make the graph reusable: size `{{WIDTH}}`x`{{HEIGHT}}` (512x512 first), length 33, frame rate as the template sets it. Placeholders: start image `{{START_IMAGE}}`, end image `{{END_IMAGE}}`, positive `{{PROMPT}}`, negative `{{NEGATIVE}}`, seed `{{SEED}}`, length `{{LENGTH}}`. Replace the video save node with `SaveImage` so frames come back as PNGs. Workflow > Export (API) to `workflows/comfy/ltx25_flf2v_pixel.api.json` (default) and `workflows/comfy/wan22_flf2v_pixel.api.json` (fallback) in open-ro, and push them. Same for `wan22_5b_i2v_pixel.api.json` if that tier is used.
6. Write the measured seconds per clip, GPU, kernel, image tag and attention choice into `workflows/comfy/README.md` so later agents start from the fastest known setup.
SpriteKiln (GPL-3.0, github.com/brunocpf/spritekiln) wraps a similar Wan 2.2 route for ComfyUI; borrowing its graphs is fine, but `pixel_from_video.py` stays the cleanup and gate so every route is judged the same way.

## Per action (agents run this unattended once setup exists)

```
python3 scripts/pixel_from_video.py prep art/master/<name>.png -o work/<name>/prep --size 512x512
# LTX-2.5 graph by default; wan22_flf2v_pixel.api.json while LTX is not cleared
python3 scripts/comfy_run.py workflows/comfy/ltx25_flf2v_pixel.api.json \
  --set START_IMAGE=work/<name>/prep/start_frame.png --set END_IMAGE=work/<name>/prep/start_frame.png \
  --set PROMPT="<motion line>" --set NEGATIVE="blurry, smooth shading, camera move, zoom, extra limbs, text, background scenery" \
  --set SEED=<1,2,3> --set LENGTH=33 --set WIDTH=512 --set HEIGHT=512 -o work/<name>/<action>_s<seed>
python3 scripts/pixel_from_video.py convert work/<name>/<action>_s<seed> --master art/master/<name>.png \
  --prep work/<name>/prep/prep.json -o work/<name>/<action>_s<seed>/pixel --name <name>_<action> \
  --poses 16 [--loop for idles] --min-height 112 [--airborne 7,8 for jumps]
```
- Motion line: what moves and how, in plain words, camera locked, side view, same size ("pixel art goblin idle, chest rises, ears twitch, dagger hand sways, locked camera, side view"). Never name an anime character in a prompt; the master carries who it is.
- Three seeds per action. Read each `*_sheet.png` and `*_check.json` (PNG and JSON only; never the clip or GIF). Keep the seed whose check passes with the most motion and least drift. If none passes, try three more seeds or a tighter motion line before anything else.
- Poses: 16 by default with holds of 2 ticks at 24 fps; idles 8 to 12 are fine (`--poses 12`).
- Bosses: 192 canvas, `--size 768x768` (x4).
- Run every seed and action for one character in one sitting against the same ComfyUI server, so the models load once.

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
