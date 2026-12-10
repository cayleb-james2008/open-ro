---
name: anime-art-forge
description: Default high-craft anime art, single-reference style-locked Night+Day UI icon pipeline, Zero-Lazy-Icons & tiered upgrade escalation, 24 FPS chained 12-frame stop-motion, 1-poster-per-asset thumbnail, and Law 11 2D card pipeline for anime games in OpenRO. Enforce direct style transfer from verified human references, diverse camera angles, 2-arm canonical anatomy, mature shonen safety, and close-tabs-by-default.
---

# Anime Art Forge (OpenRO Built-In Default Pipeline)

Use this skill by default whenever building anime card games, Dark ACX Obsidian simulator icons/borders, store posters, 2D impact cinematics, or transparent stop-motion combat lunges.

The selected game preset takes precedence. For Untitled Anime Card Game and Anime Card Legends, every generated visual must attach a relevant Pinterest image and record its pin source. Untitled character cards use exactly one Pinterest character reference; Legends hero kits use its own 4x3 style lock.

## Non-Negotiable Rules

1. **Verified Human References First (Zero AI Art / Zero YouTube Facecam Frames / Zero Pinterest Roblox Slop)**
   - Curate human-illustrated anime art references (clean character art boards or official studio/wiki media). Prefer unique fan-art character direction over muddy ink-painterly AI looks.
   - Reject AI-generated reference pins (`midjourney`, `civitai`, `ai_slop`), duplicates, unvetted video captures with facecams/Subscribe buttons/subtitles, and **old Pinterest Roblox slop game screenshots/thumbnails** (never use them as UI or store references).
   - Author custom iconic weapon/accessory art for **Unit-Signature Relics** (never generic stat icons).
2. **Direct Style Transfer — Zero Generic AI Style Buzzwords**
   - Pass `--mode edit --ref-image <ref_path> --character-art` and explicitly instruct the generator to **copy the exact brushwork, linework, palette, lighting, and simplified atmosphere directly from the attached reference**.
   - NEVER inject generic style buzzwords (`"gouache"`, `"impasto"`, `"chiaroscuro"`, `"cel shaded generic"`) that fight or wash out the reference's real style.
3. **Reference likeness and project naming**
   - Preserve the requested subject's identity and visual details from the attached reference. Follow the target game's naming decisions and keep existing internal IDs.
   - Card and poster kinds must pass an explicit `--camera-angle`; the default framing is rejected for roster diversity.
