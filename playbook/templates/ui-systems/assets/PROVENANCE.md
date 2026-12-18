# UI Systems Asset Provenance

All raster UI flourishes and icons in `assets/` are image-generated PNGs (zero SVG / Pillow-drawn icons).
Content-safety check (2026-12-17): visually inspected every PNG on a checkerboard and inside rendered previews — generic original game icons, original boxy creatures/avatar, blank header ribbon with zero baked text, zero third-party IP, zero watermarks.

## UI Flourishes (`assets/ui/`)

| File | Size | Origin | Prompt / Processing | Date |
|---|---|---|---|---|
| `header_ribbon.png` | 1280×268 RGBA | Gemini Agent (`nb_batch.sh`, transparent PNG) | Wide blank top-left slanted game menu header ribbon matching Anime Reborn refs `22_merchant_shop_npc.jpg` & `10_items_inventory.jpg`; neutral light greyscale body (`#E6E6E6` → `#A0A0A0`) with diagonal sheen so `ImageColor3` multiply tints it per page; trimmed at alpha>16, scaled to 1280w, converted to luma greyscale. Text-safe box: `x=10%..78%`, `y=40%..88%`. | 2026-12-17 |
| `header_ribbon_rim.png` | 1280×268 RGBA | Derived from `header_ribbon.png` raw | Pure-white untinted overlay (top-left four-point sparkle, bright top rim, bottom corner accents) extracted from near-white low-saturation pixels of the same generated ribbon on the identical 1280×268 canvas. | 2026-12-17 |
| `close_badge.png` | 256×256 RGBA | Gemini Agent (`nb_batch.sh`, transparent PNG) | Red glossy 45°-rotated diamond menu close button with thick white rim, dark outline, and bold rounded white X; ref `22_merchant_shop_npc.jpg` crop; trimmed and centered square. | 2026-12-17 |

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
