-- UnitsBinderPage — owned units / cards picker. Layouts: LayoutCatalog INVENTORY (L1..L5),
-- shared with SellPage and ItemsPage. Refs 02, 03.
--   L1 showcase left + grid (Snipe For Packs)    L2 grid + inspector right (Untitled Anime Card Game)
--   L3 equipped team dock on top                 L4 dense binder + bulk bar
--   L5 equipped vs selected compare
-- callbacks: onClose, onSelect(entry), onEquip(entry), onStand(entry), onSell(entry),
--            onEquipBest, onFilters, onSearch(text), onSellSelected, onToggleRarity(r)
local Family = require(script.Parent.Parent.families.InventoryFamily)

local ENTRIES = {
	{ name = "Ember Drake", rarity = "Mythic", art = "unit", level = "Lv 60", dmg = "5.27K", spa = "3.65", rng = "25.7", new = true },
	{ name = "Frost Fox", rarity = "Legendary", art = "creature", level = "Lv 48", dmg = "3.10K", spa = "2.90", rng = "22.0" },
	{ name = "Stone Golem", rarity = "Epic", art = "unit", level = "Lv 35", dmg = "1.84K", spa = "4.10", rng = "14.5" },
	{ name = "Storm Hawk", rarity = "Rare", art = "creature", level = "Lv 22", dmg = "960", spa = "1.80", rng = "30.0" },
	{ name = "Void Cat", rarity = "Secret", art = "boss", level = "Lv 70", dmg = "12.4K", spa = "2.20", rng = "28.0" },
	{ name = "Moss Turtle", rarity = "Uncommon", art = "creature", level = "Lv 9", dmg = "310", spa = "5.00", rng = "12.0" },
	{ name = "Sand Wyrm", rarity = "Epic", art = "creature", level = "Lv 31", dmg = "1.66K", spa = "3.30", rng = "18.0" },
	{ name = "Pebble Imp", rarity = "Common", art = "unit", level = "Lv 4", dmg = "120", spa = "2.50", rng = "10.0" },
}

return Family.define({
	key = "UnitsBinderPage",
	title = "My Binder",
	accent = "units",
	defaults = {
		entries = ENTRIES,
		selectedIndex = 1,
		equippedIndex = 2,
		capacity = "8/100",
		dockFilled = 4,
	},
	tileBadge = function(e)
		return e.level
	end,
	stats = function(e)
		return {
			{ label = "DMG", value = e.dmg, icon = "star" },
			{ label = "SPA", value = e.spa, icon = "potion" },
			{ label = "RNG", value = e.rng, icon = "key" },
		}
	end,
	note = function(_e)
		return "Traits: Big Hits, Fast Charge"
	end,
	primary = { text = "Equip", callback = "onEquip", color = "primary" },
	secondary = { text = "Stand", callback = "onStand", color = "cta" },
	danger = { text = "Sell", callback = "onSell" },
	toolbar = {
		{ text = "Filters", callback = "onFilters", color = "secondary" },
		{ text = "Equip Best", callback = "onEquipBest", color = "primary" },
	},
	dock = { title = "Equipped Team", sub = "Your active team. Tap a slot to swap.", action = { text = "Equip Best", callback = "onEquipBest" } },
	bar = {
		summary = function(_d)
			return "5 selected · 2 locked"
		end,
		chips = { "Common", "Uncommon", "Rare", "Epic" },
		action = { text = "Sell Selected", callback = "onSellSelected", color = "danger" },
	},
	compareTitles = { current = "Equipped", selected = "Selected" },
})
