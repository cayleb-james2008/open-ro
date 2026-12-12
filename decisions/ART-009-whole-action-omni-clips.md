---
type: decision
status: accepted
updated: 2026-12-11
---

# ART-009: One Omni clip per whole action, from its start key; where it ends is a note, not a reject

- Date: 2026-12-11
- Accepted by Cayleb. His words: "Omni is the newer model id just reccomend sticking with it"; after watching the goblin attack clip the end-pose check had thrown away: "I just watched the Omni 1.2 flash attack, and it was pretty perfect in terms of quality, for sure."
- Why: two goblin attack runs (8 s and 4 s, both Frames slots proven filled) matched the Start key at 99.6 to 99.7% but reached only 46 to 49% of the End key. Omni in Flow honours the Start slot and draws the rest of the move itself, and the move it drew was the full attack he liked. Splitting an action into start-to-end segments threw away good clips.
- Rules out: splitting an action into key-to-key segments as the default; rejecting a clip because its last frame isn't the End key; switching to Veo 3.1 Lite or another model when an end pose is missed (he keeps Omni).
- Keeps: the Start key must be in its slot and match the clip's first frame (a clip Flow drew without it shows another character and is thrown away, exit 3); same palette and size; feet planted unless the move steps; nothing clips out of frame (ART-007); no fringe, speckle or ghosted frames (ART-006); 8 to 12 drawn poses (ART-003).
- Replaces in ART-008: "an action whose start and end poses are the same, run as one clip (split it at its key pose)" and the end-key reject. The key pose sheet stays: every action's start key comes from it, and the End slot is still used where it helps (idle loops).
- Enforced by: `pixel_from_video.py convert --clip-timing --start-key` (start key checked; End key reported under `notes`; still frames at either end trimmed; poses keep the clip's own timing as holds), `pixel_frames.py check`, the grading GIF for Cayleb and the contact sheet plus check JSON for a reviewer of another model. Layout: `skills/openro-quality/pixel-animate-local/keypose_layout_4x3.json`.
