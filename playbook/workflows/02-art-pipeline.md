# Art pipeline
Skills: `anime-art-forge`, `ui-style-lock`, `ui-style-recipes`, `icon-craft-bar`, `ui-critic-rubric`, `polished-hud`, `reference-first-craft`, `pixel-sprite-forge`, `placeholder-art-slots`, `hero-forge-quality`, `vfx-model-pipeline`, `roblox-craft-bar`, `world-craft-bar`, `content-safety`.
1. Icons and UI are always image-generated from reference images of popular Roblox games, with every earlier accepted asset of the set attached as a style anchor. Wording alone never holds a style. No procedural icons shipped.
2. Fix flagged art by editing the original and removing only the violation. Boost aura and effects, never soften the style.
3. Thumbnails and ads: stylized poster + 3D model sheet of the base Roblox character + stylized character picture. The poster style wins; the character becomes a Roblox-model version inside it. Card art keeps the character's own stylization.
4. Every image goes through the content-safety check (`checks/README.md`) after generation. Never mention banned categories in prompts.
5. Judge with `ui-critic-rubric` on a real screenshot. UI is not done until someone has looked at one.
6. Save the user's preferred art workflow in `state/<game>.md` so the next set starts from it.
