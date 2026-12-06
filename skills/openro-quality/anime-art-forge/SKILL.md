---
name: anime-art-forge
description: Default high-craft anime art, 24 FPS chained 12-frame stop-motion, 1-poster-per-asset R6 thumbnail, and Law 11 2D card pipeline for anime games in OpenRO. Enforce direct style transfer from verified human references, diverse camera angles, 2-arm canonical anatomy, mature shonen safety, and close-tabs-by-default.
---

# Anime Art Forge (OpenRO Built-In Default Pipeline)

Use this skill by default whenever building anime card games, anime simulator icons/borders, store posters, 2D impact cinematics, or transparent stop-motion combat lunges.

## Non-Negotiable Rules

1. **Verified Human References First (Zero AI Art / Zero YouTube Facecam Frames)**
   - Curate human-illustrated anime art references (clean Pinterest boards or official studio/wiki media).
   - Reject AI-generated reference pins (`midjourney`, `civitai`, `ai_slop`), duplicates, and unvetted video captures with facecams, Subscribe buttons, or subtitles.
2. **Direct Style Transfer — Zero Generic AI Style Buzzwords**
   - Pass `--mode edit --ref-image <ref_path> --character-art` and explicitly instruct the generator to **copy the exact brushwork, linework, palette, lighting, and simplified atmosphere directly from the attached reference**.
   - NEVER inject generic style buzzwords (`"gouache"`, `"impasto"`, `"chiaroscuro"`, `"cel shaded generic"`) that fight or wash out the reference's real style.
3. **Real Anime IP by Default, Renamed In-Game (owner decision, 2026-12-05: "generating real anime IPs by default, but making sure that it's using different names or different titles"):**
   - OpenRO's art guidance defaults to real anime IP subjects; `scripts/anime_art_forge.py` accepts and preserves them. Use verified human character references (official studio/wiki media or clean Pinterest boards), never AI-generated pins. Direct style transfer preserves the real likeness.
   - Every generated prompt carries an explicit `copy the exact likeness from the verified human reference ... under a new in-game name and title that differ from the source franchise` clause plus neutral camera language and zero baked text/borders. Rename on the game side (display names, titles, IDs), not in the art. Card and poster kinds must pass an explicit `--camera-angle`; the default framing is rejected for roster diversity.
4. **Mandatory Camera Angle Diversity**
   - Explicitly assign varied camera framing across character cards (`over-the-shoulder`, `top-down`, `side profile`, `Dutch-angle zoom`, `overhead diorama`, `close-up`, `low three-quarter`, etc.) — NEVER leave cards defaulting to identical upward low-angle shots.
5. **Strict 1-Poster-Per-Asset Store Thumbnails**
   - For Roblox store icons and thumbnails (`assets/store/*.png`), pass the layout poster ref AND canonical `r6_base_mannequin_ref.png` via repeatable `--ref-image`, enforcing **ONE movie-poster layout per generated image** with R6 blocky character proportions.
6. **Chained `3 × (2x2)` 12-Frame @ `24 FPS` (`0.50s`) Stop-Motion & Zero-Slowdown Combat**
   - Generate 12-frame impact cinematics and `#00FF00` chroma-keyed transparent Stand Attacks using 3 sequential `2x2` sheets (`Sheet 1 -> ref 2 into Sheet 2 -> ref 2 into Sheet 3`) via `scripts/anime_art_forge.py --kind chained-12f-stand` / `chained-12f-cinematic`.
   - Slice all 12 frames (`f1..f12`) with edge-flood `#00FF00` removal + clean RGB alpha-bleed defringe, inspect contact sheets via `read_file`, and drive them through `StandAttackPlayerKit.luau` (3-slot concurrent non-blocking pool at `24 FPS`) with `FX: FULL | FAST | OFF` auto-switching to `FAST` during `autoRematch` or `>=2x` speed so AFK farming sees `0.00ms` slowdown.
7. **Anatomy, Canonical Weapons & Roblox Moderation QA Gate**
   - Visually inspect every single card, poster, and animation contact sheet (`read_file`) before staging: strictly **2 arms / 2 hands** per character (no extra limbs), exact canonical weapons, zero `"Rune"` terminology (`#155`), mature shonen action (`zero graphic gore/entrails/skulls`, while permitting restrained crimson/petal energy so art never turns cartoonishly pastel).
8. **Close Tabs By Default (`NEVER --keep-tab`)**
   - NEVER pass `--keep-tab` to `chatgpt-imagegen` or leave automation tabs open on `127.0.0.1:9222`; preserve pre-existing user tabs and close any automation tab immediately after generation.

## Default OpenRO Templates & CLI Tooling

- **Forge CLI:** `python3 scripts/anime_art_forge.py --kind <card|store-poster|card-border|icon-sheet|chained-12f-cinematic|chained-12f-stand> --ref-image <path> --camera-angle "<angle>" --subject "<prompt>" --out <out_path> [--dry-run --json]`
- **Luau Kits (`src/templates/`):**
  - `AnimeUiKit.luau` (Obsidian Sanctum & Imperial Gold + Washi Parchment `#67`, `glassTransparency = 0.10`, `CornerFiligree`, `CursedEvent`/`Keystone` borders)
  - `SanctumBackdropKit.luau` (Client-only `Workspace.SanctumBackdrop` + `Lighting.BlurEffect` + orbital camera, `CharacterAutoLoads = false`)
  - `SkillTreeKit.luau` (Per-Unit 10-node + Base Player 17-node Skill Trees + combat aura evolution flags)
  - `StandAttackPlayerKit.luau` (3-slot concurrent `24 FPS` non-blocking Stand Attack overlay + `FX: FULL | FAST | OFF`)
  - `CinematicCutInKit.luau` (Transient `24 FPS` 12-frame impact cut-in player)
