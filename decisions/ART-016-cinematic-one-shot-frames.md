---
type: decision
status: accepted
updated: 2026-12-11
---

# ART-016: Cutscenes start from one image holding both frames, with references

- Date: 2026-12-11
- Asked for by Cayleb. His words: "for the pair up animations/making unique animations like that we could go about the same method, or make cutscenes that breifly popup on screen in a panel as a cinematic for there teamups, ultimate moves/whatever we need a cutscene for. Background animations were also looking good when generated with omni 1.2 previously. remember all this only works with reference images + propper prompting and nailing the start and end frames for the animation before hand using chatgpt and generating both in 1 shot."
- Decision: pair-ups and unique moves in game use the frame-by-frame method (ART-014). Team-ups, ultimates and anything that needs a cutscene can instead be a short clip in a pop-up panel. Animated backgrounds use Omni 1.2. Every cinematic starts from reference images, then one image-tool generation that draws the start and end frames together, then Omni animates between them.
- Rules out: start and end frames from separate generations; prompting a cinematic without references.
- Enforced: `scripts/cinematic_frames.py split` cuts the one image and records it; `cinematic_frames.py check` and `flow_omni_video.py --cinematic` refuse a job whose frames are missing, not from one image, edited after the split, or identical. Tests in `scripts/test_cinematic_frames.py`. Steps in the `cinematic-cutscene` skill.
- Keeps: ART-011 (own-move effects, nothing cut off, his eye final), ART-014, ART-015.
