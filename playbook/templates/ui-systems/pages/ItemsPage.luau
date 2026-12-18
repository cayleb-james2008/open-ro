-- ItemsPage — item inventory. Layouts: LayoutCatalog INVENTORY (L1..L5),
-- shared with SellPage and UnitsBinderPage. Ref 10.
--   L1 selected item left + grid (Snipe For Packs)   L2 grid + inspector right (Untitled Anime Card Game)
--   L3 quick-slot dock on top                        L4 dense catalog + multi-delete bar
--   L5 compare two items
-- callbacks: onClose, onSelect(item), onUse(item), onFavourite(item), onDelete(item),
--            onNewFolder, onMultiDelete, onFilters, onSearch(text), onDeleteSelected, onToggleRarity(r)
local Family = require(script.Parent.Parent.families.InventoryFamily)

local ENTRIES = {
	{ name = "Dark Crystal", rarity = "Mythic", art = "gem", count = 3, new = true, use = "Evolves special units." },
	{ name = "Rainbow Star", rarity = "Mythic", art = "star", count = 6 },
	{ name = "Red Stone", rarity = "Epic", art = "gem", count = 36 },
	{ name = "Frost Key", rarity = "Legendary", art = "key", count = 73 },
	{ name = "Luck Potion", rarity = "Rare", art = "potion", count = 2 },
	{ name = "Lore Scroll", rarity = "Uncommon", art = "scroll", count = 11 },
	{ name = "Trait Crystal", rarity = "Legendary", art = "gem", count = 309 },
	{ name = "Gold Ticket", rarity = "Epic", art = "ticket", count = 5 },
}

return Family.define({
	key = "ItemsPage",
	title = "Items",
	accent = "items",
	defaults = {
		entries = ENTRIES,
		selectedIndex = 1,
		equippedIndex = 4,
		capacity = "24 Items",
		dockFilled = 3,
	},
	tileBadge = nil,
	stats = function(e)
		return {
			{ label = "Owned", value = "x" .. tostring(e.count), icon = "chest" },
			{ label = "Rarity", value = e.rarity, icon = "star" },
		}
	end,
	note = function(e)
		return e.use or "Used in crafting and evolutions."
	end,
	primary = { text = "Use", callback = "onUse", color = "primary" },
	secondary = { text = "Favourite", callback = "onFavourite", color = "cta" },
	danger = { text = "Delete", callback = "onDelete" },
	toolbar = {
		{ text = "New Folder", callback = "onNewFolder", color = "cta" },
		{ text = "Multi Delete", callback = "onMultiDelete", color = "danger" },
		{ text = "Filters", callback = "onFilters", color = "secondary" },
	},
	dock = { title = "Quick Slots", sub = "Items here show on your hotbar.", action = { text = "Auto Fill", callback = "onAutoFill" } },
	bar = {
		summary = function(_d)
			return "7 selected for delete"
		end,
		chips = { "Common", "Uncommon", "Rare", "Epic" },
		action = { text = "Delete Selected", callback = "onDeleteSelected", color = "danger" },
	},
	compareTitles = { current = "Pinned", selected = "Selected" },
})
