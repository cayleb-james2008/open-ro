# Open-Ro v3 Roblox Craft Constitution (Primary-Sourced Architecture)

Every Open-Ro crate, Blender/ChatGPT craft pipeline, Luau kit, swarm role charter, and verification gate enforces these 10 non-negotiable laws derived from official Roblox Creator Docs, Roblox DevForum pro workflows, `awesome-roblox`, and `useful-roblox-resources`.

## Law 1 — 100% Native Resizable Roblox UI (Never Bake Buttons, Modals, Bars, or Strokes Into Raster PNGs)
- **Native Roblox instances own all structure, corners, gradients, and strokes:** `Frame` / `TextButton` + `UICorner` + `UIGradient` (`<= 6` color stops; tween `Offset`/`Rotation`, never rebuild sequences per frame) + **ONE single-source-of-truth `UIStroke` theme token** (`StrokeSizingMode = Enum.StrokeSizingMode.ScaledSize` / viewport-relative `UIStrokeAdjuster`, with child `UIGradient` inside `UIStroke` for cyan-gold glowing rims) + `UIPadding` + `UIListLayout` / `UIGridLayout` + `UIAspectRatioConstraint`.
- **Every button, modal, pill, XP bar, and rarity card resizes losslessly** across `1920x1080`, `1280x720`, `1024x768`, and `844x390` mobile with **100% uniform stroke weight** and zero 9-slice distortion or squeezed interiors.
- **Raster image generation (`chatgpt-imagegen`) is strictly limited to what native Roblox UI cannot draw:**
  1. Frameless transparent inner **icons** (`icons/*.png`, zero baked borders/tiles/outer frames, zero chroma holes, `PixelFix` RGB alpha-bleed).
  2. Full-bleed **banner / card background illustrations** (`banner_stage_bg.png`, clipped cleanly inside `ClipsDescendants` native frames).
  3. **2D radial glow overlays** behind `ViewportFrame` (`WorldModel`) cards (since `ParticleEmitter` does not render inside `ViewportFrame`).
  4. **4x4 / 8x8 Anime VFX Flipbooks** (`vfx_flipbooks/*.png` on pure `#000000` for `ParticleEmitter.FlipbookLayout = Grid4x4`, `OneShot` / `Loop`).

## Law 2 — Characters From a Reference (Tripo Subscription + Headless Blender)
- **Reference first:** Every hero starts from an approved reference image; forge it through **Tripo Subscription** (`tripo_studio` default via shared headless Camoufox or optional `tripo_api` OpenAPI v3), then normalise in headless Blender (`.mesh` v2.00, honest visual audit) and compare the render with the reference before approval.
- **NPC/Crowd Perf:** Use `AnimationController` + `Animator` on large companion/enemy crowds instead of heavy `Humanoid` controllers.

## Law 3 — Two-Lane Stylized 3D Environments (Tripo Subscription Default + Free Roblox-Stylized Blender MCP)
- **Normal-Transferred Stylized Foliage:** Smooth-tapered trunks + billowing multi-plane/cloud leaf clusters enveloped by a smooth UV Sphere (or half-sphere/umbrella for bushes/grass) with Blender **`Data Transfer` (`Face Corner Data -> Custom Normals`, `Projected Face`)** so foliage lights as one luminous unified anime canopy without harsh flat-plane shadows.
- **Sculpted Multi-Ledge Faceted Cliffs (Zero Cones):** Layered beveled rock shelves (`Subsurf` + controlled Voronoi/Clouds `Displace` + `Auto Smooth` `38°` faceted clay planes + mossy top-caps).
- **Two-Lane 3D Stack (Zero Local Neural Image-to-3D):** (1) Use **Tripo Subscription** (`tripo_studio` shared Camoufox default or optional `tripo_api` OpenAPI v3) for hero stylized creatures, wearables, eggs, and sculpted relics -> Blender normalization -> `.mesh v2.00`; (2) use **Free Blender MCP (`blender-mcp-oss`) & Free Blender Modeling Skills** with Roblox stylization defaults (`1u = 1 stud`, Y=0 ground pivot, `-Z` forward, chunky silhouettes, satin PBR roughness `0.62–0.85`, zero foil blowout)** for free props, modular architecture kits, normal-transferred foliage, and Native Parts + `SurfaceAppearance`.
- **Luminous Anime Lighting (`LightingCompositor.luau`):** Future/ShadowMap, lifted bright `OutdoorAmbient`, golden-hour/twilight sky gradient, soft `Atmosphere`, high-threshold `BloomEffect`, `ColorCorrectionEffect`.

