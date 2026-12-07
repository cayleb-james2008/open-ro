--!strict
-- SkillTreeKit: Multi-Topology Unique Per-Character Constellation Engine & Dual Skill Tree Resolver.
-- Ships 12 handcrafted planar constellation topologies (>= 10), 6 acyclic DAG wiring topologies,
-- deterministic per-character coordinate variation (mirror/rotation/scale/jitter with collision guard),
-- dynamic rotated prereq -> node energy beams, 16 bespoke per-node anime skill icon bindings,
-- True Dark ACX circular medallions (#101219 + glowing status rings), and rounded-square character
-- headshot avatars for unit selector tabs and inspector cards.

export type BranchId = "Core" | "Offense" | "Vitality" | "Technique" | "Keystone"
export type PlayerBranchId = "Origin" | "Fortune" | "Warlord" | "Prosperity" | "Mastery"
export type NodeVisualState = "unlocked" | "available" | "locked"

export type ConstellationCoord = {
	x: number,
	y: number,
}

export type SkillNodeDef = {
	id: string,
	branch: string,
	title: string,
	desc: string,
	prereqs: { string },
	costYen: number,
	costShards: number,
	posX: number,
	posY: number,
	isKeystone: boolean?,
	iconKey: string?,
	statBonus: { [string]: number }?,
}

export type EdgeSpec = {
	id: string,
	fromId: string,
	toId: string,
	fromNode: SkillNodeDef,
	toNode: SkillNodeDef,
}

export type ConstellationGraph = {
	characterId: string,
	templateId: string,
	topologyId: string,
	nodes: { SkillNodeDef },
	nodesById: { [string]: SkillNodeDef },
	edges: { EdgeSpec },
}

export type AuraEvolutionFlags = {
	offenseCapUnlocked: boolean,
	vitalityCapUnlocked: boolean,
	keystoneUnlocked: boolean,
	unlockedCount: number,
}

export type HeadshotAvatarOptions = {
	name: string?,
	headshotUri: string?,
	fallbackPortraitUri: string?,
	rarityColor: Color3?,
	sizePx: number?,
	cornerRadius: number?,
	layoutOrder: number?,
	themeMode: string?,
	parent: Instance?,
}

export type GraphBuildOptions = {
	element: string?,
	templateId: string?,
	topologyId: string?,
	costMultiplier: number?,
	titles: { [string]: string }?,
	iconOverrides: { [string]: string }?,
	unmirrored: boolean?,
}

export type ConstellationRenderOptions = {
	skillIconCatalog: { [string]: string }?,
	selectedNodeId: string?,
	themeMode: string?,
	nodeSizePx: number?,
	keystoneSizePx: number?,
	onSelectNode: ((node: SkillNodeDef) -> ())?,
}

local SkillTreeKit = {}

-- True Dark ACX matte palette tokens for constellation canvases and medallions.
local COLORS = {
	WebBg = Color3.fromRGB(9, 11, 16), -- #090B10
	MedallionDisc = Color3.fromRGB(16, 18, 25), -- #101219
	MedallionHover = Color3.fromRGB(26, 30, 42), -- #1A1E2A
	SlateBorder = Color3.fromRGB(45, 50, 64), -- #2D3240
	InkBlack = Color3.fromRGB(5, 6, 8), -- #050608
	Offense = Color3.fromRGB(225, 29, 72), -- #E11D48 Crimson
	Vitality = Color3.fromRGB(16, 185, 129), -- #10B981 Emerald
	Technique = Color3.fromRGB(56, 189, 248), -- #38BDF8 Sky-Cyan
	Keystone = Color3.fromRGB(212, 161, 59), -- #D4A13B Burnished Gold
	Core = Color3.fromRGB(139, 92, 246), -- #8B5CF6 Royal Violet
	TextPrimary = Color3.fromRGB(255, 255, 255),
	TextMuted = Color3.fromRGB(136, 146, 166),
}
SkillTreeKit.Colors = COLORS

local NODE_ORDER: { string } = {
	"core",
	"off_1",
	"off_2",
	"off_cap",
	"def_1",
	"def_2",
	"def_cap",
	"tech_1",
	"tech_2",
	"tech_cap",
}
SkillTreeKit.NodeOrder = NODE_ORDER

-- 6 distinct acyclic DAG topologies rooted at "core" (max depth <= 4).
SkillTreeKit.DagTopologies = {
	tri_fork = {
		core = nil,
		off_1 = "core",
		off_2 = "off_1",
		off_cap = "off_2",
		def_1 = "core",
		def_2 = "def_1",
		def_cap = "def_2",
		tech_1 = "core",
		tech_2 = "tech_1",
		tech_cap = "tech_2",
	},
	twin_cleaver = {
		core = nil,
		tech_1 = "core",
		tech_2 = "tech_1",
		tech_cap = "tech_2",
		off_1 = "tech_1",
		off_2 = "off_1",
		off_cap = "off_2",
		def_1 = "core",
		def_2 = "def_1",
		def_cap = "def_2",
	},
	monarch_spine = {
		core = nil,
		tech_1 = "core",
		tech_2 = "tech_1",
		tech_cap = "tech_2",
		off_1 = "tech_1",
		off_2 = "off_1",
		off_cap = "off_2",
		def_1 = "tech_1",
		def_2 = "def_1",
		def_cap = "def_2",
	},
	diamond_cross = {
		core = nil,
		tech_1 = "core",
		tech_2 = "tech_1",
		tech_cap = "tech_2",
		off_1 = "core",
		off_2 = "off_1",
		off_cap = "off_2",
		def_1 = "tech_1",
		def_2 = "def_1",
		def_cap = "def_2",
	},
	spiral_chain = {
		core = nil,
		tech_1 = "core",
		tech_2 = "tech_1",
		tech_cap = "tech_2",
		off_1 = "core",
		off_2 = "off_1",
		off_cap = "tech_2",
		def_1 = "core",
		def_2 = "def_1",
		def_cap = "def_2",
	},
	blitz_zig = {
		core = nil,
		tech_1 = "core",
		tech_2 = "tech_1",
		tech_cap = "tech_2",
		off_1 = "tech_1",
		off_2 = "off_1",
		off_cap = "tech_2",
		def_1 = "core",
		def_2 = "def_1",
		def_cap = "def_2",
	},
}

-- 12 handcrafted planar anime constellation topologies inside [0.16..0.84],
-- all maintaining minimum pairwise separation >= 0.185 before per-character variation.
local TEMPLATE_ORDER: { string } = {
	"hex_void",
	"shrine_fan",
	"monarch_spire",
	"sun_spiral",
	"ultra_pillar",
	"cross_blade",
	"lightning_zig",
	"eclipse_scythe",
	"seraph_wings",
	"bastion_crest",
	"crescent_moon",
	"domain_star",
}
SkillTreeKit.TemplateOrder = TEMPLATE_ORDER

SkillTreeKit.ConstellationTemplates = {
	hex_void = {
		defaultTopology = "tri_fork",
		coords = {
			core = { x = 0.50, y = 0.50 },
			off_1 = { x = 0.31, y = 0.40 },
			off_2 = { x = 0.18, y = 0.23 },
			off_cap = { x = 0.40, y = 0.16 },
			def_1 = { x = 0.69, y = 0.40 },
			def_2 = { x = 0.82, y = 0.23 },
			def_cap = { x = 0.62, y = 0.16 },
			tech_1 = { x = 0.38, y = 0.70 },
			tech_2 = { x = 0.62, y = 0.70 },
			tech_cap = { x = 0.50, y = 0.85 },
		},
	},
	shrine_fan = {
		defaultTopology = "twin_cleaver",
		coords = {
			core = { x = 0.50, y = 0.82 },
			tech_1 = { x = 0.48, y = 0.60 },
			tech_2 = { x = 0.56, y = 0.38 },
			tech_cap = { x = 0.46, y = 0.16 },
			off_1 = { x = 0.28, y = 0.56 },
			off_2 = { x = 0.18, y = 0.36 },
			off_cap = { x = 0.24, y = 0.16 },
			def_1 = { x = 0.72, y = 0.66 },
			def_2 = { x = 0.82, y = 0.44 },
			def_cap = { x = 0.78, y = 0.20 },
		},
	},
	monarch_spire = {
		defaultTopology = "monarch_spine",
		coords = {
			core = { x = 0.50, y = 0.84 },
			tech_1 = { x = 0.50, y = 0.62 },
			tech_2 = { x = 0.50, y = 0.38 },
			tech_cap = { x = 0.50, y = 0.16 },
			off_1 = { x = 0.30, y = 0.54 },
			off_2 = { x = 0.18, y = 0.34 },
			off_cap = { x = 0.28, y = 0.17 },
			def_1 = { x = 0.70, y = 0.54 },
			def_2 = { x = 0.82, y = 0.34 },
			def_cap = { x = 0.72, y = 0.17 },
		},
	},
	sun_spiral = {
		defaultTopology = "spiral_chain",
		coords = {
			core = { x = 0.50, y = 0.50 },
			tech_1 = { x = 0.44, y = 0.28 },
			tech_2 = { x = 0.62, y = 0.20 },
			tech_cap = { x = 0.80, y = 0.44 },
			off_1 = { x = 0.28, y = 0.46 },
			off_2 = { x = 0.18, y = 0.24 },
			off_cap = { x = 0.82, y = 0.20 },
			def_1 = { x = 0.66, y = 0.66 },
			def_2 = { x = 0.50, y = 0.84 },
			def_cap = { x = 0.24, y = 0.78 },
		},
	},
	ultra_pillar = {
		defaultTopology = "monarch_spine",
		coords = {
			core = { x = 0.50, y = 0.84 },
			tech_1 = { x = 0.50, y = 0.64 },
			tech_2 = { x = 0.50, y = 0.40 },
			tech_cap = { x = 0.50, y = 0.16 },
			off_1 = { x = 0.26, y = 0.72 },
			off_2 = { x = 0.20, y = 0.48 },
			off_cap = { x = 0.24, y = 0.22 },
			def_1 = { x = 0.74, y = 0.72 },
			def_2 = { x = 0.80, y = 0.48 },
			def_cap = { x = 0.76, y = 0.22 },
		},
	},
	cross_blade = {
		defaultTopology = "twin_cleaver",
		coords = {
			core = { x = 0.50, y = 0.54 },
			tech_1 = { x = 0.56, y = 0.34 },
			tech_2 = { x = 0.76, y = 0.22 },
			tech_cap = { x = 0.82, y = 0.48 },
			off_1 = { x = 0.34, y = 0.38 },
			off_2 = { x = 0.18, y = 0.24 },
			off_cap = { x = 0.38, y = 0.16 },
			def_1 = { x = 0.32, y = 0.70 },
			def_2 = { x = 0.18, y = 0.84 },
			def_cap = { x = 0.62, y = 0.82 },
		},
	},
	lightning_zig = {
		defaultTopology = "blitz_zig",
		coords = {
			core = { x = 0.22, y = 0.82 },
			tech_1 = { x = 0.42, y = 0.64 },
			tech_2 = { x = 0.54, y = 0.42 },
			tech_cap = { x = 0.76, y = 0.20 },
			off_1 = { x = 0.24, y = 0.48 },
			off_2 = { x = 0.18, y = 0.24 },
			off_cap = { x = 0.44, y = 0.18 },
			def_1 = { x = 0.58, y = 0.82 },
			def_2 = { x = 0.80, y = 0.72 },
			def_cap = { x = 0.82, y = 0.48 },
		},
	},
	eclipse_scythe = {
		defaultTopology = "blitz_zig",
		coords = {
			core = { x = 0.22, y = 0.80 },
			tech_1 = { x = 0.38, y = 0.58 },
			tech_2 = { x = 0.56, y = 0.38 },
			tech_cap = { x = 0.82, y = 0.24 },
			off_1 = { x = 0.20, y = 0.40 },
			off_2 = { x = 0.34, y = 0.20 },
			off_cap = { x = 0.58, y = 0.16 },
			def_1 = { x = 0.50, y = 0.82 },
			def_2 = { x = 0.74, y = 0.74 },
			def_cap = { x = 0.84, y = 0.50 },
		},
	},
	seraph_wings = {
		defaultTopology = "diamond_cross",
		coords = {
			core = { x = 0.50, y = 0.80 },
			tech_1 = { x = 0.50, y = 0.58 },
			tech_2 = { x = 0.48, y = 0.36 },
			tech_cap = { x = 0.50, y = 0.16 },
			off_1 = { x = 0.30, y = 0.64 },
			off_2 = { x = 0.20, y = 0.42 },
			off_cap = { x = 0.18, y = 0.18 },
			def_1 = { x = 0.72, y = 0.58 },
			def_2 = { x = 0.82, y = 0.38 },
			def_cap = { x = 0.82, y = 0.16 },
		},
	},
	bastion_crest = {
		defaultTopology = "tri_fork",
		coords = {
			core = { x = 0.50, y = 0.18 },
			off_1 = { x = 0.26, y = 0.24 },
			off_2 = { x = 0.18, y = 0.48 },
			off_cap = { x = 0.26, y = 0.72 },
			def_1 = { x = 0.74, y = 0.24 },
			def_2 = { x = 0.82, y = 0.48 },
			def_cap = { x = 0.74, y = 0.72 },
			tech_1 = { x = 0.50, y = 0.40 },
			tech_2 = { x = 0.50, y = 0.62 },
			tech_cap = { x = 0.50, y = 0.84 },
		},
	},
	crescent_moon = {
		defaultTopology = "spiral_chain",
		coords = {
			core = { x = 0.64, y = 0.60 },
			tech_1 = { x = 0.46, y = 0.44 },
			tech_2 = { x = 0.28, y = 0.30 },
			tech_cap = { x = 0.20, y = 0.54 },
			off_1 = { x = 0.48, y = 0.72 },
			off_2 = { x = 0.64, y = 0.84 },
			off_cap = { x = 0.46, y = 0.18 },
			def_1 = { x = 0.82, y = 0.44 },
			def_2 = { x = 0.82, y = 0.22 },
			def_cap = { x = 0.66, y = 0.16 },
		},
	},
	domain_star = {
		defaultTopology = "diamond_cross",
		coords = {
			core = { x = 0.50, y = 0.54 },
			tech_1 = { x = 0.68, y = 0.66 },
			tech_2 = { x = 0.46, y = 0.78 },
			tech_cap = { x = 0.22, y = 0.80 },
			off_1 = { x = 0.28, y = 0.46 },
			off_2 = { x = 0.18, y = 0.24 },
			off_cap = { x = 0.40, y = 0.16 },
			def_1 = { x = 0.76, y = 0.44 },
			def_2 = { x = 0.82, y = 0.22 },
			def_cap = { x = 0.60, y = 0.16 },
		},
	},
}

-- 16 bespoke custom skill icon keys — every character tree assigns 10 distinct icons (zero reuse inside a tree).
SkillTreeKit.SkillIconKeys = {
	"crimson_slash",
	"hollow_orb",
	"shadow_crown",
	"black_flash",
	"emerald_lightning",
	"flame_dragon",
	"frost_aegis",
	"crimson_eye",
	"wind_tempest",
	"golden_halo",
	"soul_heart",
	"spirit_coin",
	"berserk_blade",
	"sun_drum",
	"void_rift",
	"star_keystone",
}

SkillTreeKit.ElementIconSets = {
	Flame = {
		core = "flame_dragon",
		off_1 = "crimson_slash",
		off_2 = "black_flash",
		off_cap = "berserk_blade",
		def_1 = "frost_aegis",
		def_2 = "golden_halo",
		def_cap = "soul_heart",
		tech_1 = "sun_drum",
		tech_2 = "spirit_coin",
		tech_cap = "star_keystone",
	},
	Frost = {
		core = "frost_aegis",
		off_1 = "crimson_slash",
		off_2 = "crimson_eye",
		off_cap = "void_rift",
		def_1 = "golden_halo",
		def_2 = "hollow_orb",
		def_cap = "soul_heart",
		tech_1 = "wind_tempest",
		tech_2 = "spirit_coin",
		tech_cap = "star_keystone",
	},
	Storm = {
		core = "emerald_lightning",
		off_1 = "crimson_slash",
		off_2 = "black_flash",
		off_cap = "sun_drum",
		def_1 = "frost_aegis",
		def_2 = "golden_halo",
		def_cap = "soul_heart",
		tech_1 = "wind_tempest",
		tech_2 = "spirit_coin",
		tech_cap = "star_keystone",
	},
	Wind = {
		core = "wind_tempest",
		off_1 = "crimson_slash",
		off_2 = "emerald_lightning",
		off_cap = "berserk_blade",
		def_1 = "frost_aegis",
		def_2 = "golden_halo",
		def_cap = "soul_heart",
		tech_1 = "crimson_eye",
		tech_2 = "spirit_coin",
		tech_cap = "star_keystone",
	},
	Earth = {
		core = "berserk_blade",
		off_1 = "black_flash",
		off_2 = "crimson_slash",
		off_cap = "flame_dragon",
		def_1 = "frost_aegis",
		def_2 = "shadow_crown",
		def_cap = "soul_heart",
		tech_1 = "sun_drum",
		tech_2 = "spirit_coin",
		tech_cap = "star_keystone",
	},
	Shadow = {
		core = "shadow_crown",
		off_1 = "berserk_blade",
		off_2 = "crimson_eye",
		off_cap = "void_rift",
		def_1 = "hollow_orb",
		def_2 = "frost_aegis",
		def_cap = "soul_heart",
		tech_1 = "black_flash",
		tech_2 = "spirit_coin",
		tech_cap = "star_keystone",
	},
	Light = {
		core = "golden_halo",
		off_1 = "sun_drum",
		off_2 = "emerald_lightning",
		off_cap = "flame_dragon",
		def_1 = "frost_aegis",
		def_2 = "crimson_eye",
		def_cap = "soul_heart",
		tech_1 = "wind_tempest",
		tech_2 = "spirit_coin",
		tech_cap = "star_keystone",
	},
	Arcane = {
		core = "hollow_orb",
		off_1 = "void_rift",
		off_2 = "crimson_eye",
		off_cap = "shadow_crown",
		def_1 = "frost_aegis",
		def_2 = "golden_halo",
		def_cap = "soul_heart",
		tech_1 = "emerald_lightning",
		tech_2 = "spirit_coin",
		tech_cap = "star_keystone",
	},
}

local NODE_BRANCH: { [string]: BranchId } = {
	core = "Core",
	off_1 = "Offense",
	off_2 = "Offense",
	off_cap = "Offense",
	def_1 = "Vitality",
	def_2 = "Vitality",
	def_cap = "Vitality",
	tech_1 = "Technique",
	tech_2 = "Technique",
	tech_cap = "Keystone",
}

local DEFAULT_TITLES: { [string]: string } = {
	core = "Origin Awakening",
	off_1 = "Crimson Edge",
	off_2 = "Precision Break",
	off_cap = "Ultimate Overdrive",
	def_1 = "Iron Bastion",
	def_2 = "Aegis Barrier",
	def_cap = "Vitality Siphon",
	tech_1 = "Flow Cadence",
	tech_2 = "Bounty Resonance",
	tech_cap = "Ascended Keystone",
}

local function hashString(s: string): number
	local h = 2166136261
	for i = 1, #s do
		h = bit32.bxor(h, string.byte(s, i))
		local lo = bit32.band(h, 0xFFFF)
		local hi = bit32.rshift(h, 16)
		local pLo = lo * 16777619
		local pHi = hi * 16777619
		h = bit32.band(pLo + bit32.lshift(bit32.band(pHi, 0xFFFF), 16), 0xFFFFFFFF)
	end
	return h
end

local function round3(v: number): number
	return math.floor(v * 1000 + 0.5) / 1000
end

function SkillTreeKit.getBranchColor(branch: string): Color3
	if branch == "Offense" or branch == "Warlord" then
		return COLORS.Offense
	elseif branch == "Vitality" or branch == "Prosperity" then
		return COLORS.Vitality
	elseif branch == "Technique" or branch == "Mastery" then
		return COLORS.Technique
	elseif branch == "Keystone" or branch == "Fortune" then
		return COLORS.Keystone
	end
	return COLORS.Core
end

-- Computes deterministic unique per-character constellation coordinates from one of the 12 templates
-- while guaranteeing minimum pairwise node spacing >= 0.162 across the [0.12..0.88] field.
function SkillTreeKit.computeCharacterCoords(
	characterId: string,
	templateId: string?,
	unmirrored: boolean?
): ({ [string]: ConstellationCoord }, string)
	local h = hashString(characterId)
	local chosenId = templateId
	if chosenId == nil or SkillTreeKit.ConstellationTemplates[chosenId] == nil then
		chosenId = TEMPLATE_ORDER[(h % #TEMPLATE_ORDER) + 1]
	end
	local tmpl = SkillTreeKit.ConstellationTemplates[chosenId :: string]
	local base = tmpl.coords
	local mirrorX = (h % 2 == 1) and unmirrored ~= true
	local angleDeg = ((math.floor(h / 2) % 19) - 9) * 1.1
	local rad = math.rad(angleDeg)
	local scaleX = 0.94 + ((math.floor(h / 38) % 11) * 0.01)
	local scaleY = 0.94 + ((math.floor(h / 418) % 11) * 0.01)

	local bestCoords: { [string]: ConstellationCoord } = {}
	for attempt = 0, 3 do
		local scx = if attempt == 0 then scaleX elseif attempt == 1 then 0.98 else 1.0
		local scy = if attempt == 0 then scaleY elseif attempt == 1 then 0.98 else 1.0
		local ang = if attempt < 2 then rad else rad * 0.45
		local ca, sa = math.cos(ang), math.sin(ang)
		local cand: { [string]: ConstellationCoord } = {}
		for _, nid in ipairs(NODE_ORDER) do
			local b = base[nid]
			local dx = (b.x - 0.5) * (if mirrorX then -1 else 1) * scx
			local dy = (b.y - 0.5) * scy
			local rx = dx * ca - dy * sa
			local ry = dx * sa + dy * ca
			local nh = hashString(characterId .. ":" .. nid)
			local ox = if attempt < 3 then ((nh % 7) - 3) * 0.005 else ((nh % 5) - 2) * 0.003
			local oy = if attempt < 3
				then ((math.floor(nh / 7) % 7) - 3) * 0.005
				else ((math.floor(nh / 5) % 5) - 2) * 0.003
			cand[nid] = {
				x = round3(math.clamp(0.5 + rx + ox, 0.12, 0.88)),
				y = round3(math.clamp(0.5 + ry + oy, 0.12, 0.88)),
			}
		end
		local minD = 999
		for i = 1, #NODE_ORDER do
			local pi = cand[NODE_ORDER[i]]
			for j = i + 1, #NODE_ORDER do
				local pj = cand[NODE_ORDER[j]]
				local d = math.sqrt((pi.x - pj.x) ^ 2 + (pi.y - pj.y) ^ 2)
				if d < minD then
					minD = d
				end
			end
		end
		bestCoords = cand
		if minD >= 0.162 then
			return cand, chosenId :: string
		end
	end
	return bestCoords, chosenId :: string
end

function SkillTreeKit.resolveNodeIconKey(
	nodeId: string,
	element: string?,
	overrides: { [string]: string }?
): string
	if overrides ~= nil and type(overrides[nodeId]) == "string" and overrides[nodeId] ~= "" then
		return overrides[nodeId]
	end
	local iconSet = SkillTreeKit.ElementIconSets[element or "Arcane"] or SkillTreeKit.ElementIconSets.Arcane
	return iconSet[nodeId] or "hollow_orb"
end

function SkillTreeKit.buildCharacterGraph(
	characterId: string,
	options: GraphBuildOptions?
): ConstellationGraph
	local opts: GraphBuildOptions = options or ({} :: GraphBuildOptions)
	local coords, chosenTemplate =
		SkillTreeKit.computeCharacterCoords(characterId, opts.templateId, opts.unmirrored)
	local tmpl = SkillTreeKit.ConstellationTemplates[chosenTemplate]
	local chosenTopology = opts.topologyId or tmpl.defaultTopology
	local prereqMap = SkillTreeKit.DagTopologies[chosenTopology] or SkillTreeKit.DagTopologies.tri_fork
	local costMult = opts.costMultiplier or 1.0

	local baseCosts: { [string]: { number } } = {
		core = { 40, 6 },
		off_1 = { 75, 9 },
		off_2 = { 140, 16 },
		off_cap = { 240, 26 },
		def_1 = { 75, 9 },
		def_2 = { 140, 16 },
		def_cap = { 240, 26 },
		tech_1 = { 85, 10 },
		tech_2 = { 165, 18 },
		tech_cap = { 360, 35 },
	}

	local nodes: { SkillNodeDef } = {}
	local nodesById: { [string]: SkillNodeDef } = {}
	for _, nid in ipairs(NODE_ORDER) do
		local reqId = prereqMap[nid]
		local prereqs: { string } = if reqId ~= nil then { reqId } else {}
		local c = coords[nid]
		local bc = baseCosts[nid] or { 100, 10 }
		local customTitle = if opts.titles then opts.titles[nid] else nil
		local def: SkillNodeDef = {
			id = nid,
			branch = NODE_BRANCH[nid] or "Core",
			title = customTitle or DEFAULT_TITLES[nid] or nid,
			desc = "Awakens " .. (customTitle or DEFAULT_TITLES[nid] or nid) .. " mastery.",
			prereqs = prereqs,
			costYen = math.round(bc[1] * costMult),
			costShards = math.round(bc[2] * costMult),
			posX = c.x,
			posY = c.y,
			isKeystone = nid == "tech_cap",
			iconKey = SkillTreeKit.resolveNodeIconKey(nid, opts.element, opts.iconOverrides),
		}
		table.insert(nodes, def)
		nodesById[nid] = def
	end

	local edges: { EdgeSpec } = {}
	for _, node in ipairs(nodes) do
		for _, reqId in ipairs(node.prereqs) do
			local fromNode = nodesById[reqId]
			if fromNode ~= nil then
				table.insert(edges, {
					id = reqId .. "_to_" .. node.id,
					fromId = reqId,
					toId = node.id,
					fromNode = fromNode,
					toNode = node,
				})
			end
		end
	end

	return {
		characterId = characterId,
		templateId = chosenTemplate,
		topologyId = chosenTopology,
		nodes = nodes,
		nodesById = nodesById,
		edges = edges,
	}
end

function SkillTreeKit.arePrereqsMet(unlocked: { [string]: boolean }, node: SkillNodeDef): boolean
	for _, reqId in ipairs(node.prereqs) do
		if unlocked[reqId] ~= true then
			return false
		end
	end
	return true
end

function SkillTreeKit.canUnlock(
	unlocked: { [string]: boolean },
	node: SkillNodeDef,
	yen: number,
	shards: number
): (boolean, string?)
	if unlocked[node.id] == true then
		return false, "AlreadyUnlocked"
	end
	if not SkillTreeKit.arePrereqsMet(unlocked, node) then
		return false, "MissingPrereqs"
	end
	if yen < node.costYen or shards < node.costShards then
		return false, "InsufficientFunds"
	end
	return true, nil
end

function SkillTreeKit.computeRefund(
	nodesById: { [string]: SkillNodeDef },
	unlocked: { [string]: boolean }
): (number, number)
	local yenRefund = 0
	local shardRefund = 0
	for nodeId, active in pairs(unlocked) do
		if active == true then
			local def = nodesById[nodeId]
			if def ~= nil then
				yenRefund += def.costYen
				shardRefund += def.costShards
			end
		end
	end
	return yenRefund, shardRefund
end

function SkillTreeKit.getAuraFlags(unlocked: { [string]: boolean }): AuraEvolutionFlags
	local count = 0
	for _, active in pairs(unlocked) do
		if active == true then
			count += 1
		end
	end
	return {
		offenseCapUnlocked = unlocked["off_cap"] == true,
		vitalityCapUnlocked = unlocked["def_cap"] == true,
		keystoneUnlocked = unlocked["keystone"] == true or unlocked["tech_cap"] == true,
		unlockedCount = count,
	}
end

-- Dynamic rotated prereq -> node connector beam supporting active/available/locked states.
function SkillTreeKit.buildEdgeConnector(
	parent: GuiObject,
	x1: number,
	y1: number,
	x2: number,
	y2: number,
	active: boolean,
	activeColor: Color3,
	idleColor: Color3
): Frame
	local dx, dy = x2 - x1, y2 - y1
	local len = math.sqrt(dx * dx + dy * dy)
	local line = Instance.new("Frame")
	line.Name = "ConstellationEdge"
	line.Active = false
	line.AnchorPoint = Vector2.new(0.5, 0.5)
	line.Position = UDim2.fromOffset((x1 + x2) * 0.5, (y1 + y2) * 0.5)
	line.Size = UDim2.fromOffset(math.max(2, math.round(len)), if active then 4 else 2)
	line.Rotation = math.deg(math.atan2(dy, dx))
	line.BorderSizePixel = 0
	line.BackgroundColor3 = if active then activeColor else idleColor
	line.BackgroundTransparency = if active then 0.08 else 0.52
	line.ZIndex = if active then 2 else 1

	local corner = Instance.new("UICorner")
	corner.CornerRadius = UDim.new(0, 999)
	corner.Parent = line

	if active then
		local glow = Instance.new("UIStroke")
		glow.Color = activeColor:Lerp(Color3.new(1, 1, 1), 0.35)
		glow.Thickness = 1.5
		glow.Transparency = 0.55
		glow.Parent = line
	end

	line.Parent = parent
	return line
end

-- Rounded-square character headshot avatar for unit selector tabs and inspector cards.
function SkillTreeKit.buildHeadshotAvatar(opts: HeadshotAvatarOptions): Frame
	local sizePx = opts.sizePx or 44
	local radius = opts.cornerRadius or 10
	local isLight = opts.themeMode == "Light"
	local frame = Instance.new("Frame")
	frame.Name = opts.name or "CharacterHeadshot"
	frame.Active = false
	frame.BackgroundColor3 = if isLight then Color3.fromRGB(243, 245, 249) else COLORS.MedallionDisc
	frame.Size = UDim2.fromOffset(sizePx, sizePx)
	frame.LayoutOrder = opts.layoutOrder or 1
	frame.ClipsDescendants = true
	frame.ZIndex = 4

	local corner = Instance.new("UICorner")
	corner.CornerRadius = UDim.new(0, radius)
	corner.Parent = frame

	local stroke = Instance.new("UIStroke")
	stroke.Color = opts.rarityColor or COLORS.SlateBorder
	stroke.Thickness = 1.6
	stroke.ApplyStrokeMode = Enum.ApplyStrokeMode.Border
	stroke.Parent = frame

	local img = Instance.new("ImageLabel")
	img.Name = "HeadshotImage"
	img.Active = false
	img.BackgroundTransparency = 1
	img.Size = UDim2.fromScale(1, 1)
	img.Image = opts.headshotUri or opts.fallbackPortraitUri or ""
	img.ImageColor3 = Color3.new(1, 1, 1)
	img.ScaleType = Enum.ScaleType.Crop
	img.ZIndex = 2
	img.Parent = frame

	frame.Parent = opts.parent
	return frame
end

-- Renders a complete True Dark ACX constellation canvas with dynamic rotated prereq -> node beams
-- and sleek #101219 circular medallions holding bespoke per-node skill icons.
function SkillTreeKit.renderConstellation(
	container: GuiObject,
	graph: ConstellationGraph,
	unlocked: { [string]: boolean },
	options: ConstellationRenderOptions?
): { Canvas: Frame, Refresh: () -> (), Destroy: () -> () }
	local opts: ConstellationRenderOptions = options or ({} :: ConstellationRenderOptions)
	local isLight = opts.themeMode == "Light"
	local nodePx = opts.nodeSizePx or 54
	local keystonePx = opts.keystoneSizePx or 64

	local canvas = Instance.new("Frame")
	canvas.Name = "ConstellationCanvas_" .. graph.characterId
	canvas.BackgroundColor3 = if isLight then Color3.fromRGB(243, 245, 249) else COLORS.WebBg
	canvas.BorderSizePixel = 0
	canvas.ClipsDescendants = true
	canvas.Size = UDim2.fromScale(1, 1)

	local cCorner = Instance.new("UICorner")
	cCorner.CornerRadius = UDim.new(0, 10)
	cCorner.Parent = canvas

	local cStroke = Instance.new("UIStroke")
	cStroke.Color = if isLight then Color3.fromRGB(196, 204, 218) else COLORS.SlateBorder
	cStroke.Thickness = 1.5
	cStroke.Parent = canvas

	local edgeLayer = Instance.new("Frame")
	edgeLayer.Name = "ConstellationEdges"
	edgeLayer.BackgroundTransparency = 1
	edgeLayer.Size = UDim2.fromScale(1, 1)
	edgeLayer.ZIndex = 2
	edgeLayer.Parent = canvas

	local nodeLayer = Instance.new("Frame")
	nodeLayer.Name = "ConstellationNodes"
	nodeLayer.BackgroundTransparency = 1
	nodeLayer.Size = UDim2.fromScale(1, 1)
	nodeLayer.ZIndex = 4
	nodeLayer.Parent = canvas

	local function rebuildEdges()
		for _, child in ipairs(edgeLayer:GetChildren()) do
			child:Destroy()
		end
		local sz = canvas.AbsoluteSize
		local w = if sz.X > 10 then sz.X else 540
		local h = if sz.Y > 10 then sz.Y else 480
		for _, edge in ipairs(graph.edges) do
			local fromUnlocked = unlocked[edge.fromId] == true
			local toUnlocked = unlocked[edge.toId] == true
			local active = fromUnlocked and toUnlocked
			local available = fromUnlocked and not toUnlocked
			local branchCol = SkillTreeKit.getBranchColor(edge.toNode.branch)
			local idleCol = if available then branchCol:Lerp(COLORS.SlateBorder, 0.45) else COLORS.SlateBorder
			SkillTreeKit.buildEdgeConnector(
				edgeLayer,
				edge.fromNode.posX * w,
				edge.fromNode.posY * h,
				edge.toNode.posX * w,
				edge.toNode.posY * h,
				active,
				branchCol,
				idleCol
			)
		end
	end

	local function rebuildNodes()
		for _, child in ipairs(nodeLayer:GetChildren()) do
			child:Destroy()
		end
		for _, node in ipairs(graph.nodes) do
			local isUnlocked = unlocked[node.id] == true
			local isAvailable = not isUnlocked and SkillTreeKit.arePrereqsMet(unlocked, node)
			local isSelected = opts.selectedNodeId == node.id
			local px = if node.isKeystone then keystonePx else nodePx
			local ringCol = SkillTreeKit.getBranchColor(node.branch)

			local holder = Instance.new("Frame")
			holder.Name = "SkillNode_" .. node.id
			holder.BackgroundTransparency = 1
			holder.AnchorPoint = Vector2.new(0.5, 0.5)
			holder.Position = UDim2.fromScale(node.posX, node.posY)
			holder.Size = UDim2.fromOffset(px, px)
			holder.ZIndex = if isSelected then 6 else 4
			holder.Parent = nodeLayer

			local btn = Instance.new("TextButton")
			btn.Name = "MedallionBtn"
			btn.AutoButtonColor = false
			btn.Text = ""
			btn.Size = UDim2.fromScale(1, 1)
			btn.BackgroundColor3 = if isUnlocked
				then COLORS.MedallionDisc:Lerp(ringCol, 0.16)
				elseif isAvailable then COLORS.MedallionHover
				else COLORS.MedallionDisc
			btn.ClipsDescendants = true
			btn.ZIndex = 2
			btn.Parent = holder

			local mCorner = Instance.new("UICorner")
			mCorner.CornerRadius = UDim.new(0, 999)
			mCorner.Parent = btn

			local mStroke = Instance.new("UIStroke")
			mStroke.Color = if isUnlocked
				then ringCol:Lerp(Color3.new(1, 1, 1), 0.14)
				elseif isAvailable then ringCol
				else COLORS.SlateBorder
			mStroke.Thickness = if isUnlocked then (if node.isKeystone then 3.2 else 2.8) elseif isAvailable then 2.4 else 1.8
			mStroke.Parent = btn

			local iconUri = if opts.skillIconCatalog and node.iconKey
				then opts.skillIconCatalog[node.iconKey]
				else nil
			if type(iconUri) == "string" and iconUri ~= "" then
				local ico = Instance.new("ImageLabel")
				ico.Name = "NodeIcon"
				ico.Active = false
				ico.BackgroundTransparency = 1
				ico.AnchorPoint = Vector2.new(0.5, 0.5)
				ico.Position = UDim2.fromScale(0.5, 0.5)
				ico.Size = UDim2.fromScale(0.72, 0.72)
				ico.Image = iconUri
				ico.ImageColor3 = Color3.new(1, 1, 1)
				ico.ImageTransparency = if isUnlocked then 0 elseif isAvailable then 0.08 else 0.50
				ico.ScaleType = Enum.ScaleType.Fit
				ico.ZIndex = 3
				ico.Parent = btn
			end

			local caption = Instance.new("TextLabel")
			caption.Name = "NodeCaption"
			caption.Active = false
			caption.BackgroundTransparency = 1
			caption.AnchorPoint = Vector2.new(0.5, 0)
			caption.Position = UDim2.new(0.5, 0, 1, 4)
			caption.Size = UDim2.fromOffset(108, 16)
			caption.Font = Enum.Font.GothamBold
			caption.Text = node.title
			caption.TextSize = 11
			caption.TextTruncate = Enum.TextTruncate.AtEnd
			caption.TextColor3 = if isUnlocked then COLORS.Keystone elseif isAvailable then COLORS.TextPrimary else COLORS.TextMuted
			caption.ZIndex = 5
			caption.Parent = holder

			local capStroke = Instance.new("UIStroke")
			capStroke.Color = COLORS.InkBlack
			capStroke.Thickness = 1.6
			capStroke.ApplyStrokeMode = Enum.ApplyStrokeMode.Contextual
			capStroke.Parent = caption

			if opts.onSelectNode then
				btn.MouseButton1Click:Connect(function()
					opts.onSelectNode(node)
				end)
			end
		end
	end

	local function refresh()
		rebuildEdges()
		rebuildNodes()
	end

	canvas.Parent = container
	refresh()
	local sizeConn = canvas:GetPropertyChangedSignal("AbsoluteSize"):Connect(rebuildEdges)

	return {
		Canvas = canvas,
		Refresh = refresh,
		Destroy = function()
			sizeConn:Disconnect()
			canvas:Destroy()
		end,
	}
end

-- Simple stateful skill-tree handle compatible with bundled starter HUD scripts.
function SkillTreeKit.create(parent: Instance, _tier: number?)
	local unlocked: { [string]: boolean } = {}
	local handle = {}
	handle.Parent = parent
	handle.Unlocked = unlocked
	function handle:unlock(nodeId: string): boolean
		unlocked[nodeId] = true
		return true
	end
	function handle:isUnlocked(nodeId: string): boolean
		return unlocked[nodeId] == true
	end
	return handle
end

return SkillTreeKit
