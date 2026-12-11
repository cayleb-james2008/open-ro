# ComfyUI graphs for the free local pixel route

API-format exports (Workflow > Export (API)) used by `scripts/comfy_run.py`, set up as the
`pixel-animate-local` skill describes. Expected files once the owner's desktop has done setup:

- `ltx25_flf2v_pixel.api.json`: LTX-2.5 22B distilled first-last-frame, 512x512, length 33, SaveImage output. Default (owner Dec 11: "use ltx 2.5 instead"; "Nah just scrap wan 2.2, ltx 2.5 will def outplay that model") after the Hugging Face license gate check passes.

- `ltx25_union_control_pixel.api.json`: LTX-2.5 22B distilled image-to-video with the Union Control IC-LoRA, guided by a control clip from `pixel_puppet.py render` (depth or edges). Master as first frame, 640x640, length 33 to match the control clip. Extra placeholders: `{{CONTROL_VIDEO}}`, `{{LORA_STRENGTH}}`, `{{CONTROL_STRENGTH}}`. Needs Lightricks' ComfyUI-LTXVideo nodes; built from the node pack's `LTX-2.5_ICLoRA_Union_Control_Distilled.json`, not yet run on the desktop (check the LoadVideo input name on first run).

Placeholders are string values: `{{START_IMAGE}}`, `{{END_IMAGE}}`, `{{PROMPT}}`, `{{NEGATIVE}}`,
`{{SEED}}`, `{{LENGTH}}`. Model files stay on the owner's machine, never in this repo.

Measured setups (real runs, 2026-12-11):
- AMD Ryzen AI Max+ 395 / Radeon 8060S (gfx1151), kernel 7.3.6-17-omarchy, native ComfyUI 0.48.0 in its own venv, torch 2.15.0+rocm10.0, `--bf16-vae --disable-mmap --use-split-cross-attention` (default attention segfaults on this ROCm stack). LTX-2.5 FLF2V, 512x512, 33 frames: 64.5 s for the first idle clip (models loaded once, same server for all seeds).