## Law 4 — Retention-Engineered Game Design & Systems Brain
- **10-Second FTUE:** Zero tutorial walls; clear `>= 35`-stud spawn-to-focal sightline; immediate starter tool -> first break/action -> juicy reward within 10 seconds.
- **Infinite Core Loop:** `Act -> Client-Predicted Feel (Object-Pooled VFX + 4x4 Flipbooks + 0.06s Hitstop + RbxCameraShaker + Pitch-Varied SFX) -> Server-Authoritative State (t payload validation + ProfileStore + ZonePlus + CollectionService) -> Tiered Anticipation Reveal -> Public World Flex (Physical Pedestals) -> Micro-Milestones (Quests / Index / Fusion) -> Social Friction (Base Shields + Steal/Intercept) -> Rebirth + Global Weather FOMO`.
- **100% Data-Driven `Config/` Registries:** Units, eggs, weapons, banners, quests, and weather defined declaratively in `src/shared/Config/`.

## Law 5 — Fail-Closed Reference Purity & Vertical Craft Proof
- **Wiki-first + official Roblox media + visually audited 1080p frames ONLY** (`verified_gameplay: true`; zero unvetted video scraping).
- **1-Asset-Per-Category Vertical Craft Proof** visually inspected via `read_file` before scaling production.
- **Mandatory Side-by-Side Bar Self-Critique:** Before claiming `[done]` on ANY world, character, accessory, tool, or UI render, builders and `cold_verifier` MUST open the generated render AND its matching verified Open-Ro bar reference (`lobby_plaza_ref_01.jpg`, `summon_banner_modal_ref_01.jpg`, `hud_icon_rails_ref_01.jpg`, `bottom_hotbar_xp_ref.png`) side-by-side via `read_file` and self-diagnose & fix any gap (empty void horizon, small timid icons, generic cards instead of 3D character busts, opaque geometry covering `585x559` painted chest swatches, radial starfish hair, segmented halos, or primitive untextured props) without waiting for user feedback.

## Law 6 — Pro Roblox Accessory Creation (Rigid & Layered UGC)
- **Strict Geometry & Budget:** Author hard-surface rigid accessories (`crown`, `pauldron`, geometric visors/halos) **Forma-first** via `~/.local/bin/forma` (`Forma-Pipe` `--strict` + `forma lint` contact check -> `.glb` -> `.mesh v2.00`, falling back to Blender 5.2.2 for organic hair/cloth sculpts & turnaround lookdev). Rigid accessories MUST be `<= 4,000` triangles, a single watertight manifold mesh (`Ctrl+J`, `Merge by Distance`, `Delete Loose`, zero coplanar or zero-area triangles, `Apply All Transforms` `Ctrl+A`, outward normals `Shift+N`), sculpted at 1 Blender unit = 1 Roblox stud with Forward `-Z` and Up `+Y`.
- **Canonical Attachment Origin:** Place the mesh origin precisely at the target `RigAttachment` (`HatAttachment`, `HairAttachment`, `NeckAttachment`, `FaceFrontAttachment`, `BodyBackAttachment`, `BodyFrontAttachment`, `WaistCenterAttachment`, `LeftShoulderAttachment`, `RightShoulderAttachment`).
- **PBR & Metadata Contract:** Textures `512x512` or `1024x1024` (max `2048x2048`) wired through `SurfaceAppearance` (`ColorMap`, `NormalMap`, `RoughnessMap`, `MetalnessMap`). Export `.mesh v2.00` + `.fbx` + `.glb` + `.accessory.json` (`accessory_type`, `attachment_name`, `original_size` Vector3 to prevent avatar scaling bugs, `triangle_count`, `watertight`, `pbr_textures`).
- **Layered Clothing Cage Checklist (when cages are authored):** Inner + Outer Cage present, physical asset completely inside Outer Cage, tight Outer Cage hugging, clean non-overlapping UVs, zero collapsed vertices.

