-- The toy figure that shows an effect on somebody. It is built like a player: a HumanoidRootPart 3 studs above the ground.
local function add(model, size, at, color, name)
	local part = Instance.new("Part")
	part.Anchored, part.CanCollide, part.CanQuery = true, false, false
	part.Name, part.Size, part.CFrame, part.Color = name or "Piece", size, at, color
	part.Material = Enum.Material.SmoothPlastic
	Instance.new("SpecialMesh", part).MeshType = Enum.MeshType.Sphere
	part.Parent = model
	return part
end

-- at = where its feet are, looking the way the CFrame looks.
return function(at, color)
	local cream, dark = Color3.fromRGB(255, 241, 218), Color3.fromRGB(52, 46, 70)
	local puppet, new = Instance.new("Model"), CFrame.new
	puppet.Name = "Puppet"
	local root = Instance.new("Part")
	root.Name, root.Size, root.CFrame = "HumanoidRootPart", Vector3.new(2, 2, 1), new(0, 3, 0)
	root.Anchored, root.CanCollide, root.CanQuery, root.Transparency = true, false, false, 1
	root.Parent = puppet

	for _, side in { -1, 1 } do
		add(puppet, Vector3.new(1.25, 0.95, 1.75), new(side * 0.68, 0.45, -0.15), color:Lerp(dark, 0.25))
		add(puppet, Vector3.new(0.95, 1.05, 0.95), new(side * 1.62, 2.35, -0.25), cream)
		add(puppet, Vector3.new(0.34, 0.52, 0.2), new(side * 0.46, 4.75, -1.14), dark)
		add(puppet, Vector3.new(0.42, 0.26, 0.16), new(side * 0.82, 4.36, -1), Color3.fromRGB(255, 170, 170))
	end
	add(puppet, Vector3.new(2.7, 3.1, 2.3), new(0, 2.1, 0), color)
	add(puppet, Vector3.new(1.7, 2, 0.6), new(0, 1.9, -0.95), color:Lerp(Color3.new(1, 1, 1), 0.55))
	add(puppet, Vector3.new(2.1, 0.7, 2), new(0, 3.5, 0), Color3.fromRGB(255, 206, 84))
	add(puppet, Vector3.new(2.5, 2.4, 2.4), new(0, 4.65, 0), cream, "Head")
	add(puppet, Vector3.new(0.3, 0.8, 0.3), new(0, 5.95, 0), dark)
	add(puppet, Vector3.new(0.7, 0.7, 0.7), new(0, 6.4, 0), Color3.fromRGB(255, 206, 84))
	puppet.PrimaryPart = root
	puppet:PivotTo(at * new(0, 3, 0))
	return puppet
end
