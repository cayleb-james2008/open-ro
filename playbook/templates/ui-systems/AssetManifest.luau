--[[ Image assets used by the ui-systems templates.

     Every PNG lives in ./assets (see assets/PROVENANCE.md for where each came
     from, with sha256 + prompts). Each of the 5 visual style templates (T1..T5)
     owns its OWN unique image-generated top-left header plaque and close badge —
     never one shared greyscale ribbon tinted to different colors. ]]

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
	"skill_sword_strike",
	"skill_crit_eye",
	"skill_lightning_bolt",
	"skill_flame_burst",
	"skill_shield_aegis",
	"skill_boots_haste",
	"skill_clover_luck",
	"skill_magnet_coins",
	"skill_crown_mastery",
	"skill_hourglass_cd",
	"skill_heart_vitality",
	"skill_vortex_ult",
	"skill_chest_loot",
	"skill_crystal_focus",
}

local icons = {}
for _, kind in ICON_KINDS do
	icons[kind] = entry("assets/icons/" .. kind .. ".png")
end

return {
	ICON_KINDS = ICON_KINDS,
	ui = {
		t1_header_plaque = entry("assets/ui/t1_header_plaque.png"),
		t1_close_badge = entry("assets/ui/t1_close_badge.png"),
		t1_hex_node = entry("assets/ui/t1_hex_node.png"),
		t2_header_plaque = entry("assets/ui/t2_header_plaque.png"),
		t2_close_badge = entry("assets/ui/t2_close_badge.png"),
		t2_hex_node = entry("assets/ui/t2_hex_node.png"),
		t2_pentagon_node = entry("assets/ui/t2_pentagon_node.png"),
		t3_header_plaque = entry("assets/ui/t3_header_plaque.png"),
		t3_close_badge = entry("assets/ui/t3_close_badge.png"),
		t3_hex_node = entry("assets/ui/t3_hex_node.png"),
		t4_header_plaque = entry("assets/ui/t4_header_plaque.png"),
		t4_close_badge = entry("assets/ui/t4_close_badge.png"),
		t4_hex_node = entry("assets/ui/t4_hex_node.png"),
		t4_pentagon_node = entry("assets/ui/t4_pentagon_node.png"),
		t5_header_plaque = entry("assets/ui/t5_header_plaque.png"),
		t5_close_badge = entry("assets/ui/t5_close_badge.png"),
		t5_hex_node = entry("assets/ui/t5_hex_node.png"),
		t5_octagon_node = entry("assets/ui/t5_octagon_node.png"),
	},
	icons = icons,
}
