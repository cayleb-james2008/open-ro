-- SellPage — sell area for any Open-Ro game. Layouts: LayoutCatalog INVENTORY (L1..L5),
-- shared with UnitsBinderPage and ItemsPage. Refs 02, 03, 10.
--   L1 inspector left + grid (Snipe For Packs)   L2 grid + inspector right (Untitled Anime Card Game)
--   L3 sell basket dock on top                   L4 dense catalog + bulk sell bar
--   L5 keep-vs-sell compare vault
-- callbacks: onClose, onSelect(entry), onSell(entry), onSellAll(entry), onLock(entry),
--            onAutoSell, onFilters, onSearch(text), onSellBasket, onSellSelected, onToggleRarity(r)
local Family = require(script.Parent.Parent.families.InventoryFamily)

local ENTRIES = {
	{ name = "Ember Drake", rarity = "Mythic", art = "creature", count = 2, value = "18,400", level = "Lv 42" },
	{ name = "Frost Fox", rarity = "Legendary", art = "creature", count = 1, value = "6,250", level = "Lv 30" },
	{ name = "Stone Golem", rarity = "Epic", art = "unit", count = 4, value = "1,980", level = "Lv 18" },
	{ name = "Storm Hawk", rarity = "Rare", art = "creature", count = 6, value = "640", level = "Lv 12" },
	{ name = "Moss Turtle", rarity = "Uncommon", art = "creature", count = 9, value = "210", level = "Lv 7" },
	{ name = "Void Cat", rarity = "Secret", art = "boss", count = 1, value = "92,000", level = "Lv 55", locked = false },
	{ name = "Sand Wyrm", rarity = "Epic", art = "creature", count = 3, value = "2,100", level = "Lv 20" },
	{ name = "Pebble Imp", rarity = "Common", art = "unit", count = 14, value = "45", level = "Lv 3" },
}

return Family.define({
	key = "SellPage",
	title = "Sell",
	accent = "sell",
	defaults = {
		entries = ENTRIES,
		selectedIndex = 1,
		equippedIndex = 2,
		capacity = "86/120",
		dockFilled = 4,
	},
	tileBadge = function(e)
		return e.value
	end,
	stats = function(e)
		return {
			{ label = "Sells for", value = e.value, icon = "coin" },
			{ label = "Owned", value = "x" .. tostring(e.count), icon = "chest" },
			{ label = "Level", value = e.level, icon = "star" },
		}
	end,
	note = function(_e)
		return "Locked and equipped units are never sold."
	end,
	primary = { text = "Sell", callback = "onSell", color = "primary" },
	secondary = { text = "Lock", callback = "onLock", color = "secondary" },
	danger = { text = "Sell All", callback = "onSellAll" },
	toolbar = {
		{ text = "Auto-Sell", callback = "onAutoSell", color = "accent" },
		{ text = "Filters", callback = "onFilters", color = "secondary" },
	},
	dock = { title = "Sell Basket", sub = "Drop units here, then sell them in one go.", action = { text = "Sell 4 for 22,830", callback = "onSellBasket" } },
	bar = {
		summary = function(_d)
			return "12 selected · 24,960 coins"
		end,
		chips = { "Common", "Uncommon", "Rare", "Epic" },
		action = { text = "Sell Selected", callback = "onSellSelected", color = "primary" },
	},
	compareTitles = { current = "Keeping", selected = "Selling" },
})
