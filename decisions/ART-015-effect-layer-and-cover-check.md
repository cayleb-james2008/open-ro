---
type: decision
status: accepted
updated: 2026-12-11
---

# ART-015: Effects are their own layer at the sprite's pixel size, and uncovered-looking bodies are flagged (ACL and pixel art)

- Date: 2026-12-11
- Asked for by Cayleb. His words, on effects: "a lot of the attack effects that are being drawn directly over are very low quality and not drawn well into the animation"; "making sure the model is actually drawing all the needed effects to fit the style of the pixel art and actually, like, make sure it meshes in nicely". On Finger Bearer (Grade 4 Curse): "finger bearers gotta keep a shirt/rope, its a fully nude looking cursed spirit, even with no genetalia i feel like roblox would flag it, regen him with a robe or smthn".
- Effects: `pixel_keyframe.py animate` draws attack effects (`flame`, `smear`, `jaws`, `burst`, `splash`) on their own layer, on a grid the size of the sheet's drawn pixel (`pixelStep` in keys.json, or `"grid"` in the recipe), shaded by depth like sprite art, in the character's own palette, anchored to each pose's hand, head and body points, and checked to stay inside the frame. The older stroke effects (`aura`, `bite`, `claw`, streaks) still work for old recipes but new recipes don't use them.
- Proof: Grade 4 Curse attack, before vs after, three fresh graders: drawn-in 3-4 → 5-7, reads as the move 3-4 → 6-7, inside the frame 10/10 both. The bite jaws are still the weakest part.
- Cover check: `pixel_keyframe.py cover` (and every `animate` run, as `bareBody`) flags a character whose head and torso are one skin-coloured material. Calibrated: flags Grade 4 Curse, flags none of 140 ACL sprites. A flagged character is never sent to Cayleb or uploaded; it is redrawn in the show outfit, or with a robe or rope cloth where the show has none. Never an invented outfit (ART-005).
- Keeps: ART-014 and everything it keeps; ART-011's own-moves-only and hit-reacts-only rules.
- Update, same day: the bite's snap frame is now one closed jaw with meshed teeth, and its fade is two or three sparks where the jaws met (blind review on the original test creature Bogmaw: bite 6 → 8, drawn-in 6 → 7, clarity 5 → 8). Effects are tuned and proved on Bogmaw (`skills/openro-quality/pixel-keyframe/testchar/make_bogmaw.py`), never on the ACL cast; applying them to the cast is the desktop pipeline's job through Cayleb's own art steps (`docs/desktop-note-effect-layer-cast-20261211.md`). Cayleb graded the effect layer "Looks right" and "Looks drawn in".
