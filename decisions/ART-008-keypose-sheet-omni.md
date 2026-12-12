---
type: decision
status: accepted
updated: 2026-12-11
---

# ART-008: Character animations come from a start/end pose sheet, with Omni 1.2 Flash drawing the motion between

> Changed in part by [ART-009](ART-009-whole-action-omni-clips.md) on Dec 11: one clip per whole action from its start key, and the end pose is a note, not a reject.

- Date: 2026-12-11
- Accepted by Cayleb. His words: "I'm 100% fine with us using Omni 1.2 from Google for video models"; "Why is it not doing a image to video?"; "You need to actually include a reference start frame of the character and it has to be generated with a rermovable background"; "We just need to nail the start frames and end frames for animations ... it could still be 4x3, and then have start and end frames generated for all the animations the characters will have, and then just that'll be how we generate the animations ... I think that's a solid idea."
- Why: the puppet clip he saw on the desktop barely moved, and Omni from a single start frame invents the whole motion. A drawn start and end pose for each action pins both ends, so the model only draws the motion between two poses that are already on model.
- Replaces: his Dec 10 line "dont generate the character animations with google flow" (now Omni in Flow draws the in-betweens) and, for character keys, ART-004's ban on ChatGPT frames: his image tool draws the key poses only; every in-between frame is still drawn by the video model, never by ChatGPT.
- Rules out: video-to-video from the puppet clip as the default; a start frame on a background that can't be keyed (no green, no gradient, no shadow); an action whose start and end poses are the same, run as one clip (split it at its key pose).
- Enforced by: `flow_omni_video.py` (each key must show in its Start or End slot before generating; two tries, then exit 4 with nothing generated), `pixel_from_video.py convert --start-key --end-key` (a clip whose first or last frame does not match its key fails with exit 3), `pixel_frames.py keysheet` (one canvas, one palette, size and cut-off checks per pose), `pixel_from_video.py prep --palette` (same background for every start and end frame), then `convert` and `check` as before. Layout: `skills/openro-quality/pixel-animate-local/keypose_layout_4x3.json`.
