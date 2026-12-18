--[[ Image assets used by the ui-systems templates.

     Every PNG lives in ./assets (see assets/PROVENANCE.md for where each came
     from). Roblox cannot load files from the repo, so each game uploads the PNGs
     it uses (Creator Hub or Open Cloud) and either fills `id` here in its own copy
     or passes `theme.assetIds = { header_ribbon = "rbxassetid://...", gem = ... }`.
     An empty id leaves the ImageLabel blank in game; previews read `src`. ]]

local function entry(src: string): { src: string, id: string }
	return { src = src, id = "" }
end

local ICON_KINDS = {
	"item",
	"gem",
	"crystal",
	"potion",
	"key",
	"scroll",
	"currency",
	"coin",
	"goldbar",
	"pack",
	"card",
	"chest",
	"ticket",
	"trophy",
	"lock",
	"star",
	"avatar",
	"unit",
	"creature",
	"boss",
}

local icons = {}
for _, kind in ICON_KINDS do
	icons[kind] = entry("assets/icons/" .. kind .. ".png")
end

return {
	ICON_KINDS = ICON_KINDS,
	ui = {
		header_ribbon = entry("assets/ui/header_ribbon.png"),
		header_ribbon_rim = entry("assets/ui/header_ribbon_rim.png"),
		close_badge = entry("assets/ui/close_badge.png"),
	},
	icons = icons,
}