## Law 7 — Pro Roblox Tool & Weapon Creation (`Motor6D` + `GetMarkerReachedSignal` + `ShapecastHitbox` + Active-Window `Trail`)
- **Hybrid Tool Geometry (`Forma` + Blender):** Build crisp beveled/CSG hard-surface weapon blades, guards, hammers, and handles **Forma-first** (`~/.local/bin/forma` `--strict` -> `.glb` -> `.mesh v2.00` + `forma lint`) or Blender 5.2.2 sculptural passes with `BodyAttach`, ordered `DmgPoint`s, and `TrailBottom`/`TrailTop` coordinates.
- **Dynamic `Motor6D` Grip Rig (Zero Static `RightGrip` or `.Touched`):** On equip, replace stiff `RightGrip` welds with a dynamic `Motor6D` (`Tool6D` pattern linking `Right Arm`/`RightHand` to `BodyAttach`/`Handle`) plus internal sub-part `Motor6D` joints so animations smoothly drive weapon slashes, spins, and reloads.
- **Animation Marker Timing:** Drive hitbox windows, blade trails, and VFX bursts from `track:GetMarkerReachedSignal("HitboxStart" | "HitboxEnd" | "TrailStart" | "TrailEnd" | "VfxBurst")` with deterministic fallback timing when running headless/procedural swings (never hardcoded `task.wait()` chains).
- **Volumetric `ShapecastHitbox`:** Melee hit detection MUST use `Workspace:Blockcast` / `Spherecast` swept across ordered `DmgPoint` attachments along the strike edge (zero `.Touched`).
- **Active-Window `Trail` & Client Prediction:** Weapon `Trail.Enabled = false` by default; toggle `true` ONLY between `TrailStart` and `TrailEnd`. Client predicts local swing/Trail/VFX immediately -> sends `ByteNet`-serialized intent to server -> server validates with `t` + cooldown + range -> broadcasts -> confirmed hit triggers `0.05–0.12s` hitstop + `RbxCameraShaker`.

## Law 8 — 2025–2026 Trending Roblox Game Idea Development & RFY Algorithm Engineering
- **28-Day RFY Window (QPTR Deprecated):** Optimize every concept via `openro ideate` / `Director` for Roblox's 2025–2026 Home Recommendation (RFY) signals: low first-play bounce rate, Deep Play-Through Rate, Day 1 / Days 2–7 / Days 8–28 return hooks, and **Intentional Co-Play Days** (friend parties / shared server play).
- **Six Mandatory Meta Pillars (`Rfy2026Scorecard >= 80`):**
  1. **Verb-a-Noun Instant Clarity** (*Grow a Garden*, *Steal a Brainrot*, *Break & Steal an Egg*) + 10-second bounce-proof FTUE.
  2. **Asynchronous Real-Time Offline Progression** (eggs incubating / base vaults accruing offline up to capped hours -> healthy Day 2–28 return habit without mandatory AFK).
  3. **Intentional Co-Play Multiplier** (friend luck bonus, raid assist, shared global weather/boss events).
  4. **Clippable Social Friction** (physical display pedestals, temporary base shields, steal/intercept alarms, dramatic server-wide Secret reveals).
  5. **28-Day Depth & LiveOps Monetization** (rotating 5–60 min FOMO shops/banners, Collection Index, Star Fusion, Traits, Evolution, Rebirths, clean split between convenience acceleration and collection prestige, data-driven `Config/` for weekly updates).
  6. **High-CTR Packaging Spec:** A/B testable thumbnail brief (extreme color readability, focal silhouette + emotion, bold focal object, zero cluttered text walls).

