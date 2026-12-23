-- The camera of a story. It finds the right distance by itself, and it knows when somebody cannot be seen.
local rad, tan = math.rad, math.tan

local TALL = 16 / 9
local ANGLE = 38 -- degrees from left to right in the video; ACROSS in frame.py is the same number

-- How much of the person is shown, from the head down, how much of the picture that fills, and where the head begins.
local SHOTS = {
	wide = { 1, 0.24, 0.42 },
	full = { 1, 0.56, 0.2 },
	half = { 0.62, 0.84, 0.16 },
	close = { 0.44, 0.86, 0.14 },
}
local HEIGHTS = { eye = 4, low = -13, high = 28, top = 62 }

local View = {}

local function named(list, name, what)
	if list[name] == nil then
		local names = {}
		for key in list do
			table.insert(names, key)
		end
		table.sort(names)
		error(`There is no {what} "{name}". There is: {table.concat(names, ", ")}`, 0)
	end
	return list[name]
end

-- boxes: what has to be in the picture, each { middle = Vector3 on the ground, wide, high }. part: from 0 to 1 through the shot.
function View.place(boxes, shot, part, t)
	local share, fill, top = table.unpack(named(SHOTS, shot.shot or "full", "camera"))
	local up, half = rad(named(HEIGHTS, shot.height or "eye", "height")), tan(rad(ANGLE) / 2)
	local moves = shot.moves or "in"
	local ease = part * part * (3 - 2 * part)
	local near = if moves == "in" then 1.16 - 0.18 * ease elseif moves == "out" then 1 + 0.25 * ease else 1
	local yaw = rad(shot.from or 0)
	local across, away = Vector3.new(math.cos(yaw), 0, -math.sin(yaw)), Vector3.new(-math.sin(yaw), 0, -math.cos(yaw))
	local ground, front = math.huge, math.huge
	for _, box in boxes do
		ground, front = math.min(ground, box.middle.Y), math.min(front, box.middle:Dot(away))
	end
	-- What stands further back looks smaller, and how much depends on where the camera stands. So it comes closer to the
	-- right place in a few rounds: tall enough for the head and wide enough for everybody.
	local side, tall, high = boxes[1].middle:Dot(across), 10, ground
	for _ = 1, 8 do
		local far, left, right = tall / TALL / 2 / half, math.huge, -math.huge
		local eye = high - (0.5 - top) * tall + math.sin(up) * far
		high = -math.huge
		for _, box in boxes do
			local small, at = far / (far + box.middle:Dot(away) - front), box.middle:Dot(across) - side
			left, right = math.min(left, (at - box.wide / 2) * small), math.max(right, (at + box.wide / 2) * small)
			high = math.max(high, eye + (box.middle.Y + box.high - eye) * small)
		end
		side += (left + right) / 2
		tall = math.max((high - ground) * share / fill, (right - left) / 0.84 * TALL)
	end
	-- When it is the width that counts, everybody would stand far up with much ground below. The feet go to where the words begin.
	top = math.max(top, 0.63 - (high - ground) * share / tall)
	tall *= near
	local far = tall / TALL / 2 / half
	local see = high - (0.5 - top) * tall
	if moves == "up" then -- from the feet to the head
		see = ground + (see - ground) * ease + (1 - ease) * tall * 0.12
	end
	if moves == "around" then
		yaw += rad(-16 + 32 * ease)
	elseif moves == "slide" then
		side += tall * 0.05 * (ease - 0.5) * 2
	end
	local aim = across * side + away * front + Vector3.new(0, see, 0)
	local out = Vector3.new(math.sin(yaw) * math.cos(up), math.sin(up), math.cos(yaw) * math.cos(up))
	local from = aim + out * far
	if from.Y < 0.7 then -- the ground is in the way, so it looks up from there
		from = Vector3.new(from.X, 0.7, from.Z)
	end
	local cf = CFrame.lookAt(from, aim)
	if moves == "shake" then
		local strong = far * 0.006
		cf *= CFrame.new(math.sin(t * 41) * strong, math.sin(t * 53 + 1) * strong, 0) * CFrame.Angles(
			math.sin(t * 37) * 0.004,
			0,
			0
		)
	end
	return cf
end

-- Studio's window is wide and the video is upright, so `./ro video` takes every frame in two or three pieces from this spot.
function View.use(cf, angle)
	local camera = workspace.CurrentCamera
	camera.CameraType = Enum.CameraType.Scriptable
	camera.FieldOfViewMode = Enum.FieldOfViewMode.Vertical
	camera.FieldOfView = angle or 63
	camera.CFrame = cf
	local at, look, up, size = cf.Position, cf.LookVector, cf.UpVector, camera.ViewportSize
	return {
		at = { at.X, at.Y, at.Z },
		look = { look.X, look.Y, look.Z },
		up = { up.X, up.Y, up.Z },
		window = { size.X, size.Y },
	}
end

-- Where a point is in the picture: 0, 0 is top left and 1, 1 is bottom right. The third number is how far away it is.
function View.spot(cf, at)
	local seen, across = cf:PointToObjectSpace(at), tan(rad(ANGLE) / 2)
	local far = math.max(-seen.Z, 0.01)
	return 0.5 + seen.X / far / across / 2, 0.5 - seen.Y / far / (across * TALL) / 2, -seen.Z
end

return View
