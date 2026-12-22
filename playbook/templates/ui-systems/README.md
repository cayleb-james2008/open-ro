---
type: reference
status: active
updated: 2026-12-17
---

# Open-Ro UI Template System (`5 Showcase Styles` × `5 Non-Mirrored Layouts` × `17 Pages`)

Grounded in the **Open-Ro Default Anime Reborn UI Principles** ([29-Screen Reference Pack](../../references/ui-bar-anime-reborn/INDEX.md) · [13 UI Taste & Presets](../../workflows/13-ui-taste-and-presets.md)), delivering **5 non-mirrored structural layout skeletons (`L1..L5`)** per page and **5 showcase visual styles (`T1..T5`)** (`25` combinations per page, `425` verified builds across `17` pages including connected polygonal **`SkillTreePage.luau`**).

## Walk-up prompt (`PromptView.luau`)
A drop-in replacement for Roblox's ProximityPrompt look: `require(path.to.PromptView).start()` from a LocalScript. Every prompt shows its ObjectText as floating outlined words over one black-edged button with its ActionText and a white key cap (E, the pad button, or nothing on touch); a held prompt says HOLD and darkens the button as it is held; a computer screen gets a quarter-bigger button. `PromptView.COLORS` picks a colour per prompt name (green, red, purple, yellow) and `PromptView.PLATES` takes glossy 9-slice button art; with none it is drawn. See [13 UI Taste](../../workflows/13-ui-taste-and-presets.md) rule 17.

## Per-Game Visual Identity Mandate (`owner, 2026-12-17`)
> *"I don't want those styles to stay the same for every single thing we do... different top-left graphics generated for different games... buttons are made differently... still have the same principles that Anime Reborn had with all of its UI. Words — the words are the most important part."*

- **`L1..L5` + `verify_templates` rules = reusable structural & copy standards.**
- **`T1..T5` = showcase starter presets ONLY, never fixed templates copied verbatim onto future games.**
- **Every new game built with Open-Ro MUST:**
  1. Image-generate its **own unique transparent PNG top-left header plaque & top-right close badge** (`titleSafeRect` pixel-calibrated so panel title words center cleanly with zero emblem overlap) plus bespoke item/currency icons (zero SVG/code-drawn art).
  2. Vary its **button construction (`buttonStyle`)** — silhouette, outer rim, bevel lip, accent laser/rivets/comic-shadow treatment, and typography weight — so each game's controls feel handcrafted for that genre rather than cloned chrome.
  3. Preserve **Anime Reborn word clarity & hierarchy** (`1–2` word plaque nouns, `1`-word tabs, 3-beat card copy `Title -> Subline -> Verb/Cost CTA`, comma-formatted numerals, bold outlined numerals/CTAs, zero text walls or truncated tags), `>= 10px` button gaps, `>= 85%` full-band container fill, and dark obsidian anchor restraint.
  4. Build skill trees as **edge-to-edge flush-connected polygonal buttons with zero spacing gaps** (`5`-sided pentagons, `6`-sided hexagons, `8`-sided octagons matched to tree branches via tight-cropped image-generated transparent polygon sockets + lit seam glow behind kissing joints) with a **unique custom image-generated icon on every single skill tree button** (zero duplicate icons and flush edge contact enforced by `verify_templates.luau`).

## Initial Showcase Mapping (`owner, 2026-12-17`)
- **Snipe For Packs (`T1_TacticalSniperCrest` + `L1`):** Custom gunmetal & amber tactical crosshair top-left plaque, beveled diamond close badge, `tactical_chamfer` matte notched buttons, tactical corner rails, and `L1` layouts.
- **Untitled Anime Card Game (`T2_ImperialForgeCrest` + `L2`):** Custom gilded gold & crimson shrine-wing header plaque, octagonal shield close badge, `imperial_double_rim` gold-framed buttons, forged filigree backdrop, and non-mirrored `L2` layouts.
- **Future Open-Ro games:** Reuse `L1..L5` structural anatomy (or remix cleanly without mirroring), and generate fresh plaque/close/icon art + fresh `buttonStyle` construction for every new title.

## 5 Showcase Visual Styles (`themes/T1..T5*.luau`)
Every showcase style owns its **own unique image-generated top-left header plaque, unique image-generated close badge, unique `buttonStyle` construction, unique native backdrop pattern, unique shell frame trim, corner silhouette, bevel depth, stroke weight, gradient angle, and palette** — never color swaps on one frame or uniform button chrome:

