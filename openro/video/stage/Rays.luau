-- Rays around a middle, each one narrow there and wide outside. Returns turn(where, angle).
local new, turn = CFrame.new, CFrame.Angles

return function(home, many, long, tint, clear)
	local wide, pieces = long * math.tan(math.pi / many / 2), {}
	for index = 1, many do
		for _, side in { 0, math.pi } do -- a wedge has one straight side, so two of them make a ray
			local piece = Instance.new("WedgePart")
			piece.Anchored, piece.CanCollide, piece.CastShadow, piece.CanQuery = true, false, false, false
			piece.Material, piece.Color, piece.Transparency = Enum.Material.Neon, tint, clear
			piece.Size, piece.Parent = Vector3.new(0.1, wide, long), home
			table.insert(pieces, {
				piece,
				turn(0, 0, index / many * math.pi * 2)
					* new(if side == 0 then wide / 2 else -wide / 2, long / 2, 0)
					* turn(0, side, 0)
					* CFrame.fromMatrix(Vector3.zero, Vector3.zAxis, Vector3.xAxis, Vector3.yAxis),
			})
		end
	end
	return function(where, angle)
		for _, piece in pieces do
			piece[1].CFrame = where * turn(0, 0, angle) * piece[2]
		end
	end
end
