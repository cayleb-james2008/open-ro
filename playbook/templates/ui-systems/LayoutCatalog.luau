--[[ Open-Ro UI LayoutCatalog — 5 structurally distinct layouts (L1..L5) per page.

     A layout is a set of named zones (pixel rects inside the shell body). Page
     builders fill each zone by key; moving a zone moves the whole sub-panel, so
     two layouts of the same page differ in pane coordinates and sizes, not in
     colour. Themes (themes/*.luau) only change colour and shape tokens, so any
     layout works with any theme (5 x 4 = 20 looks per page).

     Game mapping (owner, 2026-12-17: "we're going to use one of them for Snipe
     For Packs and one of them for Untitled Anime Card Game"):
       L1 -> Snipe For Packs           (theme ObsidianNeonSlash)
       L2 -> Untitled Anime Card Game  (mirrored showcase / inspector side)

     Zone tuple: z(key, x, y, w, h, opts?) where opts may carry
       fill    = filler name when several zones share one filler (default key)
       variant = filler variant string (e.g. "cards", "lanes", "withSummon")
     `anchor` names the zone that defines the layout's orientation; the
     verifier requires L1 and L2 anchors to sit on opposite halves. ]]

export type Zone = { key: string, x: number, y: number, w: number, h: number, fill: string?, variant: string? }
export type Layout = { id: string, slot: string, label: string, ref: string, body: { number }, anchor: string?, zones: { Zone } }

local Catalog = {}

Catalog.SHELL_PAD = { left = 18, right = 18, top = 46, bottom = 18 }
Catalog.SLOTS = { "L1", "L2", "L3", "L4", "L5" }
Catalog.GAMES = {
	["Snipe For Packs"] = { slot = "L1", theme = "T1_TacticalSniperCrest" },
	["Untitled Anime Card Game"] = { slot = "L2", theme = "T2_ImperialForgeCrest" },
}

local BODY = { 964, 516 } -- shell 1000 x 580
local COMPACT = { 724, 416 } -- shell 760 x 480

local function z(key: string, x: number, y: number, w: number, h: number, opts: { fill: string?, variant: string? }?): Zone
	return { key = key, x = x, y = y, w = w, h = h, fill = opts and opts.fill, variant = opts and opts.variant }
end

local function L(slot: string, name: string, ref: string, anchor: string?, zones: { Zone }, body: { number }?): Layout
	return { id = slot .. "_" .. name, slot = slot, label = name, ref = ref, body = body or BODY, anchor = anchor, zones = zones }
end

------------------------------------------------------------------------------
-- Shared families
------------------------------------------------------------------------------

local SHOP = {
	L("L1", "ClassicNpcRight", "Ref 21/22 merchant + NPC + deal rail", "npc", {
		z("search", 0, 0, 170, 42),
		z("tabs", 182, 0, 338, 42),
		z("grid", 0, 54, 520, 462),
		z("npc", 532, 0, 256, 516),
		z("deals", 800, 0, 164, 516),
	}),
	L("L2", "HeroShowcaseLeft", "Ref 06 hero bundle showcase, mirrored", "showcase", {
		z("showcase", 0, 0, 330, 516),
		z("tabs", 342, 0, 622, 42),
		z("grid", 342, 54, 622, 394),
		z("wallet", 342, 460, 622, 56),
	}),
	L("L3", "SplitMarketDrawer", "Ref 21 filters as drawer + inspector", "detail", {
		z("drawer", 0, 0, 190, 516),
		z("search", 202, 0, 500, 42),
		z("grid", 202, 54, 500, 462),
		z("detail", 714, 0, 250, 516),
	}),
	L("L4", "FeaturedCarouselShelf", "Ref 06/07 featured bundle + pass/gem shelves", "featured", {
		z("featured", 0, 0, 964, 214),
		z("shelfA", 0, 226, 964, 139, { fill = "shelf", variant = "passes" }),
		z("shelfB", 0, 377, 964, 139, { fill = "shelf", variant = "currency" }),
	}),
	L("L5", "BoutiqueCounter", "Ref 22 NPC behind counter, items on the counter", "npc", {
		z("deals", 0, 0, 220, 300),
		z("npc", 232, 0, 500, 300),
		z("wallet", 744, 0, 220, 300),
		z("counter", 0, 312, 964, 204),
	}),
}

local CRAFT = {
	L("L1", "TriStageRibbon", "Ref 01/04 your unit / diff / evolves into", "before", {
		z("before", 0, 0, 250, 350, { fill = "unitSlot", variant = "before" }),
		z("diff", 262, 0, 440, 350),
		z("after", 714, 0, 250, 350, { fill = "unitSlot", variant = "after" }),
		z("reqs", 0, 362, 640, 154),
		z("actions", 652, 362, 312, 154),
	}),
	L("L2", "RecipeTreeSplit", "Ref 25 evolutions index, recipe list on the right", "recipes", {
		z("result", 0, 0, 600, 240),
		z("ingredients", 0, 252, 600, 174, { fill = "reqs" }),
		z("actions", 0, 438, 600, 78),
		z("recipes", 612, 0, 352, 516),
	}),
	L("L3", "RadialCatalystAltar", "Ref 12 centre orb stage as a catalyst ring", "altar", {
		z("inventory", 0, 0, 200, 516),
		z("altar", 212, 0, 540, 516),
		z("odds", 764, 0, 200, 516),
	}),
	L("L4", "DualDeckCompare", "Ref 04 before/after as two big cards", "before", {
		z("before", 0, 0, 470, 290, { fill = "unitSlot", variant = "before" }),
		z("after", 494, 0, 470, 290, { fill = "unitSlot", variant = "after" }),
		z("diff", 0, 302, 600, 214),
		z("reqs", 612, 302, 352, 140),
		z("actions", 612, 454, 352, 62),
	}),
	L("L5", "WorkshopBlueprint", "Crafting bench + blueprint grid + queue", "bench", {
		z("toolbar", 0, 0, 964, 44),
		z("blueprints", 0, 56, 560, 460),
		z("bench", 572, 56, 392, 300),
		z("queue", 572, 368, 392, 148),
	}),
}

local INVENTORY = {
	L("L1", "LeftShowcaseRightGrid", "Ref 10/03 selected item left, grid right", "detail", {
		z("detail", 0, 0, 300, 516),
		z("toolbar", 312, 0, 652, 44),
		z("grid", 312, 56, 652, 460),
	}),
	L("L2", "TopSpotlightSplit", "Top hero preview banner + vertical filter rail + catalog grid", "detail", {
		z("detail", 0, 0, 964, 196),
		z("toolbar", 0, 208, 220, 308),
		z("grid", 232, 208, 732, 308),
	}),
	L("L3", "TopEquipDockGrid", "Equipped dock across the top, grid + inspector", "dock", {
		z("dock", 0, 0, 964, 128),
		z("toolbar", 0, 140, 700, 44),
		z("grid", 0, 196, 700, 320),
		z("detail", 712, 140, 252, 376),
	}),
	L("L4", "CompactCatalogSellBar", "Dense catalog + bulk action bar", "bar", {
		z("toolbar", 0, 0, 964, 44),
		z("grid", 0, 56, 964, 358),
		z("bar", 0, 426, 964, 90),
	}),
	L("L5", "DualCompareVault", "Vault grid + current vs selected compare", "compareA", {
		z("toolbar", 0, 0, 440, 44),
		z("grid", 0, 56, 440, 460),
		z("compareA", 452, 0, 250, 428, { fill = "compare", variant = "current" }),
		z("compareB", 714, 0, 250, 428, { fill = "compare", variant = "selected" }),
		z("actions", 452, 440, 512, 76),
	}),
}

------------------------------------------------------------------------------
-- Per-page layouts
------------------------------------------------------------------------------

local INDEX = {
	L("L1", "RaritySidebarGrid", "Ref 11 rarity sidebar + grid + index level", "rarities", {
		z("rarities", 0, 0, 200, 444),
		z("toolbar", 212, 0, 752, 44),
		z("grid", 212, 56, 752, 388),
		z("footer", 0, 456, 964, 60),
	}),
	L("L2", "TopFilterDetailSplit", "Top rarity bar + split grid and wide 2D/3D detail", "detail", {
		z("rarities", 0, 0, 964, 46),
		z("toolbar", 0, 58, 560, 44),
		z("grid", 0, 114, 560, 402),
		z("detail", 572, 58, 392, 344),
		z("footer", 572, 414, 392, 102),
	}),
	L("L3", "TopTabsCompletion", "Rarity tabs + completion banner + full grid", "grid", {
		z("rarities", 0, 0, 964, 48),
		z("footer", 0, 60, 964, 80),
		z("grid", 0, 152, 964, 364),
	}),
	L("L4", "SpotlightShelf", "Featured spotlight strip over sidebar grid", "detail", {
		z("detail", 0, 0, 964, 200),
		z("rarities", 0, 212, 200, 304),
		z("grid", 212, 212, 752, 304),
	}),
	L("L5", "ThreeColumnCodex", "Ref 24 three-column codex", "detail", {
		z("rarities", 0, 0, 180, 516),
		z("grid", 192, 0, 500, 428),
		z("footer", 192, 440, 500, 76),
		z("detail", 704, 0, 260, 516),
	}),
}

local WIKI = {
	L("L1", "TreeNavMasterDetail", "Ref 23/24/25 tree nav + list + detail", "nav", {
		z("nav", 0, 0, 200, 516),
		z("list", 212, 0, 300, 516),
		z("detail", 524, 0, 440, 516),
	}),
	L("L2", "TopNavSplitCodex", "Top section tabs over topic directory and wide article", "detail", {
		z("nav", 0, 0, 964, 44),
		z("list", 0, 56, 360, 460),
		z("detail", 372, 56, 592, 460),
	}),
	L("L3", "TopSearchArticleGrid", "Search bar over topic card grid", "list", {
		z("search", 0, 0, 964, 48),
		z("list", 0, 60, 964, 456),
	}),
	L("L4", "TabsOddsMatrix", "Ref 27 tabs + highlight cards + odds matrix", "detail", {
		z("nav", 0, 0, 964, 44),
		z("hero", 0, 56, 964, 130),
		z("detail", 0, 198, 964, 318),
	}),
	L("L5", "CompactSplitAccordion", "Accordion nav + wide article", "detail", {
		z("nav", 0, 0, 300, 516),
		z("detail", 312, 0, 652, 516),
	}),
}

local UPGRADES = {
	L("L1", "RowsTrainerRight", "Upgrade rows + live avatar trainer right", "trainer", {
		z("rows", 0, 0, 640, 516),
		z("trainer", 652, 0, 312, 516),
	}),
	L("L2", "TabbedCardsFooterTrainer", "Top category tabs + 3-col upgrade cards + bottom trainer bar", "trainer", {
		z("tabs", 0, 0, 964, 44),
		z("rows", 0, 56, 964, 314, { variant = "cards" }),
		z("trainer", 0, 382, 964, 134),
	}),
	L("L3", "HexSkillTree", "Boost summary strip + connected hexagon skill tree", "rows", {
		z("summary", 0, 0, 964, 90),
		z("rows", 0, 102, 964, 414, { variant = "hex" }),
	}),
	L("L4", "FocusedInspectorSplit", "Top boost KPIs + compact upgrade list + trainer mastery stage", "trainer", {
		z("summary", 0, 0, 964, 84),
		z("rows", 0, 96, 540, 420),
		z("trainer", 552, 96, 412, 420),
	}),
	L("L5", "CompactStatBoard", "Top buy-amount bar + full-width upgrade rows + bottom boost summary", "buybar", {
		z("buybar", 0, 0, 964, 76),
		z("rows", 0, 88, 964, 316),
		z("summary", 0, 416, 964, 100),
	}),
}

local QUESTS = {
	L("L1", "TabsMasterDetail", "Ref 09 tabs + quest list + detail", "list", {
		z("search", 0, 0, 964, 44),
		z("tabs", 0, 56, 964, 52),
		z("list", 0, 120, 560, 396),
		z("detail", 572, 120, 392, 396),
	}),
	L("L2", "TopSpotlightQueue", "Pinned active quest banner over tabs + full-width quest queue", "detail", {
		z("detail", 0, 0, 964, 200),
		z("tabs", 0, 212, 964, 46),
		z("list", 0, 270, 964, 246, { variant = "wide" }),
	}),
	L("L3", "VerticalTabsRail", "Category rail + wide inline-claim rows", "tabs", {
		z("tabs", 0, 0, 170, 516),
		z("list", 182, 0, 782, 516, { variant = "wide" }),
	}),
	L("L4", "DailyBoardCards", "Daily board cards + full-width milestone rewards track", "list", {
		z("search", 0, 0, 964, 44),
		z("list", 0, 56, 964, 324, { variant = "cards" }),
		z("streak", 0, 392, 964, 124),
	}),
	L("L5", "MilestoneTrack", "Milestone chest track over tabs + rows", "streak", {
		z("streak", 0, 0, 964, 150),
		z("tabs", 0, 162, 964, 48),
		z("list", 0, 222, 964, 294, { variant = "wide" }),
	}),
}

local REBIRTH = {
	L("L1", "ChecklistConfirm", "Emblem + confirm left, checklist + gains", "hero", {
		z("hero", 0, 0, 300, 516, { variant = "withConfirm" }),
		z("reqs", 312, 0, 652, 250),
		z("gains", 312, 262, 652, 254),
	}),
	L("L2", "TopHeroSplitLadder", "Hero + gains on top, checklist + ladder split below", "ladder", {
		z("hero", 0, 0, 340, 260, { variant = "withConfirm" }),
		z("gains", 352, 0, 612, 260),
		z("reqs", 0, 272, 450, 244),
		z("ladder", 462, 272, 502, 244),
	}),
	L("L3", "CenterEmblem", "Checklist / emblem / gains columns", "hero", {
		z("reqs", 0, 0, 280, 516),
		z("hero", 292, 0, 380, 516, { variant = "withConfirm" }),
		z("gains", 684, 0, 280, 516),
	}),
	L("L4", "TopLadderStrip", "Horizontal ladder over gains + checklist", "ladder", {
		z("ladder", 0, 0, 964, 140),
		z("gains", 0, 152, 620, 364),
		z("reqs", 632, 152, 332, 364, { variant = "withConfirm" }),
	}),
	L("L5", "KeepResetCompare", "Keep / Reset / Gain columns + confirm bar", "confirm", {
		z("keep", 0, 0, 310, 400, { fill = "gains", variant = "keep" }),
		z("reset", 327, 0, 310, 400, { fill = "gains", variant = "reset" }),
		z("gain", 654, 0, 310, 400, { fill = "gains", variant = "gain" }),
		z("confirm", 0, 412, 964, 104),
	}),
}

local CODES = {
	L("L1", "RibbonRewardsInput", "Ref 19 rewards tiles over input + redeem", "rewards", {
		z("rewards", 0, 0, 724, 190),
		z("input", 0, 202, 724, 214),
	}, COMPACT),
	L("L2", "SideRewardsRail", "Input + history left, reward rail right", "rewards", {
		z("input", 0, 0, 460, 416),
		z("rewards", 472, 0, 252, 416),
	}, COMPACT),
	L("L3", "HistoryLedger", "Input strip, redeemed ledger + rewards", "history", {
		z("input", 0, 0, 724, 110),
		z("history", 0, 122, 450, 294),
		z("rewards", 462, 122, 262, 294),
	}, COMPACT),
	L("L4", "TicketCenter", "Rewards / ticket input / history columns", "input", {
		z("rewards", 0, 0, 190, 416),
		z("input", 202, 0, 320, 416),
		z("history", 534, 0, 190, 416),
	}, COMPACT),
	L("L5", "BannerStrip", "Promo banner, input strip, reward row", "promo", {
		z("promo", 0, 0, 724, 150),
		z("input", 0, 162, 724, 110),
		z("rewards", 0, 284, 724, 132),
	}, COMPACT),
}

local BANNER = {
	L("L1", "DealRailsCenterStage", "Ref 13 luck deals / featured trio / packs", "luck", {
		z("luck", 0, 0, 190, 516),
		z("stage", 202, 0, 560, 516, { variant = "withSummon" }),
		z("packs", 774, 0, 190, 516),
	}),
	L("L2", "ShowcaseLeftOddsRight", "Featured stage left, odds + summon right", "odds", {
		z("stage", 0, 0, 600, 516),
		z("odds", 612, 0, 352, 380),
		z("summon", 612, 392, 352, 124),
	}),
	L("L3", "TopTabsWideStage", "Banner tabs, wide stage, pity + summon", "stage", {
		z("tabs", 0, 0, 964, 48),
		z("stage", 0, 60, 964, 330),
		z("pity", 0, 402, 560, 114),
		z("summon", 572, 402, 392, 114),
	}),
	L("L4", "VerticalBannerTabs", "Banner list rail + stage + summon bar", "tabs", {
		z("tabs", 0, 0, 200, 516),
		z("stage", 212, 0, 752, 400),
		z("summon", 212, 412, 752, 104),
	}),
	L("L5", "PityTrackHero", "Pity track across the top, stage + luck rail", "pity", {
		z("pity", 0, 0, 964, 90),
		z("stage", 0, 102, 700, 414, { variant = "withSummon" }),
		z("luck", 712, 102, 252, 414),
	}),
}

local REROLL = {
	L("L1", "DealRailStageIndex", "Ref 12 deal rail / orb stage / trait index", "deals", {
		z("deals", 0, 0, 190, 516),
		z("stage", 202, 0, 470, 516, { variant = "withReroll" }),
		z("traits", 684, 0, 280, 516),
	}),
	L("L2", "StageLeftStatsRight", "Ref 14 unit stage left, rank bars right", "stats", {
		z("stage", 0, 0, 520, 516),
		z("stats", 532, 0, 432, 380),
		z("actions", 532, 392, 432, 124),
	}),
	L("L3", "TopUnitBottomIndex", "Wide unit stage over trait card grid", "stage", {
		z("stage", 0, 0, 964, 250, { variant = "withReroll" }),
		z("traits", 0, 262, 964, 254),
	}),
	L("L4", "CompareStoredActive", "Unit left, stored vs active trait cards", "stage", {
		z("stage", 0, 0, 300, 516),
		z("stored", 312, 0, 320, 400, { fill = "traitCard", variant = "stored" }),
		z("active", 644, 0, 320, 400, { fill = "traitCard", variant = "active" }),
		z("actions", 312, 412, 652, 104),
	}),
	L("L5", "StatsRankBoard", "Big rank board left, stage + deals right", "stats", {
		z("stats", 0, 0, 600, 516),
		z("stage", 612, 0, 352, 320, { variant = "withReroll" }),
		z("deals", 612, 332, 352, 184),
	}),
}

local BATTLEPASS = {
	L("L1", "HeroLeftTrackRight", "Ref 08 hero left, free/premium track right", "hero", {
		z("hero", 0, 0, 320, 516),
		z("level", 332, 0, 632, 70),
		z("track", 332, 82, 632, 350),
		z("actions", 332, 444, 632, 72),
	}),
	L("L2", "TopHeroSplitTrack", "Season hero banner on top, level/actions bottom-left, track bottom-right", "track", {
		z("hero", 0, 0, 964, 176),
		z("level", 0, 188, 310, 148),
		z("actions", 0, 348, 310, 168),
		z("track", 322, 188, 642, 328),
	}),
	L("L3", "DualTrackShowcase", "Split hero stage + pass controls over full-width tier strip", "hero", {
		z("hero", 0, 0, 460, 290),
		z("level", 472, 0, 492, 100),
		z("actions", 472, 112, 492, 178),
		z("track", 0, 302, 964, 214),
	}),
	L("L4", "VerticalLadder", "Level badge + premium card, vertical ladder", "track", {
		z("level", 0, 0, 300, 200),
		z("actions", 0, 212, 300, 304),
		z("track", 312, 0, 652, 516, { variant = "vertical" }),
	}),
	L("L5", "ChapterCards", "Level strip, chapter cards, premium upsell", "track", {
		z("level", 0, 0, 964, 60),
		z("track", 0, 72, 964, 320, { variant = "chapters" }),
		z("hero", 0, 404, 964, 112, { variant = "withActions" }),
	}),
}

local PROFILE = {
	L("L1", "BannerTopStatsGrid", "Ref 20 banner header, units, stats, actions", "units", {
		z("banner", 0, 0, 964, 170),
		z("units", 0, 182, 520, 334),
		z("stats", 532, 182, 300, 334),
		z("actions", 844, 182, 120, 334),
	}),
	L("L2", "AvatarCardLeft", "Tall avatar card left, stats + units right", "units", {
		z("banner", 0, 0, 320, 516, { variant = "withActions" }),
		z("stats", 332, 0, 632, 250),
		z("units", 332, 262, 632, 254),
	}),
	L("L3", "CenteredAvatarPodium", "Stats / avatar podium / unit slots", "banner", {
		z("stats", 0, 0, 280, 516),
		z("banner", 292, 0, 380, 516, { variant = "withActions" }),
		z("units", 684, 0, 280, 516),
	}),
	L("L4", "TrophyWall", "Compact header, tabs, trophy wall + stats", "units", {
		z("banner", 0, 0, 964, 120),
		z("actions", 0, 132, 964, 52),
		z("units", 0, 196, 620, 320),
		z("stats", 632, 196, 332, 320),
	}),
	L("L5", "StatsDashboard", "Split avatar card + lifetime stats on top, full-width unit gallery below", "stats", {
		z("banner", 0, 0, 460, 210, { variant = "withActions" }),
		z("stats", 472, 0, 492, 210),
		z("units", 0, 222, 964, 294),
	}),
}

local MODES = {
	L("L1", "ActsBossRight", "Ref 16 acts + drops, boss right, world carousel", "boss", {
		z("acts", 0, 0, 600, 170),
		z("rewards", 0, 182, 600, 170),
		z("boss", 612, 0, 352, 352, { variant = "withBegin" }),
		z("worlds", 0, 364, 964, 152),
	}),
	L("L2", "TopBossBannerStages", "Wide boss encounter banner over split acts and drops", "boss", {
		z("boss", 0, 0, 964, 196, { variant = "withBegin" }),
		z("acts", 0, 208, 560, 308),
		z("rewards", 572, 208, 392, 308),
	}),
	L("L3", "TowerPlaque", "Ref 17 season rewards left, floor plaque right", "boss", {
		z("rewards", 0, 0, 420, 516),
		z("boss", 432, 0, 532, 380),
		z("begin", 432, 392, 532, 124),
	}),
	L("L4", "ScheduleCards", "Ref 18 challenge cards, boss, timed schedule", "acts", {
		z("acts", 0, 0, 964, 200, { variant = "cards" }),
		z("rewards", 0, 212, 600, 150),
		z("boss", 612, 212, 352, 304, { variant = "withBegin" }),
		z("worlds", 0, 374, 600, 142),
	}),
	L("L5", "WorldMapNodes", "World rail, map path nodes, begin bar", "acts", {
		z("worlds", 0, 0, 180, 516),
		z("acts", 192, 0, 772, 380, { variant = "map" }),
		z("begin", 192, 392, 772, 124),
	}),
}

local SKILLTREE = {
	L("L1", "RadialHoneycombInspector", "Center-radiating 6-direction honeycomb hex web + node inspector", "canvas", {
		z("canvas", 0, 0, 628, 516, { variant = "radial" }),
		z("inspector", 640, 0, 324, 516),
	}),
	L("L2", "TopBranchesHexBoard", "Top branch progress strip + wide connected hex board + bottom unlock bar", "canvas", {
		z("branches", 0, 0, 964, 78),
		z("canvas", 0, 90, 964, 344, { variant = "wide" }),
		z("actions", 0, 446, 964, 70),
	}),
	L("L3", "LeftTabsHexCanvas", "Left tree selector rail + connected hex canvas + right detail & bonuses", "tabs", {
		z("tabs", 0, 0, 196, 516),
		z("canvas", 208, 0, 476, 516, { variant = "vertical" }),
		z("inspector", 696, 0, 268, 330),
		z("branches", 696, 342, 268, 174),
	}),
	L("L4", "DualWingHexKeystone", "Twin offense & utility hex wings converging on central keystone + bottom drawer", "canvas", {
		z("canvas", 0, 0, 964, 344, { variant = "dualwing" }),
		z("inspector", 0, 356, 964, 160),
	}),
	L("L5", "TieredHexProgression", "Left master bonuses & inspector + right ascending hex tier columns & quick bar", "branches", {
		z("branches", 0, 0, 320, 310),
		z("inspector", 0, 322, 320, 194),
		z("canvas", 332, 0, 632, 424, { variant = "tiered" }),
		z("actions", 332, 436, 632, 80),
	}),
}

------------------------------------------------------------------------------
-- Page registry
------------------------------------------------------------------------------

Catalog.PAGES = {
	MerchantShopPage = { family = "shop", layouts = SHOP },
	EvolvePage = { family = "craft", layouts = CRAFT },
	SellPage = { family = "inventory", layouts = INVENTORY },
	UnitsBinderPage = { family = "inventory", layouts = INVENTORY },
	ItemsPage = { family = "inventory", layouts = INVENTORY },
	IndexPage = { family = "index", layouts = INDEX },
	WikiGuidePage = { family = "wiki", layouts = WIKI },
	UpgradesPage = { family = "upgrades", layouts = UPGRADES },
	SkillTreePage = { family = "skilltree", layouts = SKILLTREE },
	QuestsPage = { family = "quests", layouts = QUESTS },
	RebirthPage = { family = "rebirth", layouts = REBIRTH },
	CodesPage = { family = "codes", layouts = CODES },
	BannerPage = { family = "banner", layouts = BANNER },
	RerollPage = { family = "reroll", layouts = REROLL },
	BattlePassPage = { family = "battlepass", layouts = BATTLEPASS },
	ProfilePage = { family = "profile", layouts = PROFILE },
	ModesSelectorPage = { family = "modes", layouts = MODES },
}

--- Resolve "L3", "L3_RadialCatalystAltar", a game name, or nil (-> L1) to a Layout.
function Catalog.resolve(pageKey: string, layoutId: string?): Layout
	local page = Catalog.PAGES[pageKey]
	assert(page, `LayoutCatalog: unknown page {pageKey}`)
	local id = layoutId or "L1"
	local game = Catalog.GAMES[id]
	if game then
		id = game.slot
	end
	for _, layout in page.layouts do
		if layout.id == id or layout.slot == id then
			return layout
		end
	end
	error(`LayoutCatalog: {pageKey} has no layout {id} (use L1..L5)`)
end

--- Shell pixel size for a layout (body + padding).
function Catalog.shellSize(layout: Layout): (number, number)
	local p = Catalog.SHELL_PAD
	return layout.body[1] + p.left + p.right, layout.body[2] + p.top + p.bottom
end

return Catalog
