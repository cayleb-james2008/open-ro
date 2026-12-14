--!strict
-- Builds a stud-look model straight from a block list: {x, y, z, w, h, d, "#hex", kind}.
-- y is up, -z is the front, 1 unit is 1 stud. kind "s" is a studded block, "n" a neon glow block.
-- studTexture is the game's uploaded copy of stud_face.png (rbxasset ids work only in Studio).

local StudBlocks = {}

function StudBlocks.build(boxes: { { any } }, at: Vector3, studTexture: string, parent: Instance?): Model
	local model = Instance.new("Model")
	for _, b in boxes do
		local size = Vector3.new(b[4], b[5], b[6])
		local part = Instance.new("Part")
		part.Anchored = true
		part.Size = size
		part.Position = at + Vector3.new(b[1], b[2], b[3]) + size / 2
		part.Color = Color3.fromHex(b[7])
		part.Material = if b[8] == "n" then Enum.Material.Neon else Enum.Material.SmoothPlastic
		-- shortcut: textures all six faces; merge blocks or skip hidden faces before using this for a whole map
		if b[8] == "s" and math.min(size.X, size.Y, size.Z) >= 0.5 then
			for _, face in Enum.NormalId:GetEnumItems() do
				local texture = Instance.new("Texture")
				texture.Texture = studTexture
				texture.Face = face
				texture.StudsPerTileU = 1
				texture.StudsPerTileV = 1
				texture.Parent = part
			end
		end
		part.Parent = model
	end
	model.Parent = parent or workspace
	return model
end

return StudBlocks
