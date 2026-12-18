# Open-Ro UI Template System (`4 Themes` × `5 Layouts` × `16 Pages`)

Grounded directly in the **29 Anime Reborn Reference Screenshots** (`../references/ui-bar-anime-reborn/INDEX.md`).

Every page separates **layout geometry** (`LayoutCatalog.luau`, `L1..L5`), **page content & state** (`pages/*.luau`), **visual skin tokens** (`themes/*.luau`), and **image-generated detailed flourishes & icons** (`assets/`, wired through `AssetManifest.luau`). That gives every Open-Ro game **20 distinct, production-ready UI combinations per page** (`5` structurally distinct layouts × `4` themes) without ever copying the same layout between games.

## Game Mapping (`owner, 2026-12-17`)
- **Snipe For Packs (`L1` + `ObsidianNeonSlash`):** Classic right-side NPC / left-side showcase orientation (`L1_*`).
- **Untitled Anime Card Game (`L2` + `ObsidianNeonSlash`):** Mirrored hero-left / right-inspector orientation (`L2_*`) so the two games never share identical layouts.
- **Future Open-Ro games:** Pick any of `L1..L5` × any of the 4 themes (`ObsidianNeonSlash`, `RoyalEmberGuild`, `CyberPrismHUD`, `SakuraArcadePop`).

## 4 Themes (`themes/*.luau`)
1. **`ObsidianNeonSlash`** (Default — Snipe For Packs / UACG): Dark `#0D1019` obsidian glass + bokeh backdrop, vibrant page accents, glossy beveled CTAs, rarity borders, live Roblox Avatar shopkeepers.
2. **`RoyalEmberGuild`** (Fantasy / Arena RPG): Deep volcanic slate `#141016`, molten gold & crimson bevels, warm ember bokeh.
3. **`CyberPrismHUD`** (Sci-Fi / Neon City): Midnight navy `#0B1524`, electric cyan & violet strokes, high-tech contrast.
4. **`SakuraArcadePop`** (Vibrant Anime / Casual Collectors): Ink plum `#181626`, coral/mint/gold glossy pills, rounded arcade corners.

## 5 Structurally Distinct Layouts Per Page (`LayoutCatalog.luau`)
Every page builder accepts `(parent, theme, data?, callbacks?, layoutId?)` where `layoutId` is `"L1"`..`"L5"`, a full layout ID (e.g. `"L2_HeroShowcaseLeft"`), or a game name from `LayoutCatalog.GAMES`:

| Page | `L1` (Snipe For Packs) | `L2` (UACG) | `L3` | `L4` | `L5` |
|---|---|---|---|---|---|
| **`MerchantShopPage.luau`** | `L1_ClassicNpcRight` | `L2_HeroShowcaseLeft` | `L3_SplitMarketDrawer` | `L4_FeaturedCarouselShelf` | `L5_BoutiqueCounter` |
| **`EvolvePage.luau`** *(Craft / Evolve)* | `L1_TriStageRibbon` | `L2_RecipeTreeSplit` | `L3_RadialCatalystAltar` | `L4_DualDeckCompare` | `L5_WorkshopBlueprint` |
| **`SellPage.luau`** *(Sell Area)* | `L1_LeftShowcaseRightGrid` | `L2_RightInspectorWideGrid` | `L3_TopEquipDockGrid` | `L4_CompactCatalogSellBar` | `L5_DualCompareVault` |
| **`UnitsBinderPage.luau`** | `L1_LeftShowcaseRightGrid` | `L2_RightInspectorWideGrid` | `L3_TopEquipDockGrid` | `L4_CompactCatalogSellBar` | `L5_DualCompareVault` |
| **`ItemsPage.luau`** | `L1_LeftShowcaseRightGrid` | `L2_RightInspectorWideGrid` | `L3_TopEquipDockGrid` | `L4_CompactCatalogSellBar` | `L5_DualCompareVault` |
| **`IndexPage.luau`** | `L1_RaritySidebarGrid` | `L2_GridRightInspector` | `L3_TopTabsCompletion` | `L4_SpotlightShelf` | `L5_ThreeColumnCodex` |
| **`UpgradesPage.luau`** | `L1_RowsTrainerRight` | `L2_TrainerLeftCards` | `L3_SkillTreeLanes` | `L4_TopTrainerStrip` | `L5_CompactStatBoard` |
| **`RebirthPage.luau`** | `L1_ChecklistConfirm` | `L2_LadderRight` | `L3_CenterEmblem` | `L4_TopLadderStrip` | `L5_KeepResetCompare` |
| **`QuestsPage.luau`** | `L1_TabsMasterDetail` | `L2_DetailLeftListRight` | `L3_VerticalTabsRail` | `L4_DailyBoardCards` | `L5_MilestoneTrack` |
| **`CodesPage.luau`** | `L1_RibbonRewardsInput` | `L2_SideRewardsRail` | `L3_HistoryLedger` | `L4_TicketCenter` | `L5_BannerStrip` |
| **`BannerPage.luau`** | `L1_DealRailsCenterStage` | `L2_ShowcaseLeftOddsRight` | `L3_TopTabsWideStage` | `L4_VerticalBannerTabs` | `L5_PityTrackHero` |
| **`RerollPage.luau`** | `L1_DealRailStageIndex` | `L2_StageLeftStatsRight` | `L3_TopUnitBottomIndex` | `L4_CompareStoredActive` | `L5_StatsRankBoard` |
| **`BattlePassPage.luau`** | `L1_HeroLeftTrackRight` | `L2_TrackLeftHeroRight` | `L3_FullWidthTrackTop` | `L4_VerticalLadder` | `L5_ChapterCards` |
| **`ProfilePage.luau`** | `L1_BannerTopStatsGrid` | `L2_AvatarCardLeft` | `L3_CenteredAvatarPodium` | `L4_TrophyWall` | `L5_StatsDashboard` |
| **`ModesSelectorPage.luau`** | `L1_ActsBossRight` | `L2_BossLeftStages` | `L3_TowerPlaque` | `L4_ScheduleCards` | `L5_WorldMapNodes` |
| **`WikiGuidePage.luau`** | `L1_TreeNavMasterDetail` | `L2_DetailLeftNavRight` | `L3_TopSearchArticleGrid` | `L4_TabsOddsMatrix` | `L5_CompactSplitAccordion` |

