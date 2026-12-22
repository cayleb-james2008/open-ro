---
type: workflow
status: active
updated: 2026-12-15
---

# Mobile-first UI and performance
Skills: `polished-hud`, `ui-critic-rubric`, `ui-style-lock`.
proposed(claude, 2026-12-15): the method below is a suggestion, not an owner gate. Roblox facts carry their source; owner rules are in [standing rules](../rules/standing-rules.md).

Design at 844x390 first, then 1920x1080.

## Phone UI
- Keep the thumbstick (bottom left) and jump button (bottom right) clear; respect the top bar and safe areas.
- Thumb-sized buttons, readable text, one job per screen, everything else behind a tap. Layout and readability floors: [13](13-ui-taste-and-presets.md).
- Every action works by touch; hotkeys are extra. Scale with layout objects, not fixed pixels.
- Map action slots deliberately: slot 0 fills the next empty slot, slots 1-7 are the on-screen mobile buttons, and slots 8-11 spill into overflow. On a phone, check that every action is reachable from that layout.
- `python3 scripts/ui_readability_check.py <game>` and captures through `scripts/verify_captures.py check`.
- A popup at the top centre of a phone sits where walk-up prompts appear: hold it while a prompt is on screen (`ProximityPromptService.PromptShown`), or it covers the button the player is reaching for. `proposed(claude, 2026-12-21)`
- `UIScale` grows from its frame's `AnchorPoint`. Centre-anchor a frame before scaling it, or everything drifts right and down. `proposed(claude, 2026-12-21)`

## Performance budget
Write targets in `state/<game>.md` before optimising: frame rate on a low-end phone, join to first input, client memory, server frame time with a full server. Measure the baseline first and name the device or emulator profile.
- Turn on `StreamingEnabled`; anchor static parts; reuse meshes and textures.
- Pool effects, floating numbers and drops. Effects run on the client.
- No per-frame remotes; send changes, not state.
- Cap lights and particle emitters; destroy closed `ViewportFrame`s.
- Disconnect events and clear tables when a player leaves.
- Look with MicroProfiler and Developer Console ([design guide](https://create.roblox.com/docs/performance-optimization/design)); compare before and after with the same scene.

## Join flow
Pre-roll ads change what a mobile join looks like: test it ([39](39-analytics-and-onboarding.md)).
- Playtest the ad in Studio with PlayerEmulator. Use the Player Presence property to park players until the ad finishes, so gameplay only begins once the ad completes.
