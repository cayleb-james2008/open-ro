---
name: game-feel-juice
description: Numeric game-feel bar for Roblox simulators (hit/crush/break impact, coin and gem rewards, capsule/egg openings, UI tweens, layered sound, particle budgets). Read before any juice, VFX, audio, reward, hatch or HUD-tween work and before critiquing it.
---

# Game feel and juice

Top simulators feel good because every action fires 4 to 8 stacked layers inside 150 ms. One emitter and a sound is undercooked. Use `vfx_effect_generate` for the base module, then add the layers below. All times in seconds, all tweens non-linear.

## Easing and timing defaults

- Pop in: scale 0 -> 1.15 over 0.12 `Back/Out`, settle to 1.0 over 0.10 `Quad/Out`.
- Press: scale 1 -> 0.92 over 0.06 `Quad/Out`; release 0.92 -> 1.06 -> 1.0 over 0.16 `Back/Out`. Hover: 1.0 -> 1.08 over 0.12 `Quad/Out`.
- Panel slide: 0.28 `Quint/Out` in, 0.18 `Quad/In` out, from 60 px offscreen plus fade 0 -> 1.
- Never `Enum.EasingStyle.Linear` except spinning loops and fills. Prefer `Back`, `Elastic` (sparingly), `Quint`, `Exponential`.

## (a) Hit, crush, break impact

Layer stack (all fire on the same frame unless noted):
1. Anticipation 0.08 to 0.12: target scale 1 -> 0.9 (squash) or attacker pulls back 15 percent.
2. Hitstop 60 to 90 ms (0.06 to 0.09 s; 120 ms for a crit or boss). Freeze animation speed to 0.05 on attacker and target, not the whole server clock.
3. Flash frame: target `Highlight` FillColor white, FillTransparency 0 -> 1 over 0.08, or SurfaceAppearance neon swap for 2 frames.
4. Shockwave ring: flat Neon cylinder/part, size 1 -> 14 studs over 0.30 `Quint/Out`, Transparency 0.2 -> 1, tinted to rarity or element.
5. Debris/shards: 8 to 16 small parts or `ParticleEmitter` Rate 0 + `:Emit(12)`, speed 25 to 45, `Acceleration = (0,-60,0)`, lifetime 0.5 to 0.9, spin random, size shrinking 1 -> 0 via NumberSequence.
6. Dust: 6 to 10 grey-beige puffs, size 2 -> 6, Transparency 0.4 -> 1, lifetime 0.6, upward drift 4 studs/s.
7. Camera shake: amplitude 0.25 (light) / 0.5 (heavy) / 1.0 (break or boss) studs, 18 to 25 Hz noise, exponential decay over 0.18 / 0.28 / 0.45 s. Skip FOV punch above 4 degrees.
8. Squash/stretch on recipient: scale (1.2,0.8,1.2) for 0.05 then spring back `Elastic/Out` 0.35. On break, scale up 1.1 then pop to shards.
9. Number pop: damage text spawns at hit point, rises 4 studs, scale 0.6 -> 1.3 (`Back/Out` 0.1) -> 1.0, fades over 0.7 starting at 0.4. Size scales with magnitude; crits 1.6x with a `!`. Random x-offset +/-1.5 so stacks do not overlap.
Rarity text colors: Common #FFFFFF, Uncommon #6BFF6B, Rare #4DA6FF, Epic #B96BFF, Legendary #FFC93D, Mythic #FF4D6D (add UIGradient plus 2 px dark stroke).
Sound pair: see (e). Rule: a crush that destroys something has strictly more layers than a normal hit.

## (b) Reward moments

- Fountain: 10 to 30 coins/gems (cap 40) burst from the source, initial speed 30 to 50 up/outward, gravity, bounce once, spin. After 0.45 s each homes to the HUD counter: magnet curve over 0.5 to 0.8 s `Quad/In`, staggered 0.02 s apart, shrinking to 0.6.
- Each arrival: counter text scale 1 -> 1.25 -> 1 (0.12 `Back/Out`), plus a short tick sound with pitch rising 0.04 per coin up to +0.5.
- Counter tick-up: tween displayed number to target over 0.4 to 0.8 s `Quad/Out` (never snap), thousands separators or abbreviations (1.2K, 3.4M).
- `+N` floater: at the HUD or source, rises 2.5 studs/60 px over 0.9 s, fade last 0.4 s, gold #FFD84D for coins, cyan #5CE1FF for gems.
- Streak/combo: counter x2, x3 ... with scale kick 1.4x per step, color shift white -> gold -> orange -> red, timer bar that visibly drains, break sound when it drops. Milestones at 5/10/25/50 get a banner slide plus 0.3 shake.
- Big drops (rare+): add a 0.4 s light beam column and screen-edge glow 0.3 s.

## (c) Capsule / egg opening

