---
type: workflow
status: active
updated: 2026-12-19
---
# Game feel gate: could a stranger follow the game?

Owner, 2026-12-14, after playing Anime Pixel X:
- "I just don't know what's going on."
- "There's just not enough feedback for what's actually like what the users is doing."
- "Also, like, I have all these different crests ... there'd be images for the different crests created, or at least a way of like having different grades, like different tiers shown visually."
- "I'm also getting so many gems that I've bought all of the fancy like VIP and Robux-esque game passes ... they should be harder to buy"

The older skills list what a game should contain, and whoever built it marks it done. A feature that exists passes even when the player sees nothing. This gate asks someone who was not there.

`proposed(claude, 2026-12-14)`: the gate and every number below. An update is not reported finished until the game has a dated result for each row, with its picture. A fail is fixed, or named to the owner as not fixed.

## Who answers
Not the session that built it. Rows 1 and 2 are screened by the script, and a fresh session looks at the picture before a mark counts. The others go to a fresh session, or the player panel, with captures from real Studio play and no notes about intent.

## The rows
1. **Every tap explains itself.** For each button a new player can reach: a stranger sees only the screen before and after and says what happened, what they got and what to do next.
2. **The big moments are covered.** At least: first screen, first summon or unbox, first wave or round cleared, first upgrade, first reward claim, boss start, boss win, losing, and every reset, ascend or prestige button.
3. **The first screen says what the game is** in one line and points at one button. One thing asks for attention at a time in the first minute.
4. **Big moments take the screen.** A new character, a level up, a new world, a boss, an ascend: full screen or a wide banner that names it and stays about a second. Small gains can be a small popup.
5. **Every collectible has its own picture**, and its grade is clear from frame, colour or effect with the text covered.
6. **A next goal is always on screen**, with a progress bar and the reward at the end of it.
7. **Prices are worked out, not guessed.** From the game's own numbers, list currency held after 5 minutes, 30 minutes, day 1 and day 3 beside every price. First spend inside a minute. Nothing that is also sold for Robux can be earned on day 1.
8. **Nothing is spent or reset silently.** Big resets ask first and then show what was traded.
9. **Losing says why** and offers one way to get stronger.
10. **Tomorrow is visible:** what will be waiting is shown before the player leaves.
11. **Plain-Roblox copy & shallow punchy boosts (owner, 2026-12-15):** `"Now cut complicated words or overcomplication of different areas. I see we got Crit, Overdrive, Battle Instinct. You're making the names cool, I guess, but also it doesn't need to go that deep. You see how most games act, we're trying to follow, not go out of bounds."` Cut RPG jargon (`Crit Overdrive`, `Battle Instinct`, `Aether`, multi-stat soup) across blessings, relics, crests, gears, expeditions, and traits; use instant-read 0.5-second Roblox labels (`Big Hits (+50% DMG)`, `Fast Hits (+30% Speed)`, `Double Ult`, `Extra HP`, `2x Coins`, `2x Gems`, `Super Shield`, `Fast Charge`).

## Run rows 1 and 2
Take the before and after captures in real Studio play, then write what the code really does for each tap:

```bash
python3 scripts/feel_gate.py moments.json --out ~/Work/scratch/<game>-feel
```

Take each pair tightly around one tap, the after within a second: with auto-fight running, a late picture adds gold and gems the tap did not give and fails the "what I got" mark for nothing. The format is at the top of [feel_gate.py](../../scripts/feel_gate.py). It first checks the model can read a test picture, and exits 1 while any tap fails. The script is a screening aid, not yet a proof: two runs on the same five Anime Pixel X pairs on 2026-12-14 disagreed on 5 of 15 marks. A fail is a lead to check, a pass proves little, and the owner's own play outranks both. It has not yet been run on a tap the owner called silent (Ascend).
- Drive each tap with real player input: click it, walk to it, or press the prompt the way a player does. A shortcut or scripted call can make a dead control look alive, so remove it and replay the manual path before marking the row pass.
- A tap that lands near a control and changes nothing reads as broken controls, not a missed tap. Mark it fail.
- A dismiss tap that brings back the same dialog, or a dialog that repeats unchanged on the next action, is a fail.
- If the player panel ran, read its report first: it lists the game's script errors that a host-side log misses.
- Every reward named on a win, claim or shop screen shows its amount and what it is for, or the player cannot judge the win.

