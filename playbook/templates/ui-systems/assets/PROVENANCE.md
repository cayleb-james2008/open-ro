---
type: reference
status: active
updated: 2026-12-17
---

# UI Systems Asset Provenance

All raster UI flourishes and icons in `assets/` are image-generated PNGs (zero SVG / Pillow-drawn icons).
Content-safety check (2026-12-17): visually inspected every PNG on a checkerboard and inside rendered previews — 5 distinct blank top-left header plaques (zero baked text), 5 distinct close badges, generic original game icons, original boxy creatures/avatar, zero third-party IP, zero watermarks.

## UI Flourishes (`assets/ui/`)

Generated via Gemini Agent (`nb_batch.sh --chunk 5 --mode inline`, `transparent: true`, `focus_ok: true`, 2026-12-17; fallback from `chatgpt-imagegen` exit `4` `MODEL_ROUTE_REQUIRED` selector drift on `chatgpt.com/images/`). Each of `T1..T5` owns its own unique silhouette, texture, and close emblem — zero greyscale tinting of one shared ribbon.

| File | Size | SHA-256 (prefix) | Style & Prompt Summary | Date |
|---|---|---|---|---|
| `t1_header_plaque.png` | 1024×216 RGBA | `3438c11c265d69a1` | **T1 Tactical Sniper Crest (Snipe For Packs):** dark brushed gunmetal armor plate, 45° chamfered tactical corner brackets, glowing amber-gold inner rim, corner rivets, left crosshair emblem, tapered metallic fins, blank interior. | 2026-12-17 |
| `t1_close_badge.png` | 256×256 RGBA | `7521e02cda6539a2` | **T1 Tactical Close Emblem:** beveled gunmetal & crimson-amber chamfered diamond close badge with corner bolts and bold white X. | 2026-12-17 |
| `t2_header_plaque.png` | 1024×235 RGBA | `6c55ca5e4de8a9fe` | **T2 Imperial Forge Crest (Untitled Anime Card Game):** obsidian-crimson imperial shrine crest plaque with sweeping gilded gold wing tips, notched temple peak, engraved filigree corners, blank interior. | 2026-12-17 |
| `t2_close_badge.png` | 256×256 RGBA | `c498175c8c0337d5` | **T2 Imperial Close Shield:** octagonal gilded crimson royal shield badge with sculpted gold border and bold white X. | 2026-12-17 |
| `t3_header_plaque.png` | 1024×237 RGBA | `eaf6b3021159e357` | **T3 Cyber Holo Bracket (Sci-Fi / Neon):** asymmetric angled holographic cyan & violet sci-fi HUD frame bracket with glowing circuit traces and notched tech corners, blank deep navy interior. | 2026-12-17 |
| `t3_close_badge.png` | 256×256 RGBA | `d5051bc68ccf07e0` | **T3 Cyber Close Module:** hexagonal electric-cyan & neon crimson-magenta futuristic close badge with bold geometric white X. | 2026-12-17 |
| `t4_header_plaque.png` | 1024×254 RGBA | `e0689924f3a33e85` | **T4 Arcade Cel Tag (Vibrant Anime Pop):** thick black comic-ink cel-shaded coral-pink pill tag with cobalt/gold rim, bubble specular gloss, yellow 4-point starburst badge on left, blank interior. | 2026-12-17 |
| `t4_close_badge.png` | 256×256 RGBA | `48f78d65e293baaf` | **T4 Arcade Close Button:** chunky circular cel-shaded starburst coral-red close button with thick comic outline and white X. | 2026-12-17 |
| `t5_header_plaque.png` | 1024×220 RGBA | `0e090b5603d10e53` | **T5 Arcane Relic Banner (Fantasy / Dungeon RPG):** carved dark emerald-slate stone plate with antique bronze riveted corner brackets and faceted glowing emerald gem cap on left, blank interior. | 2026-12-17 |
| `t5_close_badge.png` | 256×256 RGBA | `9d6712fc80d503ab` | **T5 Arcane Close Seal:** circular antique-gold riveted relic medallion with emerald rim accents, faceted ruby core, and bold white X. | 2026-12-17 |