| Style | File | Top-Left Plaque & Close Badge | Button Style & Trim | Geometry & Feel |
|---|---|---|---|---|
| **T1** | `T1_TacticalSniperCrest.luau` | `t1_header_plaque.png` (gunmetal tactical crosshair bracket) + `t1_close_badge.png` (beveled diamond) | `tactical_chamfer` matte notched buttons · amber `bokeh` + `tactical_rails` | Sharp `8px`/`6px` corners, `4px` bevel, vertical glossy buttons |
| **T2** | `T2_ImperialForgeCrest.luau` | `t2_header_plaque.png` (gilded gold wing shrine crest) + `t2_close_badge.png` (octagonal shield) | `imperial_double_rim` inner gold frame · `forged_filigree` + `double_gold_inset` | Ornate `12px`/`10px` corners, `5px` bevel, angled `78°` forged buttons |
| **T3** | `T3_CyberHoloBracket.luau` | `t3_header_plaque.png` (cyan/violet holographic HUD bracket) + `t3_close_badge.png` (hex neon module) | `cyber_slice` dark translucent + top laser bar & side brackets · `cyber_grid` + `holo_brackets` | Crisp `4px` tech corners, `2px` sleek bevel, `0°` cyber gradient |
| **T4** | `T4_ArcadeCelTag.luau` | `t4_header_plaque.png` (cel-shaded coral starburst pill tag) + `t4_close_badge.png` (comic starburst circle) | `cel_comic_pill` `2.8px` ink border + offset drop shadow & crisp gloss · `comic_halftone` + `cel_ink_frame` | Chunky `18px`/`16px` pill corners, heavy ink strokes, `6px` bevel |
| **T5** | `T5_ArcaneRelicBanner.luau` | `t5_header_plaque.png` (carved emerald-slate riveted plate + gem cap) + `t5_close_badge.png` (ruby relic seal) | `arcane_rivet_plate` stone bevel + brass corner studs · `stone_vignette` + `arcane_rivets` | Carved `14px`/`8px` stone corners, `5px` bevel, `105°` rune buttons |

## 5 Non-Mirrored Structural Layouts Per Page (`LayoutCatalog.luau`)
Every page builder accepts `(parent, theme, data?, callbacks?, layoutId?)`. The verifier mathematically enforces both labeled 1-IoU distinctness AND **unlabeled horizontal-mirror distance `>= 0.28`** across every pair `(Li, Lj)` on all 16 pages so no two layouts are left/right mirror copies:

