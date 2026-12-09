# Gates before anything ships
1. **Content safety.** No blood, gore, wounds or substances (smoking, vaping, drugs), nudity or revealing outfits in any generated or uploaded image. Run the check after every generation; a hit blocks the image. Reference: `skills/openro-quality/content-safety/SKILL.md`, code in `src/content_safety*.rs`.
2. **Naming.** No real franchise or character names anywhere public (UI, files, notifications, Discord, Roblox page). Run the portable gate in `checks/name-gate/` (adoption steps in its README): NameGate over shipped string literals plus your extra copy rules.
3. **Art.** Scored with `skills/openro-quality/ui-critic-rubric/SKILL.md` on a real screenshot; style locked to the set's anchors.
4. **Real Studio playtest** on desktop and mobile, every capture passing `scripts/verify_captures.py`, plus Playtest Agent report (hint only). Full walkthrough in `workflows/03-qa-and-playtest.md`.
5. **Retention gates** from `workflows/07-launch-loop.md`.
6. **Gameplay video.** A current gameplay video exists for the release and passes `python3 scripts/gameplay_video.py check`. Uploading it is the owner's go; see `workflows/09-gameplay-video.md`.
7. **Self-check** of your summary to the owner: point first, short, a one-line "Assumed:" for anything guessed.
