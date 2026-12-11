# Note for the desktop: put the new effect layer on the ACL cast (Dec 11)

Pull open-ro `main` so you have this version (effect layer, `cover` check, and the better bite snap).

Why: Cayleb graded the new effect layer on Dec 11, "Looks right" and "Looks drawn in", and asked for it to be the default. It's now the default in the `pixel-keyframe` skill: attack effects drawn as sprite art at the character's own pixel size and palette, anchored to its mouth, hands and body, always inside the frame.

Goal for you: every ACL character's attack, skill and ultimate clips use the effect layer, through Cayleb's own art steps and cast-map. Each character's effects are its own moves from the show, chosen from its cast-map entry; a hit is the character reacting, nothing flying in. Signature techniques from the shows are yours to make with his art steps; Open-Ro only supplies the layer and the checks.

Done means, per character: each action passes `python3 scripts/pixel_keyframe.py animate` with `"pass": true` and `"bareBody": false`, a fresh grader rates it level with or better than the current clip, and Cayleb gets one side-by-side GIF per character to judge. Anything `cover` flags gets redrawn first (Finger Bearer's robe is in `docs/desktop-note-finger-bearer-robe-20261211.md`).

Cost: no credits unless a sheet needs redrawing; a few seconds per action.