Total 3 to 6 s for common, up to 8 s for mythic. Skippable after first reveal, with auto-open option.
1. Buildup 1.2 s: egg shakes with rotation +/-6 deg at 3 Hz rising to +/-15 deg at 9 Hz; glow grows; sound loop rises +0.5 pitch.
2. Crack 0.3 s: 3 crack decals/lines appear one per 0.1 s, each with a tick sound and 0.15 shake. Light leaks through in the rarity color.
3. Light burst 0.25 s: full-screen white at 0.6 transparency flash, Neon sphere 2 -> 30 studs fading out, ring shockwave, 20 to 30 sparkle emits.
4. Reveal: pet scales 0 -> 1.2 -> 1.0 `Back/Out` 0.35 with a bobbing idle.
5. Name card slam-in: card drops from 1.6x scale to 1.0 in 0.18 `Quint/In` plus 0.4 shake on impact; name in rarity color, rarity banner, chance text ("1 in 5,000").
6. Confetti: 40 to 80 pieces, mixed rarity palette, gravity, 2 s life.
Rarity escalation (each tier adds, never replaces):
- Common: steps 1 to 4, no card shake, 1 light sound.
- Uncommon/Rare: + extra crack, brighter burst, blue chime, shake 0.3.
- Epic: + 0.5 s hitstop before burst, vignette in rarity color, shake 0.5, choir pad.
- Legendary: + screen dims to 0.5 and spotlight, 1 s extra buildup, god-ray beam, shake 0.8, fanfare.
- Mythic: + 0.4 s slowmo, background color wipe, 2 shockwaves, chat or server-wide announcement, rainbow/gradient name, 4 s of sparkle fall.
Multi-open (x3/x10): shorten each to 0.6 s and show a grid with staggered pop-ins 0.08 apart; the rarest still gets its own full beat.

## (d) UI tween rules

Every button: hover scale, press squash, release overshoot, click sound. Every panel: slide plus fade, and a dim backdrop 0 -> 0.5. Every new element: pop-in. Every number: tick-up. Notifications: slide in 0.25 `Back/Out`, hold 2.5 s, slide out 0.2. Use `TweenService` with `UIScale` so layout is untouched. Rarity frames get a looping slow shimmer (UIGradient offset, 2.5 s).

## (e) Sound juice

- Hit: 3 layers (transient click, body thump, tail/whoosh) each with `PlaybackSpeed = base * random(0.92, 1.08)`, volume +/-10 percent. Rotate 3 to 4 variants so no sample repeats back-to-back.
- Combo: pitch up 1 semitone (x1.06) per hit, cap at +7 semitones, reset after 1.5 s idle.
- Rewards: coin tick (rising pitch), gem chime, level-up sting 0.8 s.
- Rarity stingers: Common soft pop; Rare bell; Epic rising synth swell; Legendary brass/choir 1.5 s; Mythic 2.5 s full fanfare plus sub drop. Always play on the burst frame, not the buildup start.
- Mix: SFX 0.6 to 0.8, music 0.25 to 0.4, duck music to 0.15 for 1 s under Legendary+. Use `SoundGroup`s (Master, Music, Sfx, Ui). Every action, including UI clicks and failures, has a sound.
- **Real studio SFX & chill copyright-free YouTube jazz BGM (zero barebones AI SFX packs):** Default all game BGM to copyright-free YouTube **lo-fi jazz / jazz rap** for relaxed menus & lobbies (avoid hyped EDM in menus) and **jazz house / jazz rap** (`music_search` genres `jazz-rap`, `jazz-house`, `lofi`) for active gameplay, alongside real studio WAV SFX (Mixkit, OpenTracks/DOVA-SYNDROME SE, Sonniss, Kenney) and human-composed BGM (DOVA-SYNDROME / OpenTracks when custom orchestral/battle themes are requested).
- **Contextual SFX matching:** Every sound must match its visual hit type — never drop a random metallic clank on an energy, punch, or non-blade attack.
- **Ability & character attack SFX:** Every character ability/skill MUST have audio feedback — at minimum a templatized archetype/element SFX set (`slash`, `energy_burst`, `beam`, `lightning`, `domain`, `buff`, `heal`), and for anime/IP games, pull short authentic anime battle-cry / signature attack SFX clips for character abilities and ultimates.

## (f) Performance budgets

- Active ParticleEmitter particles: <= 300 on screen total desktop, <= 120 mobile; emit bursts with `:Emit(n)`, `Rate = 0`.
- Single burst <= 40 particles; shard parts <= 16, anchored-off parts only briefly.
- Other players' effects: 50 percent counts beyond 60 studs, none beyond 120. Detect low-end via `UserInputService.TouchEnabled` and quality level.
- Reuse pooled parts for numbers and coins (pool of 40); never create Instances per frame.
- Clean up everything: `Debris:AddItem(obj, lifetime + 0.5)`; disconnect `RenderStepped` connections when effects end; no looping emitters left Enabled.
- Camera shake runs on the client only, server fires one RemoteEvent with intensity.

## Failure signatures (undercooked)

- One flat ParticleEmitter with default size, no color gradient or size curve.
- No hitstop, no flash, no shake: the hit "does nothing".
- Linear or instant tweens, buttons that do not react, panels that snap open.
- Silent hits, UI clicks or rewards; identical un-randomized sound every time.
- Barebones AI-synthesized SFX packs, mismatched random metallic clanks, or silent character ability/skill effects.
- Static numbers (counter snaps, no +N floaters, no bounce).
- Egg opens with a fade and a text label; all rarities look the same.
- Coins appear in the inventory instead of flying to the HUD.
- Effects that never clean up, or that lag mobile.

## Pre-handoff checklist (juice role and critic score each, 1 point apiece)

1. Hit has flash + hitstop 60-90 ms + shockwave + debris/dust + shake + squash.
2. Damage/reward numbers pop, rise and use rarity colors.
3. Coin/gem fountain flies to HUD and the counter ticks and bounces.
4. Capsule opening has buildup, crack, burst, name card slam, confetti and escalates by rarity.
5. All UI tweens use Back/Quint easing; buttons have hover and press feedback.
6. Every action has layered, pitch-randomized sound; combos rise in pitch; rarity stingers exist.
7. Particle caps, mobile scaling and `Debris` cleanup are present.
8. No failure signature above remains. Score < 7/8 means send back to juice.