## Native Chrome vs Image-Generated Pieces (`owner, 2026-12-17`)
- **Native Roblox UI chrome:** Panels, hairline strokes, tabs, grids, progress bars, scroll frames, and text remain crisp native `GuiObject` primitives so they scale cleanly across desktop and phone (`Kit.fitToViewport`).
- **Image-generated flourishes & icons (`assets/`, zero SVG/procedural icons):**
  - `assets/ui/header_ribbon.png` + `assets/ui/header_ribbon_rim.png`: blank Anime Reborn–style angled top-left header plaque (greyscale body tinted via `ImageColor3` + untinted white sparkle/rim overlay) so any page title renders cleanly on top.
  - `assets/ui/close_badge.png`: red glossy diamond `X` close badge paired with `<` chevron.
  - `assets/icons/*.png`: 25 transparent image-generated icons & character cutouts (`gem`, `crystal`, `potion`, `key`, `scroll`, `coin`, `goldbar`, `pack`, `card`, `chest`, `ticket`, `trophy`, `lock`, `star`, `currency`, `item`, `avatar`, `unit`, `creature`, `boss`). Provenance is logged in `assets/PROVENANCE.md`.
  - Each game uploads the PNGs it needs and passes `theme.assetIds` (or populates `AssetManifest.luau`).
- **Hard UI guards:** Every text label enforces `TextSize >= 12` at build time, and every button uses strictly `1.04x` hover / `0.95x` press scale (`Kit.bindMotion`) with zero spin or wobble.

## Verification & Preview Sheets
Run the offline Lune verifier (`0` Studio dependency):
```bash
lune run verify_templates.luau              # builds all 16 pages x 5 layouts x 4 themes (320 builds) + real-font text-fit check
lune run verify_templates.luau -- --previews # also renders all contact sheets into previews/
```

Generated contact sheets in `previews/`:
- `previews/shop_layouts_5x.png` — Shop (`MerchantShopPage`) `L1..L5`
- `previews/craft_evolve_layouts_5x.png` — Craft / Evolve (`EvolvePage`) `L1..L5`
- `previews/sell_inventory_layouts_5x.png` — Sell / Inventory (`SellPage` / `UnitsBinderPage` / `ItemsPage`) `L1..L5`
- `previews/index_upgrades_layouts_5x.png` — Index + Upgrades (`IndexPage` & `UpgradesPage`) `L1..L5`
- `previews/themes_4x.png` — All 4 themes on `MerchantShopPage` `L1`
- `previews/sample_icons.png` — All 25 image-generated transparent icon PNGs