## What a strong first five minutes looks like
One game, Anime Pixel Legends, from an edited public review ([robXizz](https://www.youtube.com/watch?v=3U8NAcMVvUo), watched 2026-12-14). The marks are video time, not play time:
- 0:03 one welcome card: what you do, one button.
- 0:09 and 0:15 each new hero alone on a darkened screen with picture, name and stars.
- 0:20 an arrow and a short step card point at the one button to press next.
- 0:27 a full team of four is fighting, each with a health bar in the bottom strip.
- 0:55 a quest list with progress bars and the reward beside each.
- 1:15 a level up names the hero and the new level across the screen.
- 1:35 a special attack announces itself on a banner with its name.

## Watch it move before building it

owner(2026-12-14): "Also the ui for the minigame is very primitive feeling compared to modern minigames flare + i think thats just something across the board, your not copying the vibe because your not watching the animation, or watching videos of how things happen and reverse engineering them. for example the minigame might be reformated to something with two steps and animations that follow based on how well you perform both, sending you higher or what not. also for faces you shouldnt be using our own custom ones, theres many freely available faces."

1. For each moment (minigame, reveal, hit, purchase, launch), get gameplay video of the niche's top game.
2. Step through it frame by frame and write down: beats and their length, easing and overshoot, camera, particles, screen effects, sound, what the UI does and when.
3. Build to that, then twist it. Minigames: two skill steps, payoff scaled by both.
4. Compare as video, side by side. A still cannot show feel. Run the full 6-dimension [comparable bar loop](33-comparable-bar-loop.md) (`python3 scripts/bar_check.py <reference> <ours> -o bar_compare_sheet.png --grade`) and require `>= 8.0` on every rubric score with zero player-noticeable gaps before shipping.

## 3D pack reveal & finger-rip checklist (2026-12-19)
Lessons graduated from Snipe For Packs (`ef7ce44`) and Untitled Anime Card Game (`ff9a5a8`):
- **World `Highlight.DepthMode`:** Set `DepthMode = Enum.HighlightDepthMode.Occluded` on world highlights so default `AlwaysOnTop` outlines never bleed through 3D reveal stages, cards, veils, or depth blur.
- **Hide competing world lane packs & gate billboards during 3D reveals:** Alongside `WorldLabelGuard`, suppress `SnipePacks` parts/GUIs/`Highlight`s and gate billboards for the full reveal (defer cleanly if another verb owns visibility).
- **Zero-blink `SurfaceGui` split halves (`split_blank_frames == 0`):** Pre-warm split-half pack textures in a live GUI `ImageLabel` (even when cached), warm occluded halves inside the waiting pouch, and overlap hiding the intact pouch by 1 `RenderStepped` frame after split halves are enabled.
- **Projected viewport-bounds math in specs:** Account for `zMagnification` at the card Z plane in unit tests and assert worst projected card top `< 0.48 U` across every rarity/show tier on desktop and phone.
- **Finger-driven pack rips:** Allow mid-open pointer tap skip during `tearing` (guarded so swipe-release never double-triggers), set `TIP_MAX_WPS` >= fast phone swipe speed (~`8.0 w/s`, `TIP_K = 55`), and match reduced-motion `telegraphRect` directly to final scale (`1.0`).
- **Audio volume calibration matches live asset LUFS:** Never commit `+6 dB` remastered playback volumes ahead of uploading the remastered asset IDs; revert to live-asset volumes whenever upload is deferred or returns `403`.
- **Brightness & style match:** Bright voxel/simulator games clash with dark metallic fantasy plaques — match game brightness with vibrant Roblox display fonts + gradients + thick ink strokes and bright glossy toy card backs.
- **`AnimationConstraint` & `RunService.PreSimulation`:** Studio Play Solo R15 avatars use 15 `AnimationConstraint` joints (not just `Motor6D`) — pose via shared `GunRig:setJoint` on `PreSimulation`, skip rigid `Heartbeat` idle overwrites on `Rigged`/`CreatureMotion` bosses, set `CreatureMotion="idle"` on chasing guardians, and pose carry holds.
- **Parallel specs & OAuth seat hygiene:** Parallelize independent Lune specs (`xargs -P "${VERIFY_JOBS:-8}"`) while keeping set-swapping loops sequential (`SFP`: `13m15s -> 3m4s`). Never clone a live Vinegar OAuth2 refresh token across Studio seats (`invalid_grant` revokes the entire token family); use a distinct Roblox account per concurrent seat.
- **Client-side evolution & live aura tracking (`v15`):** Keep evolving world tiers (dummies, treadmills, pens) client-side so static server maps stay under `9,000` parts (`8,986/9,000`); track live roaming `Bone_Torso`/`PrimaryPart` in aura updates so creatures never walk out of their own aura; retire duplicate earn pops on merge.
- **Scoped self-hide, synced holograms & `FetchGate` (`v16`):** Roblox `TransparencyController` resets `LocalTransparencyModifier=0` every frame, so enforce hidden self-avatar at `Camera+1` while scoped; derive hologram `Card`/`CardFace`/`CardGem` from the static pedestal `CFrame` (never an already-rotated card `CFrame`); enforce `FetchGate` server X-clamp regardless of collision groups; light `ViewportFrame` previews brightly from the front (`255,255,255`) over glowing rarity gradients.