4. **Zero-Lazy-Icons, Single Style-Lock Reference & Matched Day+Night Icon Sets**
   - **ONE Single Style-Lock Reference (Including Store & In-Game GamePass Icons):** Generate ALL UI icons across the entire game (HUD nav `hudTile`s, combat stats, currencies, skills, potions, upgrades, AND GamePass / Store Pass badges) from **ONE single `.acx` style-lock reference (`--ref-image`)** over **ChatGPT CDP `9222` (`Instant`, `power=0`, use `--keep-cloud` to preserve cloud files; never use `--keep-tab`)** in spaced pure `#000000` black sheets (`2x2`, `3x2`, `2x1`) using the **exact same `style-locked-icon-sheet` prompt template** (varying only each icon's specialized subject and accent palette, with zero text/numbers). Never generate GamePass icons in a separate glossy mobile-game style; archive any superseded store badges before compositing `512x512` ACX-obsidian Store Pass badges alongside `256x256` `gp_*` Night+Day UI icons.
   - **ZERO Lazy HUD Icon Reuse:** NEVER reuse HUD icons across potions, items, or upgrades.
     - Every potion MUST have its own distinct illustrated anime potion bottle/flask/decanter (`Luck I != Luck II != Luck III`, never a bare clover/coin/star).
     - Every upgrade MUST have its own unique icon AND visual evolution tiers (`T1 -> T2 -> T3`) that visibly escalate as players upgrade.
   - **Clean Pure-Black Slicing, Matched Day Twins & Headshots:**
     - Slice pure `#000000` sheets with `slice_style_locked_icon_grid()` (outer + enclosed pure-black flood-fill preserving dark ink outlines, un-premultiplied outer glow, alpha bleed, normalized `256x256` RGBA with `border_max_alpha = 0`).
     - Generate matched Day-mode twins for `#F4F7FB` light mode via `derive_day_icon()` (crisp `#141824` charcoal-ink contour + trimmed night bloom + sunlit cel recalibration, `border_max_alpha = 0`), wired live via `resolveThemedIcon`.
     - Extract `128x128` RGB unit avatars from full character cards via `extract_character_headshot()` (smart upper-center portrait crop + subtle clarity sharpen).
     - Audit every icon directory with `audit_icon_uniqueness()` (and `quality_gate::check_icon_uniqueness_report()`) checking SHA-256 uniqueness across potion/upgrade/skill icons and flagging reused HUD icon hashes.
5. **Mandatory Camera Angle Diversity**
   - Explicitly assign varied camera framing across character cards (`over-the-shoulder`, `top-down`, `side profile`, `Dutch-angle zoom`, `overhead diorama`, `close-up`, `low three-quarter`, etc.) — NEVER leave cards defaulting to identical upward low-angle shots.
6. **Strict 1-Poster-Per-Asset Store Thumbnails**
   - For Roblox store icons and thumbnails (`assets/store/*.png`), pass the layout poster ref via repeatable `--ref-image`, enforcing **ONE movie-poster layout per generated image**.
7. **Chained `3 × (2x2)` 12-Frame @ `24 FPS` (`0.50s`) Stop-Motion, Custom Sakuga Impact Frames & Zero-Slowdown Combat**
   - Generate 12-frame impact cinematics and `#00FF00` chroma-keyed transparent Stand Attacks using 3 sequential `2x2` sheets (`Sheet 1 -> ref 2 into Sheet 2 -> ref 2 into Sheet 3`) via `scripts/anime_art_forge.py --kind chained-12f-stand` / `chained-12f-cinematic`.
   - Slice all 12 frames (`f1..f12`) with edge-flood `#00FF00` removal + clean RGB alpha-bleed defringe, inspect contact sheets via `read_file`, and drive them through `StandAttackPlayerKit.luau` (3-slot concurrent non-blocking pool at `24 FPS`) with `FX: FULL | FAST | OFF` auto-switching to `FAST` during `autoRematch` or `>=2x` speed so AFK farming sees `0.00ms` slowdown.
   - **Ban Sloppy Generic Speed Lines -> Standardize Custom Sakuga Impact Frame Animations:** NEVER ship generic spinning `fx_speedlines` / uniform radial speed-line wheel overlays (`CinematicSpeedlines`). Instead, forge **4–6 bespoke `16:9` Anime Sakuga Impact Frames** (`fx_impact_f1..f6`) over ChatGPT CDP `9222` (`Instant`, `power=0`, `--keep-cloud`, zero characters/text): stark high-contrast black-and-white ink fracture, inverted whiteout calligraphy shockwave, jagged ink burst, domain shatter, expanding blast ring, and clearing embers, played at `~45ms/frame` synced with `HitStop` + `StageShake`.
8. **Anatomy, Canonical Weapons & Roblox Moderation QA Gate**
   - Visually inspect every single card, poster, icon Night+Day contact sheet, and animation contact sheet (`read_file`) before staging: strictly **2 arms / 2 hands** per character (no extra limbs), exact canonical weapons, zero `"Rune"` terminology (`#155`), mature shonen action (`zero graphic gore/entrails/skulls`, while permitting restrained crimson/petal energy so art never turns cartoonishly pastel).
9. **Close automation tabs and preserve cloud data**
   - Pass `--keep-cloud` to prevent the image tool from emptying cloud trash. Do not pass `--keep-tab`; preserve pre-existing user tabs and close automation tabs after generation.

## Default OpenRO Templates & CLI Tooling

- **Forge CLI:** `python3 scripts/anime_art_forge.py --project-root <game project> --kind <card|store-poster|card-border|icon-sheet|style-locked-icon-sheet|chained-12f-cinematic|chained-12f-stand> --ref-image <path> --camera-angle "<angle>" --subject "<prompt>" --out <out_path> [--dry-run --json]`
  - `--project-root` is required for a real generation: the output may not leave that project, and a path inside another project (its own `.openro/project.json`) is refused. Each generation is logged to `.openro/art-manifest.json` with its sha256.
  - `--mode record-review --reviewer <name> --verdict pass|fail|override --content-safety pass|fail|pending --out <art file>` records a full-size review locked to the file's sha256 in `.openro/art-reviews/`.
  - `--mode check-review --out <art file>` refuses any file without a passing full-size review and content-safety pass for its exact sha256 (an override is never a pass).
  - `--mode record-derived --source-art <existing source> --out <derived file> --project-root <game>` carries a recorded Pinterest image and its hash to a local crop or sprite slice. This is provenance, not approval; review the exact derived file separately and record notes comparing it to the reference.
  - If Open-Ro's native `art_generate` made the source, first use `--mode import-openro --out <source> --project-root <game>` to import its matching `.meta.json` receipt and attached Pinterest reference. This records provenance only; review is still separate.
- **Forge & Icon Studio Python Helpers (`scripts/anime_art_forge.py` & `src/bin/ui_icon_studio.py`):**
  - `slice_style_locked_icon_grid()` — dynamic pure-black gutter split + outer/enclosed flood-fill preserving dark ink outlines (`border_max_alpha = 0`)
  - `derive_day_icon()` — matched `#F4F7FB` Day-mode twin with `#141824` charcoal contour & trimmed night bloom
  - `extract_character_headshot()` — smart upper-center portrait crop -> crisp `128x128` avatar
  - `audit_icon_uniqueness()` — SHA-256 anti-lazy-icon validator across potion/upgrade/skill/HUD icons
- **Luau Kits (`src/templates/`):**
  - `AnimeUiKit.luau` (Dark ACX Obsidian default `#0B0C11` matte windows, `10px` radius, `lipPx = 0`, `1.5px` `#2D3240` borders, floating `hudTile` nav buttons, Settings-only Light/Dark `#67` with `ResolveThemedIcon`, `glassTransparency = 0.10`, Mandatory Layout-Twist support)
  - `SanctumBackdropKit.luau` (Client-only `Workspace.SanctumBackdrop` + `Lighting.BlurEffect` + orbital camera, `CharacterAutoLoads = false`)
  - `SkillTreeKit.luau` (Per-Unit multi-topology constellation trees + Base Player Skill Tree + custom skill icons & character headshots)
  - `StandAttackPlayerKit.luau` (3-slot concurrent `24 FPS` non-blocking Stand Attack overlay + `FX: FULL | FAST | OFF`)
  - `CinematicCutInKit.luau` (Transient `24 FPS` 12-frame impact cut-in player with collision-free title banner)
