--!nonstrict
-- What a test can do with a player's screen: find things, read them, press them, and list what is wrong with it.
local roblox = require("@lune/roblox")
local Enum = roblox.Enum

return function(person)
	local objects, device = person.objects, person.device
	local data = objects.data
	local bar = device.bar

	-- "Menus.Shop.Buy": each name is looked for anywhere inside the one before.
	function person.find(path)
		local at = person.gui
		for _, name in string.split(path, ".") do
			at = at and at:FindFirstChild(name, true)
		end
		return at
	end

	-- The part of something that can really be seen: left, top, right, bottom. nil when nothing can.
	local function seen(object)
		local at, size = object.AbsolutePosition, object.AbsoluteSize
		local left, top, right, bottom = at.X, at.Y, at.X + size.X, at.Y + size.Y
		local above = object
		while above and above:IsA("GuiObject") do
			if not above.Visible then
				return nil
			elseif above ~= object and above.ClipsDescendants then
				local from, wide = above.AbsolutePosition, above.AbsoluteSize
				left, top = math.max(left, from.X), math.max(top, from.Y)
				right, bottom = math.min(right, from.X + wide.X), math.min(bottom, from.Y + wide.Y)
			end
			above = above.Parent
		end
		if not above or not above.Enabled or right - left < 2 or bottom - top < 2 then
			return nil
		end
		return left, top, right, bottom
	end
	function person.visible(object)
		if type(object) == "string" then
			object = person.find(object)
		end
		return object ~= nil and seen(object) ~= nil
	end

	-- What a finger touches here: the topmost thing that takes a press.
	function person.at(x, y)
		-- Signs and rising numbers in the world (BillboardGui) are no layer of the screen: they take no press.
		local layers = {}
		for _, layer in person.gui:GetChildren() do
			if layer:IsA("ScreenGui") then
				table.insert(layers, layer)
			end
		end
		table.sort(layers, function(a, b)
			return a.DisplayOrder > b.DisplayOrder
		end)
		local function search(object)
			local kids = object:GetChildren()
			table.sort(kids, function(a, b)
				local one, two = data(a).values.ZIndex or 1, data(b).values.ZIndex or 1
				return if one == two
					then table.find(data(object).children, a) > table.find(data(object).children, b)
					else one > two
			end)
			for _, kid in kids do
				if kid:IsA("GuiObject") and kid.Visible then
					local found = search(kid)
					if found then
						return found
					end
				end
			end
			if object:IsA("GuiObject") and object.Active then
				local left, top, right, bottom = seen(object)
				if left and x >= left and x <= right and y >= top and y <= bottom then
					return object
				end
			end
			return nil
		end
		for _, layer in layers do
			if layer.Enabled then
				local found = search(layer)
				if found then
					return found
				end
			end
		end
		return nil
	end

	-- Touches the screen at this spot.
	function person.tap(x, y)
		local hit = person.at(x, y)
		if hit and hit:IsA("GuiButton") then
			if hit.Interactable then
				objects.put(hit, "GuiState", Enum.GuiState.Press)
				person.clock.step(0.05)
				objects.put(hit, "GuiState", Enum.GuiState.Idle)
				objects.fire(hit, "Activated", {}, 1)
			end
		elseif hit then
			local kind = Enum.UserInputType[if device.touch then "Touch" else "MouseButton1"]
			objects.fire(hit, "InputBegan", { UserInputType = kind, UserInputState = Enum.UserInputState.Begin })
		end
		person.clock.step(0.05)
		return hit
	end
	-- Presses a button. Fails when it is not there, cannot be pressed, or something else is in the way.
	function person.press(path)
		local button = assert(person.find(path), `{person.name}: there is no {path}`)
		local left, top, right, bottom = seen(button)
		assert(left, `{person.name}: {path} cannot be seen`)
		assert(button.Interactable, `{person.name}: {path} is switched off`)
		local x, y = (left + right) / 2, (top + bottom) / 2
		local hit = person.at(x, y)
		assert(hit == button, `{person.name}: {if hit then hit:GetFullName() else "nothing"} is in front of {path}`)
		person.tap(x, y)
	end

	-- Every word that can be read there, in one text.
	function person.words(path)
		local top = if path then person.find(path) else person.gui
		local found = {}
		for _, object in if top then { top, table.unpack(top:GetDescendants()) } else {} do
			if
				data(object).class.kinds.TextFits
				and object.Text ~= ""
				and object.TextTransparency < 0.9
				and seen(object)
			then
				table.insert(found, object.Text)
			end
		end
		return table.concat(found, " | ")
	end

	-- Lets time pass until these words can be read. False when that takes too long.
	function person.await(words, seconds)
		for _ = 0, (seconds or 10) * 4 do
			if string.find(person.words(), words, 1, true) then
				return true
			end
			person.clock.step(0.25)
		end
		return false
	end

	-- The part of a label that has words in it.
	local function inked(object)
		local at, size, wide = object.AbsolutePosition, object.AbsoluteSize, object.TextBounds.X
		local side = object.TextXAlignment.Name
		local left = at.X + if side == "Left" then 0 elseif side == "Right" then size.X - wide else (size.X - wide) / 2
		return { left, at.Y, left + wide, at.Y + size.Y }
	end

	local function shared(a, b)
		local x = math.min(a[3], b[3]) - math.max(a[1], b[1])
		local y = math.min(a[4], b[4]) - math.max(a[2], b[2])
		return if x > 0 and y > 0 then x * y else 0
	end
	local function room(rect)
		return (rect[3] - rect[1]) * (rect[4] - rect[2])
	end

	-- The whole screen, counted as Roblox counts places on it: from below its strip and right of the rounded corner.
	local function edges()
		local left = -device.safe[1]
		return left, -bar, left + device[1], device[2] - bar
	end

	-- Where Roblox puts its own things: the thumbstick, the jump button and the chat.
	local function taken()
		local left, _, right, height = edges()
		local zones = {}
		if device.touch then
			local jump, side, low = 70, 95, 90
			if device[2] >= 500 then
				jump, side, low = 120, 170, 210
			end
			local from, below = right - device.safe[2] - side, height - low
			zones["the jump button"] = { from, below, from + jump, below + jump }
			zones["the thumbstick"] = { left, device[2] * 0.62 - bar, left + device[1] * 0.22, height }
		end
		if person.chat and person.chat.Enabled then
			local at, size = person.chat.AbsolutePosition, person.chat.AbsoluteSize
			zones["the chat"] = { at.X, at.Y, at.X + size.X, at.Y + size.Y }
		end
		return zones
	end

	-- A parent sizes itself by this object, and this object is a share of that parent. Roblox allows neither to win.
	local function circular(object)
		local parent = object.Parent
		if not parent:IsA("GuiObject") or parent:FindFirstChildOfClass("UIGridLayout") then
			return false
		end
		local auto = parent.AutomaticSize.Name
			.. if parent:IsA("ScrollingFrame") then parent.AutomaticCanvasSize.Name else ""
		local size, at = object.Size, object.Position
		local free = parent:FindFirstChildOfClass("UIListLayout") == nil
		return string.find(auto, "X", 1, true) ~= nil and (size.X.Scale ~= 0 or free and at.X.Scale ~= 0)
			or string.find(auto, "Y", 1, true) ~= nil and (size.Y.Scale ~= 0 or free and at.Y.Scale ~= 0)
	end

	-- Everything a player would stumble over, as sentences. Empty when all is well.
	function person.problems()
		local found, texts, buttons, zones = {}, {}, {}, taken()
		local small, menu = device[2] < 500, false
		local left, top, right, bottom = edges()
		local function problem(object, what)
			table.insert(found, `{person.name}: {object:GetFullName()} {what}`)
		end
		for _, layer in person.gui:GetChildren() do
			menu = menu
				or layer.Name == "Menus"
					and layer:FindFirstChild("Body", true) ~= nil
					and person.words("Menus") ~= ""
		end
		for _, object in person.gui:GetDescendants() do
			if object:IsA("GuiObject") and object.Visible and circular(object) and seen(object) then
				problem(
					object,
					"is a share of its parent, and its parent sizes itself by what is in it: both get too large"
				)
			end
			local isText = data(object).class.kinds.TextFits and object.Text ~= "" and object.TextTransparency < 0.9
			local isButton = object:IsA("GuiButton") and object.Active and object.Interactable
			local rect = if isText or isButton then { seen(object) } else {}
			local layer = object:FindFirstAncestorWhichIsA("LayerCollector")
			if not rect[1] or not layer:IsA("ScreenGui") then
				continue
			end
			local entry = { object = object, rect = rect, order = layer.DisplayOrder }
			if rect[1] < left - 2 or rect[2] < top - 2 or rect[3] > right + 2 or rect[4] > bottom + 2 then
				problem(object, "is partly off the screen")
			end
			if isText then
				table.insert(texts, entry)
				local drawn = data(object).drawn
				if not object.TextFits then
					problem(object, `cuts off its words: {object.Text}`)
				elseif drawn < if small then 11 else 13 then
					problem(object, `is too small to read, {drawn} pixels: {object.Text}`)
				end
			end
			if isButton then
				table.insert(buttons, entry)
				local least = if device.touch then 44 else 28
				local whole = object.AbsoluteSize
				if whole.X < least - 0.5 or whole.Y < least - 0.5 then
					problem(object, `is too small to press, {math.floor(whole.X)} by {math.floor(whole.Y)} pixels`)
				end
			end
			-- An open menu may cover the chat and the jump button. What is always there may not.
			for name, zone in if menu then {} else zones do
				if shared(if isButton then rect else inked(object), zone) > 0 then
					problem(object, `is under {name}`)
				end
			end
		end
		for _, list in { texts, buttons } do
			for index, one in list do
				for other = index + 1, #list do
					local two = list[other]
					local apart = one.object:IsDescendantOf(two.object) or two.object:IsDescendantOf(one.object)
					if one.order == two.order and not apart then
						if shared(one.rect, two.rect) > 0.05 * math.min(room(one.rect), room(two.rect)) then
							problem(one.object, `lies on top of {two.object:GetFullName()}`)
						end
					end
				end
			end
		end
		return found
	end
end
