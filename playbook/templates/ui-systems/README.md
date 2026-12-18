# Open-Ro UI Template System (`5 Distinct Styles` × `5 Non-Mirrored Layouts` × `16 Pages`)

Grounded in the craft bar of the **29 Anime Reborn Reference Screenshots** (`../references/ui-bar-anime-reborn/INDEX.md`) while delivering **5 genuinely distinct visual styles (`T1..T5`)** and **5 non-mirrored structural layouts (`L1..L5`)** per page (`25` unique combinations per page, `400` verified builds across `16` pages).

## Game Mapping (`owner, 2026-12-17`)
- **Snipe For Packs (`T1_TacticalSniperCrest` + `L1`):** Custom gunmetal & amber tactical crosshair top-left header plaque, beveled diamond close emblem, tactical corner rails, and classic `L1` layouts.
- **Untitled Anime Card Game (`T2_ImperialForgeCrest` + `L2`):** Custom gilded gold & crimson shrine-wing header plaque, octagonal shield close badge, double inner gold frame, forged filigree backdrop, and non-mirrored `L2` layouts.
- **Future Open-Ro games (`T3..T5` × `L1..L5`):** Pick any style + layout pairing without ever repeating the same header plaque, close badge, backdrop, or layout skeleton.

## 5 Distinct Visual Style Templates (`themes/T1..T5*.luau`)
Every style owns its **own unique image-generated top-left header plaque, unique image-generated close badge, unique native backdrop pattern, unique shell frame trim, unique corner/button silhouette, bevel depth, stroke weight, gradient angle, and palette** — never color swaps on one frame or one tinted ribbon:

| Style | File | Top-Left Plaque & Close Badge | Backdrop & Frame Trim | Geometry & Feel |
|---|---|---|---|---|
| **T1** | `T1_TacticalSniperCrest.luau` | `t1_header_plaque.png` (gunmetal tactical crosshair bracket) + `t1_close_badge.png` (beveled diamond) | Soft amber `bokeh` + top/bottom `tactical_rails` | Sharp `8px`/`6px` corners, `4px` bevel, vertical glossy buttons |
| **T2** | `T2_ImperialForgeCrest.luau` | `t2_header_plaque.png` (gilded gold wing shrine crest) + `t2_close_badge.png` (octagonal shield) | Diagonal `forged_filigree` + `double_gold_inset` | Ornate `12px`/`10px` corners, `5px` bevel, angled `78°` forged buttons |
| **T3** | `T3_CyberHoloBracket.luau` | `t3_header_plaque.png` (cyan/violet holographic HUD bracket) + `t3_close_badge.png` (hex neon module) | Orthogonal `cyber_grid` + `holo_brackets` side rails | Crisp `4px` tech corners, `2px` bevel, horizontal `0°` neon sweep buttons |
| **T4** | `T4_ArcadeCelTag.luau` | `t4_header_plaque.png` (cel-shaded coral starburst pill tag) + `t4_close_badge.png` (comic starburst circle) | Corner `comic_halftone` dots + `cel_ink_frame` gloss | Chunky `18px`/`16px` pill corners, heavy `3.2px` ink strokes, `6px` bevel |
| **T5** | `T5_ArcaneRelicBanner.luau` | `t5_header_plaque.png` (carved emerald-slate riveted plate + gem cap) + `t5_close_badge.png` (ruby relic seal) | Concentric `stone_vignette` rings + `arcane_rivets` | Carved `14px`/`8px` stone corners, `5px` bevel, `105°` gradient buttons |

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
| **`UpgradesPage.luau`** | `L1_RowsTrainerRight` | `L2_TabbedCardsFooterTrainer` | `L3_SkillTreeLanes` | `L4_FocusedInspectorSplit` | `L5_CompactStatBoard` |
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
lune run verify_templates.luau              # builds all 16 pages x 5 layouts x 5 styles (400 builds) + asset/anti-mirror/text-fit checks
lune run verify_templates.luau -- --previews # renders all 5x showcase contact sheets into previews/
```

Contact sheets in `previews/` (every sheet pairs `(T1+L1) .. (T5+L5)` — zero same-layout color swaps):
- `previews/plaque_alignment_5x.png` — Zoomed 2× plaque title-alignment proof (`T1..T5` × 5 title lengths centered inside pixel-measured `titleSafeRect`)
- `previews/templates_5x_showcase.png` — Flagship 5-style × 5-layout showcase across Shop, Craft/Evolve, Sell/Inventory, Quests, Upgrades
- `previews/shop_layouts_5x.png` — Shop (`MerchantShopPage`) `T1+L1 .. T5+L5`
- `previews/craft_evolve_layouts_5x.png` — Craft / Evolve (`EvolvePage`) `T1+L1 .. T5+L5`
- `previews/sell_inventory_layouts_5x.png` — Sell / Inventory (`SellPage`) `T1+L1 .. T5+L5`
- `previews/index_upgrades_layouts_5x.png` — Index + Upgrades (`IndexPage` & `UpgradesPage`) `T1+L1 .. T5+L5`
- `previews/sample_icons.png` — All 25 image-generated transparent icon PNGs
