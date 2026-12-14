# Job: build one UI screen or panel

You build ONE Roblox screen (shop, index, rewards, HUD corner) as Luau, matching the reference picture. You cannot run Roblox; the coordinator will, and sends you back what it looked like.

## Output

Write `screen.luau`: a ModuleScript returning `function(parent: ScreenGui)` that builds the screen and returns its root frame.

## Rules

1. Scale sizes (`UDim2.fromScale`) with `UIAspectRatioConstraint`, so it works from a 844x390 phone to 1920x1080. Nothing off screen, nothing overlapping, touch targets at least 44 px.
2. Chunky: thick dark outlines, rounded panels with a darker bottom edge, bold rounded font with a text outline, one bright colour per meaning.
3. Use only image ids named in the ask; otherwise plain frames. Never invent asset ids.
4. Close button top right, `Selectable` buttons for controllers, readable contrast.
