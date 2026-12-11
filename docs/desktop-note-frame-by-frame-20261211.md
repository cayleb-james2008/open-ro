# Note for the desktop: ACL animation is frame by frame now (Dec 11)

Pull open-ro (branch `art/keyframe-route` until Cayleb merges PR #223, then `main`) and anime-card-legends so both match this version.

What changed: Cayleb made frame by frame the default for Anime Card Legends and for pixel-art character animation (decision ART-014). Omni clips in Flow are no longer the default there; keep them only as a fallback. Other games and styles, card art, voxel/3D and VFX keep their routes.

Goal for you: give every ACL hero, goon and boss a 4x4 reference sheet from Cayleb's image tool (print the prompt with `python3 scripts/pixel_keyframe.py layout`; real character, show outfit, magenta background), then animate idle, attack and hit for each one with the `pixel-keyframe` skill. Done means each action passes `pixel_keyframe.py animate`, a fresh grader rates it level with or better than the current clip, and Cayleb gets one side-by-side GIF per character to judge. Grade 4 Curse is the worked example in anime-card-legends `art/keyframe-proof-20261211/`.

Cost: no credits; a few seconds per action. The time goes into the sheet and the grading.
