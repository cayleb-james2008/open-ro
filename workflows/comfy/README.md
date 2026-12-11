# ComfyUI graphs for the free local pixel route

API-format exports (Workflow > Export (API)) used by `scripts/comfy_run.py`, set up as the
`pixel-animate-local` skill describes. Expected files once the owner's desktop has done setup:

- `ltx25_flf2v_pixel.api.json`: LTX-2.5 22B distilled first-last-frame, 512x512, length 33, SaveImage output. Default (owner Dec 11: "use ltx 2.5 instead"), once Cayleb has accepted its license on Hugging Face.
- `wan22_flf2v_pixel.api.json`: Wan 2.2 14B first-last-frame + Lightning 4-step, same sizes. Fallback while LTX is not cleared, and the cross-check.
- `wan22_5b_i2v_pixel.api.json`: Wan 2.2 5B start-frame only, for 8 to 10 GB GPUs.

Placeholders are string values: `{{START_IMAGE}}`, `{{END_IMAGE}}`, `{{PROMPT}}`, `{{NEGATIVE}}`,
`{{SEED}}`, `{{LENGTH}}`. Model files stay on the owner's machine, never in this repo.

Measured setups (fill in from real runs: machine, kernel, image or install, attention, size, frames, seconds per clip):