| Page | `L1` (Snipe For Packs) | `L2` (UACG) | `L3` | `L4` | `L5` |
|---|---|---|---|---|---|
| **`MerchantShopPage.luau`** | `L1_ClassicNpcRight` | `L2_HeroShowcaseLeft` | `L3_SplitMarketDrawer` | `L4_FeaturedCarouselShelf` | `L5_BoutiqueCounter` |
| **`EvolvePage.luau`** *(Craft / Evolve)* | `L1_TriStageRibbon` | `L2_RecipeTreeSplit` | `L3_RadialCatalystAltar` | `L4_DualDeckCompare` | `L5_WorkshopBlueprint` |
| **`SellPage.luau`** *(Sell Area)* | `L1_LeftShowcaseRightGrid` | `L2_TopSpotlightSplit` | `L3_TopEquipDockGrid` | `L4_CompactCatalogSellBar` | `L5_DualCompareVault` |
| **`UnitsBinderPage.luau`** | `L1_LeftShowcaseRightGrid` | `L2_TopSpotlightSplit` | `L3_TopEquipDockGrid` | `L4_CompactCatalogSellBar` | `L5_DualCompareVault` |
| **`ItemsPage.luau`** | `L1_LeftShowcaseRightGrid` | `L2_TopSpotlightSplit` | `L3_TopEquipDockGrid` | `L4_CompactCatalogSellBar` | `L5_DualCompareVault` |
| **`IndexPage.luau`** | `L1_RaritySidebarGrid` | `L2_TopFilterDetailSplit` | `L3_TopTabsCompletion` | `L4_SpotlightShelf` | `L5_ThreeColumnCodex` |
| **`UpgradesPage.luau`** | `L1_RowsTrainerRight` | `L2_TabbedCardsFooterTrainer` | `L3_HexSkillTree` | `L4_FocusedInspectorSplit` | `L5_CompactStatBoard` |
| **`SkillTreePage.luau`** *(Polygonal Web)* | `L1_RadialHoneycombInspector` | `L2_TopBranchesHexBoard` | `L3_LeftTabsHexCanvas` | `L4_DualWingHexKeystone` | `L5_TieredHexProgression` |
| **`RebirthPage.luau`** | `L1_ChecklistConfirm` | `L2_TopHeroSplitLadder` | `L3_CenterEmblem` | `L4_TopLadderStrip` | `L5_KeepResetCompare` |
| **`QuestsPage.luau`** | `L1_TabsMasterDetail` | `L2_TopSpotlightQueue` | `L3_VerticalTabsRail` | `L4_DailyBoardCards` | `L5_MilestoneTrack` |
| **`CodesPage.luau`** | `L1_RibbonRewardsInput` | `L2_SideRewardsRail` | `L3_HistoryLedger` | `L4_TicketCenter` | `L5_BannerStrip` |
| **`BannerPage.luau`** | `L1_DealRailsCenterStage` | `L2_ShowcaseLeftOddsRight` | `L3_TopTabsWideStage` | `L4_VerticalBannerTabs` | `L5_PityTrackHero` |
| **`RerollPage.luau`** | `L1_DealRailStageIndex` | `L2_StageLeftStatsRight` | `L3_TopUnitBottomIndex` | `L4_CompareStoredActive` | `L5_StatsRankBoard` |
| **`BattlePassPage.luau`** | `L1_HeroLeftTrackRight` | `L2_TopHeroSplitTrack` | `L3_DualTrackShowcase` | `L4_VerticalLadder` | `L5_ChapterCards` |
| **`ProfilePage.luau`** | `L1_BannerTopStatsGrid` | `L2_AvatarCardLeft` | `L3_CenteredAvatarPodium` | `L4_TrophyWall` | `L5_StatsDashboard` |
| **`ModesSelectorPage.luau`** | `L1_ActsBossRight` | `L2_TopBossBannerStages` | `L3_TowerPlaque` | `L4_ScheduleCards` | `L5_WorldMapNodes` |
| **`WikiGuidePage.luau`** | `L1_TreeNavMasterDetail` | `L2_TopNavSplitCodex` | `L3_TopSearchArticleGrid` | `L4_TabsOddsMatrix` | `L5_CompactSplitAccordion` |

## Verification & Visual Contact Sheets
Run the offline Lune verifier (`0` Studio dependency):
```bash
lune run verify_templates.luau              # builds all 17 pages x 5 layouts x 5 styles (425 builds) + asset/anti-mirror/unique-skill-icon/text-fit checks
lune run verify_templates.luau -- --previews # renders all 5x showcase contact sheets into previews/
```

Contact sheets in `previews/` (every sheet pairs `(T1+L1) .. (T5+L5)` — zero same-layout color swaps):
- `previews/plaque_alignment_5x.png` — Zoomed 2× plaque title-alignment proof (`T1..T5` × 5 title lengths centered inside pixel-measured `titleSafeRect`)
- `previews/templates_5x_showcase.png` — Flagship 5-style × 5-layout showcase across Shop, Craft/Evolve, Sell/Inventory, Quests, Skill Tree
- `previews/skill_tree_hex_5x.png` — Flush Edge-to-Edge Polygonal Skill Tree (`SkillTreePage`, interlocking pentagon/hexagon/octagon buttons with zero spacing gaps + unique custom icon per node) `T1+L1 .. T5+L5`
- `previews/shop_layouts_5x.png` — Shop (`MerchantShopPage`) `T1+L1 .. T5+L5`
- `previews/craft_evolve_layouts_5x.png` — Craft / Evolve (`EvolvePage`) `T1+L1 .. T5+L5`
- `previews/sell_inventory_layouts_5x.png` — Sell / Inventory (`SellPage`) `T1+L1 .. T5+L5`
- `previews/index_upgrades_layouts_5x.png` — Index + Upgrades (`IndexPage` & `UpgradesPage`, incl. `L3_HexSkillTree`) `T1+L1 .. T5+L5`
- `previews/sample_icons.png` — All image-generated transparent icon PNGs (incl. bespoke skill tree icons)