## Icons (`assets/icons/`)

### Reused from Open-Ro (`games/creature-heist/art/`)

| File | Size | Source Path | Notes |
|---|---|---|---|
| `coin.png` | 256×256 | `games/creature-heist/art/icons/Coin.png` | Trimmed, centered square |
| `ticket.png` | 256×256 | `games/creature-heist/art/icons/Codes.png` | Trimmed, centered square |
| `lock.png` | 256×256 | `games/creature-heist/art/icons/Lock.png` | Trimmed, centered square |
| `trophy.png` | 256×256 | `games/creature-heist/art/icons/Trophy.png` | Trimmed, centered square |
| `item.png` | 512×512 | `games/creature-heist/art/relics/cut/MatIconCore.png` | Trimmed, centered square |
| `pack_1.png` | 512×512 | `games/creature-heist/art/packs/legend.png` | Trimmed, centered square |
| `pack_2.png` | 512×512 | `games/creature-heist/art/packs/storm.png` | Trimmed, centered square |
| `pack_3.png` | 512×512 | `games/creature-heist/art/packs/raid.png` | Trimmed, centered square |
| `unit_1.png` | 512×512 | `games/creature-heist/art/original-cards/coalmole.png` | Background removed (`rembg isnet-general-use`), trimmed, centered square |
| `unit_2.png` | 512×512 | `games/creature-heist/art/original-cards/deckswabbie.png` | Background removed (`rembg isnet-general-use`), trimmed, centered square |
| `creature_1.png` | 512×512 | `games/creature-heist/art/original-cards/ashowl.png` | Background removed (`rembg isnet-general-use`), trimmed, centered square |
| `creature_2.png` | 512×512 | `games/creature-heist/art/original-cards/bytefrog.png` | Background removed (`rembg isnet-general-use`), trimmed, centered square |
| `boss_1.png` | 512×512 | `games/creature-heist/art/original-cards/crabboss.png` | Background removed (`rembg isnet-general-use`), trimmed, centered square |
| `boss_2.png` | 256×256 | `games/creature-heist/art/icons/Raid.png` | Trimmed, centered square |

### Generated via Gemini Agent (`nb_batch.sh`, `transparent: true`, 2026-12-17)

Style refs attached to icon batch: `games/creature-heist/art/icons/{Coin,Trophy,Lock,Codes}.png` + `10_items_inventory.jpg` item-grid crop. All generated at 1024×1024 RGBA with native alpha, trimmed at alpha>16, centered square at 512×512.

| File | Size | Subject Prompt Summary |
|---|---|---|
| `gem.png` | 512×512 | Brilliant-cut faceted crimson ruby gemstone with pink facet highlights |
| `crystal.png` | 512×512 | Tall pointed hexagonal violet crystal shard with lavender facets |
| `star.png` | 512×512 | Chunky five-pointed faceted sapphire-blue crystal star |
| `potion.png` | 512×512 | Round-bottomed glass potion flask with cork stopper and glowing emerald liquid |
| `key.png` | 512×512 | Ornate golden key with blue gem in bow, angled diagonally |
| `scroll.png` | 512×512 | Rolled parchment quest scroll with red ribbon and gold wax seal |
| `goldbar.png` | 512×512 | Stack of three shiny yellow-gold ingots |
| `card.png` | 512×512 | Upright tilted collectible card, ornate gold border, glowing purple star back |
| `chest.png` | 512×512 | Wooden treasure chest with gold bands, slightly open with golden glow and coins |
| `currency.png` | 512×512 | Small heap of sparkling cyan-blue cut diamonds |
| `avatar.png` | 512×512 | Friendly Roblox-style blocky R6 shopkeeper bust (green apron, white shirt, smiling yellow head, brown hair) |
