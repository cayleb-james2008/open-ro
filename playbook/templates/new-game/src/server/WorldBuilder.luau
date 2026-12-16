-- Builds the floating island, the fruit stand and one plot per player from plain parts.
local WorldBuilder = {}

local PLOT_SPACING = 56
local COLORS = {
	grass = { 108, 176, 92 },
	soil = { 126, 94, 66 },
	trunk = { 122, 84, 52 },
	leaf = { 66, 140, 78 },
	wood = { 176, 128, 80 },
	cloud = { 226, 232, 240 },
	golden = { 255, 200, 60 },
}

local function rgb(color)
	return Color3.fromRGB(color[1], color[2], color[3])
end

local function part(parent, name, size, position, color, shape)
	local block = Instance.new("Part")
	block.Name = name
	if shape then
		block.Shape = shape
	end
	block.Size = size
	block.Position = position
	block.Color = rgb(color)
	block.Material = Enum.Material.SmoothPlastic
	block.TopSurface = Enum.SurfaceType.Smooth
	block.BottomSurface = Enum.SurfaceType.Smooth
	block.Anchored = true
	block.Parent = parent
	return block
end

local function prompt(parent, action, object, reach)
	local button = Instance.new("ProximityPrompt")
	button.ActionText = action
	button.ObjectText = object
	button.MaxActivationDistance = reach - 4
	button.RequiresLineOfSight = false
	button.Parent = parent
	return button
end

function WorldBuilder.buildHub(parent, reach)
	local hub = Instance.new("Model")
	hub.Name = "Hub"
	part(hub, "Ground", Vector3.new(60, 4, 40), Vector3.new(0, -2, 0), COLORS.grass)
	for index, x in { -26, -8, 14, 27 } do
		local puff = part(
			hub,
			`Cloud{index}`,
			Vector3.new(18, 18, 18),
			Vector3.new(x, -13, 6 - index * 3),
			COLORS.cloud,
			Enum.PartType.Ball
		)
		puff.CanCollide = false
	end
	local spawnPoint = Instance.new("SpawnLocation")
	spawnPoint.Size = Vector3.new(8, 1, 8)
	spawnPoint.Position = Vector3.new(0, 0.5, 10)
	spawnPoint.Anchored = true
	spawnPoint.Neutral = true
	spawnPoint.Color = rgb(COLORS.cloud)
	spawnPoint.Parent = hub
	local counter =
		part(hub, "FruitStand", Vector3.new(10, 3, 3), Vector3.new(0, 1.5, -8), COLORS.wood)
	part(hub, "StandRoof", Vector3.new(12, 1, 5), Vector3.new(0, 8, -8), COLORS.golden)
	for _, x in { -5, 5 } do
		part(hub, "StandPost", Vector3.new(1, 8, 1), Vector3.new(x, 4, -10), COLORS.wood)
	end
	local sellPrompt = prompt(counter, "Sell fruit", "Fruit Stand", reach)
	hub.Parent = parent
	return { model = hub, stand = counter, sellPrompt = sellPrompt }
end

function WorldBuilder.plotCenter(index)
	-- Plots fan out left and right of the hub: 1, -1, 2, -2 ...
	local step = math.ceil(index / 2)
	local side = if index % 2 == 1 then 1 else -1
	return Vector3.new(side * step * PLOT_SPACING, 0, -48)
end

local function buildSlot(model, slot, center, reach)
	local column = (slot - 1) % 3
	local row = math.floor((slot - 1) / 3)
	local base = center + Vector3.new((column - 1) * 14, 0, 9 - row * 18)
	part(model, `Soil{slot}`, Vector3.new(8, 0.4, 8), base + Vector3.new(0, 0.2, 0), COLORS.soil)
	local trunk = part(
		model,
		`Trunk{slot}`,
		Vector3.new(1.6, 5, 1.6),
		base + Vector3.new(0, 2.7, 0),
		COLORS.trunk
	)
	local crown = part(
		model,
		`Crown{slot}`,
		Vector3.new(6, 6, 6),
		base + Vector3.new(0, 6.5, 0),
		COLORS.leaf,
		Enum.PartType.Ball
	)
	crown.CanCollide = false
	local fruit = part(
		model,
		`Fruit{slot}`,
		Vector3.new(1, 1, 1),
		base + Vector3.new(0, 4.5, 3),
		COLORS.leaf,
		Enum.PartType.Ball
	)
	fruit.CanCollide = false
	local pick = prompt(trunk, "Pick", "Tree", reach)
	return { position = base, trunk = trunk, crown = crown, fruit = fruit, prompt = pick }
end

function WorldBuilder.buildPlot(parent, index, maxSlots, reach)
	local center = WorldBuilder.plotCenter(index)
	local model = Instance.new("Model")
	model.Name = `Plot{index}`
	part(model, "Ground", Vector3.new(48, 4, 40), center + Vector3.new(0, -2, 0), COLORS.grass)
	-- A bridge from each plot back toward the hub walkway.
	local bridgeZ = center.Z / 2
	part(
		model,
		"Bridge",
		Vector3.new(8, 1, math.abs(center.Z) - 30),
		Vector3.new(center.X, -0.5, bridgeZ - 1),
		COLORS.wood
	)
	local walkway = math.abs(center.X) - 30
	if walkway > 0 then
		part(
			model,
			"Walkway",
			Vector3.new(walkway + 4, 1, 8),
			Vector3.new(math.sign(center.X) * (30 + walkway / 2), -0.5, -18),
			COLORS.wood
		)
	end
	local slots = {}
	for slot = 1, maxSlots do
		slots[slot] = buildSlot(model, slot, center, reach)
	end
	model.Parent = parent
	return { model = model, slots = slots }
end

-- `ripeness` in [0, 1]; a nil `spec` hides the empty slot's tree.
function WorldBuilder.showTree(view, spec, ripeness)
	local planted = spec ~= nil
	view.trunk.Transparency = if planted then 0 else 1
	view.trunk.CanCollide = planted
	view.crown.Transparency = if planted then 0 else 1
	view.fruit.Transparency = if planted then 0 else 1
	view.prompt.Enabled = planted and ripeness >= 1
	if planted then
		local size = 0.5 + 2 * ripeness
		view.fruit.Size = Vector3.new(size, size, size)
		view.fruit.Color = rgb(if ripeness >= 1 then spec.color else COLORS.leaf)
		view.prompt.ObjectText = spec.label
	end
end

return WorldBuilder
