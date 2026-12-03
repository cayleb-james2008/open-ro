--!strict
--[[
	MaterialVariantsKit
	Installs and applies modular Roblox MaterialService architectural PBR MaterialVariants:
	  - StoneAshlar
	  - RoofShingles
	  - WeatheredTimber
	  - WarmPlaster
	  - CobblestonePath
	Designed to pair with trimmed studio parts and recessed Neon windows rather than
	stretched >15-stud neural mesh scans.
]]

local MaterialService = game:GetService("MaterialService")

export type VariantPbrMaps = {
	colorMap: string?,
	normalMap: string?,
	roughnessMap: string?,
	metalnessMap: string?,
	studsPerTile: number?,
}

export type VariantSpec = {
	name: string,
	baseMaterial: Enum.Material,
	materialPattern: Enum.MaterialPattern,
	defaultStudsPerTile: number,
}

local MaterialVariantsKit = {}

MaterialVariantsKit.SPECS = {
	StoneAshlar = {
		name = "StoneAshlar",
		baseMaterial = Enum.Material.Brick,
		materialPattern = Enum.MaterialPattern.Regular,
		defaultStudsPerTile = 8,
	},
	RoofShingles = {
		name = "RoofShingles",
		baseMaterial = Enum.Material.Slate,
		materialPattern = Enum.MaterialPattern.Regular,
		defaultStudsPerTile = 6,
	},
	WeatheredTimber = {
		name = "WeatheredTimber",
		baseMaterial = Enum.Material.WoodPlanks,
		materialPattern = Enum.MaterialPattern.Regular,
		defaultStudsPerTile = 6,
	},
	WarmPlaster = {
		name = "WarmPlaster",
		baseMaterial = Enum.Material.Plaster,
		materialPattern = Enum.MaterialPattern.Organic,
		defaultStudsPerTile = 10,
	},
	CobblestonePath = {
		name = "CobblestonePath",
		baseMaterial = Enum.Material.Cobblestone,
		materialPattern = Enum.MaterialPattern.Organic,
		defaultStudsPerTile = 7,
	},
} :: { [string]: VariantSpec }

local function applyMaps(variant: MaterialVariant, maps: VariantPbrMaps?)
	if maps == nil then
		return
	end
	if maps.colorMap and maps.colorMap ~= "" then
		variant.ColorMap = maps.colorMap
	end
	if maps.normalMap and maps.normalMap ~= "" then
		variant.NormalMap = maps.normalMap
	end
	if maps.roughnessMap and maps.roughnessMap ~= "" then
		variant.RoughnessMap = maps.roughnessMap
	end
	if maps.metalnessMap and maps.metalnessMap ~= "" then
		variant.MetalnessMap = maps.metalnessMap
	end
	if maps.studsPerTile and maps.studsPerTile > 0 then
		variant.StudsPerTile = maps.studsPerTile
	end
end

function MaterialVariantsKit.Install(overrides: { [string]: VariantPbrMaps }?): { [string]: MaterialVariant }
	pcall(function()
		MaterialService.Use2022Materials = true
	end)

	local installed: { [string]: MaterialVariant } = {}
	for variantName, spec in pairs(MaterialVariantsKit.SPECS) do
		local existing = MaterialService:FindFirstChild(variantName)
		local variant: MaterialVariant
		if existing and existing:IsA("MaterialVariant") then
			variant = existing
		else
			variant = Instance.new("MaterialVariant")
			variant.Name = spec.name
			variant.Parent = MaterialService
		end

		variant.BaseMaterial = spec.baseMaterial
		variant.MaterialPattern = spec.materialPattern
		variant.StudsPerTile = spec.defaultStudsPerTile

		if overrides and overrides[variantName] then
			applyMaps(variant, overrides[variantName])
		end

		installed[variantName] = variant
	end

	return installed
end

function MaterialVariantsKit.Apply(target: Instance, variantName: string, fallbackColor: Color3?)
	local spec = MaterialVariantsKit.SPECS[variantName]
	if spec == nil then
		warn("[MaterialVariantsKit] Unknown MaterialVariant: " .. variantName)
		return
	end

	local function stylePart(part: BasePart)
		part.Material = spec.baseMaterial
		part.MaterialVariant = spec.name
		if fallbackColor then
			part.Color = fallbackColor
		end
	end

	if target:IsA("BasePart") then
		stylePart(target)
	else
		for _, desc in ipairs(target:GetDescendants()) do
			if desc:IsA("BasePart") then
				stylePart(desc)
			end
		end
	end
end

return MaterialVariantsKit