## Law 9 — Attribute-Driven Anime VFX (`EmitCount` / `EmitDelay` / `EmitDuration`), Mesh VFX & Spatial Audio
- **Attribute-Driven Timeline Runner:** Tag `ParticleEmitter`s inside VFX templates with `EmitCount`, `EmitDelay`, and `EmitDuration` Instance Attributes executed by `VfxPool.playAttributeVfx`, paired with custom 3D Mesh VFX (`VfxPool.spawnMeshVfx`: crescent slash waves, aura domes, shockwave rings) and 4x4/8x8 additive flipbooks — zero hardcoded `task.wait()` VFX chains.
- **Explicit Spatial Audio Lifecycle:** Set `SoundService.DefaultListenerLocation = Enum.ListenerLocation.Camera` explicitly inside `SoundDirector.init()` and stop/recycle spatial audio (`AudioPlayer`/`AudioEmitter`/`Sound`) on `AncestryChanged` / `Destroying` BEFORE host parts stream out (preventing orphaned flat 2D audio leaks under `StreamingEnabled`).

## Law 10 — Production Persistence, `StreamingEnabled` & Native Server Authority
- **`ProfileStore` Pre-Load Session Locking:** Always call `AddUserId` and `BindToClose`; validate/load player profiles BEFORE spawning or replicating UI, and `player:Kick()` cleanly on load failure rather than spawning players into a vulnerable default state.
- **`StreamingEnabled`-Safe Clients:** Use `WaitForChild` on dynamic streamed instances and `ModelStreamingMode.Atomic` on interactive hero rigs, pedestals, and gates.
- **Native Server Authority:** Enable Workspace Server Authority (`AuthorityMode`) paired with state/interval server validation (never 60Hz custom anti-cheat position loops) and `ByteNet` + `t` strict validation on every remote boundary.

## Law 11 — Direct-Style 2D Anime Card & Zero-Slowdown `24 FPS` Stop-Motion Craft
- **Direct Style Transfer & Diverse Framing:** Never inject generic AI style buzzwords (`"gouache"`, `"impasto"`, `"chiaroscuro"`, `"cel shaded generic"`) into `chatgpt-imagegen --mode edit --ref-image` prompts — transfer medium, brushwork, lighting, and simplified atmosphere directly from visually audited human art references (zero AI-generated Pinterest/stock pins, zero YouTube facecam/subtitle frames), and rotate camera angles across cards (`top-down`, `over-the-shoulder`, `side profile`, `Dutch-angle zoom`, `overhead diorama`, `close-up`).
- **2-Arm Canonical Anatomy & Mature Shonen Moderation:** Visually inspect every generated card and frame for strictly **2 arms / 2 hands**, exact canonical weapon silhouettes, zero graphic gore (restrained crimson/petal impact energy allowed so tonal punch never degrades into pastel), zero `"Rune"` terminology (`#155`), and **1 poster per store thumbnail asset** (`store/*.png`).
- **Chained `3 × (2x2)` 12-Frame @ `24 FPS` (`0.50s`) Stop-Motion & Zero-Slowdown AFK Combat:** Generate sequential 12-frame Cinematics & transparent `#00FF00` Stand Attacks as 3 chained `2x2` sheets (`ref_n-1` carried into `ref_n`) sliced at `24 FPS` (`0.50s`), played through a 3-slot concurrent non-blocking pool (`StandAttackPlayerKit.luau`) with `FX: FULL | FAST | OFF` auto-switching to `FAST` during `autoRematch` or `>=2x` speed so spectacle never delays AFK farming.
- **Obsidian Sanctum 90% Glass Over Blurred Orbital 3D Backdrop (`SanctumBackdropKit.luau` + `AnimeUiKit.luau`):** Keep `CharacterAutoLoads = false` (`LocalPlayer.Character == nil`) while mounting a lightweight client-only orbital scene + `Lighting.BlurEffect` behind `glassTransparency = 0.10` panels (`Dark` Obsidian Sanctum & Imperial Gold / `Light` Washi Parchment `#67`), avoiding persistent `CanvasGroup` targets, weak-key Instance tables, top-level `Vide.derive()`, multi-branch `Vide.show()`, and `AutomaticSize.X` on padded `TextLabel`s.
- **Close Tabs By Default:** NEVER pass `--keep-tab` to `chatgpt-imagegen` or leave automation tabs dangling in CDP (`127.0.0.1:9222`).
