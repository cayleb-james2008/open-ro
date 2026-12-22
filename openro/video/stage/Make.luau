-- One piece of the set. It never moves by itself and nobody bumps into it.
return function(home, size, at, color, more)
	more = more or {}
	local part = Instance.new("Part")
	part.Anchored, part.CanCollide, part.CanTouch = true, false, false
	part.Shape = more.shape or Enum.PartType.Block
	part.Material = more.material or Enum.Material.SmoothPlastic
	part.Transparency = more.clear or 0
	part.CastShadow = more.shadow ~= false
	part.Size, part.CFrame, part.Color = size, at, color
	part.Parent = home
	return part
end
