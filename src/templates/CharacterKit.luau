--!strict
--[[
	CharacterKit
	Puts an Open-Ro character together in Studio from the pieces that
	scripts/roblox_character.py exported: the R15 body, layered clothing and rigid props.

	Import first (see skills/openro-quality/roblox-character-kit/SKILL.md, "In Studio"):
	  - {Name}_Body.fbx with the 3D Importer as an R15 rig (cages come in as WrapTargets).
	  - each garment FBX with the 3D Importer; its _InnerCage/_OuterCage become a WrapLayer.
	  - each prop FBX with the 3D Importer as a plain MeshPart.
	Put the garment and prop MeshParts in one folder, then:

	  local kit = require(path.to.CharacterKit)
	  local data = require(path.to.Brannoc_Kit)       -- written next to the FBX files
	  kit.Assemble(workspace.Brannoc, workspace.BrannocPieces, data)

	Every garment and prop becomes its own Accessory, so any of them can be taken off,
	swapped or worn by another Open-Ro body (all Open-Ro bodies share one cage layout).
]]

export type PieceData = {
	name: string,
	attachment: string,
	handleAttachment: Vector3,
	accessoryType: string?,
}

export type KitData = {
	name: string,
	garments: { PieceData },
	props: { PieceData },
}

local CharacterKit = {}

local function findMesh(folder: Instance, name: string): MeshPart?
	local direct = folder:FindFirstChild(name, true)
	if direct and direct:IsA("MeshPart") then
		return direct
	end
	for _, d in folder:GetDescendants() do
		if d:IsA("MeshPart") and string.find(d.Name, name, 1, true) then
			return d
		end
	end
	return nil
end

local function makeAccessory(mesh: MeshPart, piece: PieceData, layered: boolean): Accessory
	local acc = Instance.new("Accessory")
	acc.Name = piece.name
	if piece.accessoryType then
		local ok, kind = pcall(function()
			return (Enum.AccessoryType :: any)[piece.accessoryType]
		end)
		if ok and kind then
			acc.AccessoryType = kind
		end
	end
	local handle = mesh:Clone()
	handle.Name = "Handle"
	handle.Anchored = false
	handle.CanCollide = false
	handle.Massless = true
	local att = Instance.new("Attachment")
	att.Name = piece.attachment
	att.Position = piece.handleAttachment
	att.Parent = handle
	if layered and not handle:FindFirstChildOfClass("WrapLayer") then
		warn(`CharacterKit: {piece.name} has no WrapLayer; import it with its cages so it can stretch with the body`)
	end
	handle.Parent = acc
	return acc
end

-- Build every garment and prop from `pieces` onto `character` (a Model with a Humanoid).
-- Returns the accessories it added, by name.
function CharacterKit.Assemble(character: Model, pieces: Instance, data: KitData): { [string]: Accessory }
	local humanoid = character:FindFirstChildOfClass("Humanoid")
	assert(humanoid, "CharacterKit: the character needs a Humanoid (import the body as an R15 rig)")
	local added: { [string]: Accessory } = {}
	for _, list in { { data.garments, true }, { data.props, false } } do
		local items = list[1] :: { PieceData }
		local layered = list[2] :: boolean
		for _, piece in items do
			local mesh = findMesh(pieces, piece.name)
			if not mesh then
				warn(`CharacterKit: no MeshPart named {piece.name} in {pieces:GetFullName()}`)
				continue
			end
			local acc = makeAccessory(mesh, piece, layered)
			humanoid:AddAccessory(acc)
			added[piece.name] = acc
		end
	end
	return added
end

-- Take one garment or prop off.
function CharacterKit.Remove(character: Model, name: string)
	local acc = character:FindFirstChild(name)
	if acc and acc:IsA("Accessory") then
		acc:Destroy()
	end
end

return CharacterKit
