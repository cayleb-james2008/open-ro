-- A face that can change: drawn with simple shapes on a clear plate in front of the head. It blinks and it can talk.
local INK, WHITE, TONGUE = Color3.fromRGB(24, 19, 26), Color3.new(1, 1, 1), Color3.fromRGB(232, 92, 104)

-- eyes: { kind, wide, high }, brows: { turn, height }, mouth: { kind, wide, high }
local FACES = {
	smile = { eyes = { "round", 44, 64 }, mouth = { "curve", 70, 34 } },
	happy = { eyes = { "round", 44, 64 }, brows = { -8, 74 }, mouth = { "open", 124, 82 } },
	neutral = { eyes = { "round", 42, 58 }, mouth = { "line", 74, 16 } },
	sad = { eyes = { "round", 42, 54 }, brows = { -20, 86 }, mouth = { "curve", 58, -30 } },
	cry = { eyes = { "shut", 60, -16 }, brows = { -22, 92 }, mouth = { "open", 84, 60 }, tears = true },
	scared = { eyes = { "wide", 112, 118 }, brows = { -16, 66 }, mouth = { "round", 50, 60 } },
	shock = { eyes = { "wide", 122, 128 }, brows = { -6, 54 }, mouth = { "round", 78, 100 } },
	angry = { eyes = { "round", 46, 48 }, brows = { 22, 106 }, mouth = { "curve", 60, -22 } },
	determined = { eyes = { "round", 44, 54 }, brows = { 18, 106 }, mouth = { "line", 86, 18 } },
	evil = { eyes = { "round", 58, 26 }, brows = { 22, 122 }, mouth = { "teeth", 206, 78 } },
	love = { eyes = { "round", 58, 78 }, brows = { -6, 62 }, mouth = { "curve", 84, 42 } },
	asleep = { eyes = { "shut", 60, 16 }, mouth = { "round", 30, 26 } },
}

local Face = {}
Face.__index = Face

local function shape(home, x, y, wide, high, color, round, layer)
	local frame = Instance.new("Frame")
	frame.AnchorPoint, frame.Position = Vector2.new(0.5, 0.5), UDim2.fromOffset(x, y)
	frame.Size, frame.BackgroundColor3, frame.BorderSizePixel, frame.ZIndex =
		UDim2.fromOffset(wide, high), color, 0, layer or 1
	if round > 0 then
		local corner = Instance.new("UICorner")
		corner.CornerRadius, corner.Parent = UDim.new(round, 0), frame
	end
	frame.Parent = home
	return frame
end

local function bow(home, x, y, half, deep, thick)
	for step = -10, 10 do
		local at = step / 10
		shape(home, x + at * half, y + deep * (1 - at * at), thick, thick, INK, 0.5)
	end
end

function Face.new(plate, shine)
	return setmetatable({ plate = plate, shine = shine, shown = nil }, Face)
end

function Face:draw(name)
	local look = FACES[name]
	if not look then
		local names = {}
		for key in FACES do
			table.insert(names, key)
		end
		table.sort(names)
		error(`There is no face "{name}". There is: {table.concat(names, ", ")}`, 0)
	end
	if self.gui then
		self.gui:Destroy()
	end
	local gui = Instance.new("SurfaceGui")
	gui.CanvasSize, gui.LightInfluence, gui.Face = Vector2.new(400, 400), self.shine and 0 or 0.55, Enum.NormalId.Front
	gui.ZIndexBehavior, gui.Parent = Enum.ZIndexBehavior.Sibling, self.plate
	self.gui, self.shown, self.eyes, self.mouth = gui, name, {}, nil
	local kind, wide, high = table.unpack(look.eyes)
	for _, side in { -1, 1 } do
		local x, ink = 200 + side * (if kind == "wide" then 74 else 66), self.shine or INK
		if kind == "shut" then
			bow(gui, x, 176, wide / 2, high, 15)
		elseif kind == "wide" then
			local white = shape(gui, x, 164, wide, high, WHITE, 0.5)
			local line = Instance.new("UIStroke")
			line.Thickness, line.Color, line.Parent = 11, INK, white
			table.insert(self.eyes, { white, wide, high })
			table.insert(self.eyes, { shape(gui, x, 168, 38, 42, ink, 0.5, 2), 38, 42 })
		else
			local eye = shape(gui, x, 168, wide, high, ink, 0.5)
			table.insert(self.eyes, { eye, wide, high })
			if self.shine then -- eyes that glow still need an edge, or they get lost on a pale face
				local line = Instance.new("UIStroke")
				line.Thickness, line.Color, line.Parent = 9, INK, eye
			end
			if not self.shine and high > 40 then
				table.insert(self.eyes, {
					shape(gui, x + wide * 0.18, 168 - high * 0.22, wide * 0.34, high * 0.28, WHITE, 0.5, 2),
					wide * 0.34,
					high * 0.28,
				})
			end
		end
		if look.brows then
			shape(gui, x, look.brows[2], 84, 19, INK, 0.5, 3).Rotation = side * -look.brows[1]
		end
		if look.tears then
			shape(gui, x, 262, 26, 112, Color3.fromRGB(120, 200, 255), 0.5, 2).BackgroundTransparency = 0.15
		end
	end
	kind, wide, high = table.unpack(look.mouth)
	if kind == "curve" then
		bow(gui, 200, if high > 0 then 264 else 300, wide, high, 19)
	elseif kind == "line" then
		self.mouth = { shape(gui, 200, 284, wide, high, INK, 0.5), wide, high }
	elseif kind == "round" then
		self.mouth = { shape(gui, 200, 298, wide, high, INK, 0.5), wide, high }
	elseif kind == "teeth" then
		shape(gui, 200, 288, wide, high, INK, 0.5)
		shape(gui, 200, 270, wide * 0.84, high * 0.34, WHITE, 0.3, 2)
		for step = -2, 2 do
			shape(gui, 200 + step * wide * 0.17, 270, 6, high * 0.34, INK, 0, 3)
		end
	else
		local open = shape(gui, 200, 290, wide, high, INK, 0.45)
		shape(open, wide / 2, high * 0.2, wide * 0.8, high * 0.26, WHITE, 0.4, 2)
		shape(open, wide / 2, high * 0.76, wide * 0.5, high * 0.34, TONGUE, 0.5, 2)
		self.mouth = { open, wide, high }
	end
end

function Face:show(name, now, talks)
	if self.shown ~= name then
		self:draw(name)
	end
	local blink = (now + #self.plate.Parent.Name * 0.7) % 2.9 < 0.1
	for _, eye in self.eyes do
		eye[1].Size = UDim2.fromOffset(eye[2], if blink then math.min(eye[3], 10) else eye[3])
	end
	if self.mouth then
		local open = if talks then 0.55 + 0.55 * math.abs(math.sin(now * 13) * math.sin(now * 5.3 + 1)) else 1
		self.mouth[1].Size = UDim2.fromOffset(
			self.mouth[2],
			if talks and self.mouth[3] < 30 then 20 + 46 * (open - 0.5) else self.mouth[3] * open
		)
	end
end

return Face
