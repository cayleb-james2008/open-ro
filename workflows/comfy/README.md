# ComfyUI graphs for the free local pixel route

API-format exports (Workflow > Export (API)) used by `scripts/comfy_run.py`, set up as the
`pixel-animate-local` skill describes. Expected files once the owner's desktop has done setup:

- `wan22_flf2v_pixel.api.json`: Wan 2.2 14B first-last-frame, 640x640, length 33, SaveImage output.
- `wan22_5b_i2v_pixel.api.json`: Wan 2.2 5B start-frame only, for 8 to 10 GB GPUs.

Placeholders are string values: `{{START_IMAGE}}`, `{{END_IMAGE}}`, `{{PROMPT}}`, `{{NEGATIVE}}`,
`{{SEED}}`, `{{LENGTH}}`. Model files stay on the owner's machine, never in this repo.
