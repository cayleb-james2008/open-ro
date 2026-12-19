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
| `t1_hex_node.png` | 222×256 RGBA | `0876a91229e2bcb8` | **T1 Tactical Hexagon Socket (6-sided, tight-cropped):** brushed gunmetal steel hexagon bezel, glowing amber inner rim, 6 vertex rivets, blank recessed well. | 2026-12-17 |
| `t2_hex_node.png` | 219×256 RGBA | `43ef7f30708eccea` | **T2 Imperial Hexagon Socket (6-sided, tight-cropped):** sculpted antique-gold filigree hexagon bezel with crimson inner trim, blank recessed well. | 2026-12-17 |
| `t2_pentagon_node.png` | 256×244 RGBA | `07fecfb03796a750` | **T2 Imperial Pentagon Socket (5-sided, tight-cropped):** sculpted antique-gold filigree 5-sided pentagon bezel with crimson rim, blank recessed well. | 2026-12-17 |
| `t3_hex_node.png` | 222×256 RGBA | `b28d84792e073bfa` | **T3 Cyber Hexagon Socket (6-sided, tight-cropped):** chamfered midnight-navy holographic hex cell with electric cyan/violet border, blank center. | 2026-12-17 |
| `t4_hex_node.png` | 223×256 RGBA | `559e54b85848adfa` | **T4 Arcade Hexagon Socket (6-sided, tight-cropped):** chunky cel-shaded coral/cobalt comic-ink hexagon tile, blank dark indigo well. | 2026-12-17 |
| `t4_pentagon_node.png` | 256×244 RGBA | `b85deb1a5b9f30b6` | **T4 Arcade Pentagon Socket (5-sided, tight-cropped):** chunky cel-shaded coral/cobalt comic-ink 5-sided pentagon tile, blank dark indigo well. | 2026-12-17 |
| `t5_hex_node.png` | 222×256 RGBA | `f5b5d36d38187a49` | **T5 Arcane Hexagon Socket (6-sided, tight-cropped):** carved dark emerald-slate stone hexagon clamped by bronze brackets + emerald vertex gems, blank center. | 2026-12-17 |
| `t5_octagon_node.png` | 256×256 RGBA | `4af0722b1c8de097` | **T5 Arcane Octagon Socket (8-sided, tight-cropped):** carved dark emerald-slate stone 8-sided octagon clamped by bronze brackets + emerald gems, blank center. | 2026-12-17 |
| `stud_button_tile.png` | 64×64 RGBA | `5b92b44b57774f14` | **Shared 6-layer button embossed square-stud tile:** procedural PIL seamless pure-white RGB + embossed hollow-square alpha mask (`50%` pitch ratio, strictly transparent 3px border). Approved HarmonyGames (`Group 346985076`) `rbxassetid://93340976804262`. | 2026-12-18 |
| `bar_track_stripes.png` | 64×64 RGBA | `e031d41b5c6437a1` | **Shared progress-bar diagonal well stripes:** procedural PIL seamless 45° pure-white alpha stripes (`32px` period, wraps cleanly at `64px`). Approved HarmonyGames (`Group 346985076`) `rbxassetid://84455680842273`. | 2026-12-18 |
| `bar_fill_diamond.png` | 64×64 RGBA | `20caec9eb1fe43d6` | **Shared progress-bar quilted diamond fill:** procedural PIL seamless diagonal diamond crosshatch + soft facet alpha mask (`32px` period). Approved HarmonyGames (`Group 346985076`) `rbxassetid://77999204458491`. | 2026-12-18 |
| `bar_gem_xp.png` | 256×256 RGBA | `b361cf5d469e866d` | **Bar breakout gem (XP, baked lettering):** image-generated tilted cyan-blue crystal w/ baked white/navy-outlined `XP` + black outer border, chroma-cut (`#FF00FF`) + despilled. Approved HarmonyGames (`Group 346985076`) `rbxassetid://117648173481922`. | 2026-12-18 |
| `bar_gem_lv.png` | 256×256 RGBA | `7528a6932d3f6712` | **Bar breakout gem (LV, baked lettering):** image-generated gold beveled hexagonal crest w/ baked white/black-outlined `LV` + black outer border, chroma-cut (`#FF00FF`) + despilled. Approved HarmonyGames (`Group 346985076`) `rbxassetid://132883311582347`. | 2026-12-18 |
| `bar_gem_range.png` | 256×256 RGBA | `122984b97343cdf5` | **Bar breakout gem (Range/Crosshair):** image-generated crimson crosshair ring w/ black outline, chroma-cut (`#FF00FF`) incl. interior ring cutouts, zero baked text. Approved HarmonyGames (`Group 346985076`) `rbxassetid://82172833858168`. | 2026-12-18 |
| `bar_gem_boss.png` | 256×256 RGBA | `dfa3265d5cd27121` | **Bar breakout gem (BP Crown, baked lettering):** image-generated violet faceted crown shield w/ baked white/black-outlined `BP` + black outer border, chroma-cut (`#00FF00`) + despilled. Approved HarmonyGames (`Group 346985076`) `rbxassetid://120268514469504`. | 2026-12-18 |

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

### Bespoke Skill Tree Icons (`nb_batch.sh --mode inline`, `transparent: true`, 2026-12-17)

14 unique borderless transparent skill icons so zero skill tree buttons ever repeat an icon inside the same tree (`verify_templates.luau` enforced):

| File | Size | SHA-256 (prefix) | Subject Prompt Summary |
|---|---|---|---|
| `skill_sword_strike.png` | 256×256 | `30d47ea180a39048` | Fiery orange-gold crossed greatsword slash with impact sparks |
| `skill_crit_eye.png` | 256×256 | `15f634a9c685182d` | Glowing crimson-gold targeting reticle eye emblem |
| `skill_lightning_bolt.png` | 256×256 | `db81371ad5b11e2b` | Twin jagged electric cyan-yellow lightning bolts |
| `skill_flame_burst.png` | 256×256 | `2e7d4c943a1a88f5` | Blazing phoenix-orange fireball meteor trailing flame wisps |
| `skill_shield_aegis.png` | 256×256 | `a6e5d71682b426b3` | Ornate sapphire-blue and gold winged guardian kite shield |
| `skill_boots_haste.png` | 256×256 | `7ec0ac08a97d9508` | Winged azure-cyan speed boot with golden heel wing |
| `skill_clover_luck.png` | 256×256 | `599db95d98f35bfe` | Glowing emerald four-leaf lucky clover with gold sparkles |
| `skill_magnet_coins.png` | 256×256 | `a22ccd383b6cab7e` | Glossy red/silver horseshoe magnet attracting sparkling gold coins |
| `skill_crown_mastery.png` | 256×256 | `42d192d82f9607f8` | Royal golden sovereign crown inlaid with ruby and sapphire jewels |
| `skill_hourglass_cd.png` | 256×256 | `256f595de4621a4c` | Ornate golden brass hourglass filled with cyan-violet time sand |
| `skill_heart_vitality.png` | 256×256 | `8a6fcc4bebd26123` | Faceted ruby crystal heart with golden side armor wings |
| `skill_vortex_ult.png` | 256×256 | `2a4a34f4375ff790` | Swirling neon magenta-violet cosmic energy vortex orb |
| `skill_chest_loot.png` | 256×256 | `040bcc46653f1bd4` | Overflowing purple-and-gold mythic loot pouch bursting with gems |
| `skill_crystal_focus.png` | 256×256 | `bb3b68f512697580` | Floating glowing arcane diamond prism inside a golden rune ring |
