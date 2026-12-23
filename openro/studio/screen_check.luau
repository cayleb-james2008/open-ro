-- Looks at everything a player can see and press right now and lists what is wrong with it.
-- Runs on the player's side during a playtest. Returns JSON.
local Players = game:GetService("Players")
local GuiService = game:GetService("GuiService")
local UserInputService = game:GetService("UserInputService")
local HttpService = game:GetService("HttpService")

-- The whole screen, counted as AbsolutePosition is: from below Roblox's own strip and right of a rounded corner.
local full = GuiService:GetInsetArea(Enum.ScreenInsets.None)
local screen = Vector2.new(full.Width, full.Height)
local touch = UserInputService.PreferredInput == Enum.PreferredInput.Touch
local small = math.min(screen.X, screen.Y) < 500
local root = Players.LocalPlayer:WaitForChild("PlayerGui")
local problems, texts, buttons = {}, {}, {}
local MIN_TEXT = if small then 11 else 13
local MIN_BUTTON = if small or touch then 40 else 24

local function path(item)
	local names = {}
	while item and item ~= root do
		table.insert(names, 1, item.Name)
		item = item.Parent
	end
	return table.concat(names, ".")
end

local function problem(kind, item, detail)
	if #problems < 40 then
		table.insert(problems, { kind = kind, where = path(item), detail = detail })
	end
end

-- The part of an item that is really visible after every clipping parent.
local function visibleRect(item)
	local min, max = item.AbsolutePosition, item.AbsolutePosition + item.AbsoluteSize
	local parent = item.Parent
	while parent and parent:IsA("GuiObject") do
		if not parent.Visible then
			return nil
		end
		if parent:IsA("CanvasGroup") and parent.GroupTransparency > 0.95 then
			return nil
		end
		if parent.ClipsDescendants then
			min = Vector2.new(math.max(min.X, parent.AbsolutePosition.X), math.max(min.Y, parent.AbsolutePosition.Y))
			local corner = parent.AbsolutePosition + parent.AbsoluteSize
			max = Vector2.new(math.min(max.X, corner.X), math.min(max.Y, corner.Y))
		end
		parent = parent.Parent
	end
	if max.X - min.X < 2 or max.Y - min.Y < 2 then
		return nil
	end
	return min, max
end

-- Part of an open window: something that catches clicks and fills a good part of the screen. Nobody walks while they
-- read it, so it may cover the thumbstick and the jump button.
local function inWindow(item)
	local parent = item.Parent
	while parent and parent:IsA("GuiObject") do
		local size = parent.AbsoluteSize
		if parent.Active and size.X * size.Y > screen.X * screen.Y * 0.25 then
			return true
		end
		parent = parent.Parent
	end
	return false
end

local function overlap(a, b)
	local x = math.min(a.max.X, b.max.X) - math.max(a.min.X, b.min.X)
	local y = math.min(a.max.Y, b.max.Y) - math.max(a.min.Y, b.min.Y)
	return if x > 0 and y > 0 then x * y else 0
end

for _, gui in root:GetChildren() do
	-- TouchGui and the like belong to Roblox; the game cannot move them.
	if not gui:IsA("ScreenGui") or not gui.Enabled or gui.Name == "TouchGui" then
		continue
	end
	for _, item in gui:GetDescendants() do
		if not item:IsA("GuiObject") or not item.Visible then
			continue
		end
		local isText = item:IsA("TextLabel") or item:IsA("TextButton") or item:IsA("TextBox")
		local isButton = item:IsA("GuiButton") and item.Active and item.Interactable
		if not isText and not isButton then
			continue
		end
		local min, max = visibleRect(item)
		if not min then
			continue
		end
		local entry = { item = item, min = min, max = max, order = gui.DisplayOrder }
		if min.X < full.Min.X - 2 or min.Y < full.Min.Y - 2 or max.X > full.Max.X + 2 or max.Y > full.Max.Y + 2 then
			problem("off the screen", item, "part of it cannot be seen")
		end
		if isText and item.Text ~= "" and item.TextTransparency < 0.9 then
			if not item.TextFits then
				problem("text cut off", item, item.Text:sub(1, 40))
			end
			local size = item.TextSize
			if item.TextScaled then
				size = math.min(item.TextBounds.Y, item.AbsoluteSize.Y)
			end
			if size < MIN_TEXT then
				problem("text too small", item, `{math.floor(size)} px: {item.Text:sub(1, 40)}`)
			end
			table.insert(texts, entry)
		end
		if isButton then
			local width, height = max.X - min.X, max.Y - min.Y
			local whole = item.AbsoluteSize -- also while only a part of it has been scrolled into view
			if whole.X < MIN_BUTTON or whole.Y < MIN_BUTTON then
				problem("button too small", item, `{math.floor(whole.X)} x {math.floor(whole.Y)} px`)
			end
			if touch and height < screen.Y * 0.5 and not inWindow(item) then
				-- Where thumbs rest: the stick on the left, the jump button on the right.
				local stick =
					{ min = full.Min + screen * Vector2.new(0, 0.62), max = full.Min + screen * Vector2.new(0.22, 1) }
				local jump = { min = full.Max - Vector2.new(100, 100), max = full.Max }
				if overlap(entry, stick) > width * height * 0.3 or overlap(entry, jump) > width * height * 0.3 then
					problem("under a thumb", item, "it sits where the thumbstick or the jump button is")
				end
			end
			table.insert(buttons, entry)
		end
	end
end

-- Labels in the world (a price over a thing): behind one of the buttons, or sunk into the ground.
local camera = workspace.CurrentCamera
local NEAR = 60 -- studs; farther labels pass behind buttons as the player turns, which is no fault
local bodies = {}
for _, player in Players:GetPlayers() do
	table.insert(bodies, player.Character)
end

local function spot(billboard)
	local on = billboard.Adornee or billboard.Parent
	local at
	if on and on:IsA("Attachment") then
		at = on.WorldPosition
	elseif on and on:IsA("BasePart") then
		at = on.Position
	elseif on and on:IsA("Model") then
		at = on:GetPivot().Position
	else
		return nil
	end
	return at + billboard.StudsOffsetWorldSpace + camera.CFrame:VectorToWorldSpace(billboard.StudsOffset), on
end

local function sunk(point, on)
	local params = OverlapParams.new()
	params.FilterDescendantsInstances = { on, table.unpack(bodies) }
	for _, part in workspace:GetPartBoundsInRadius(point, 0.05, params) do
		if part.Anchored and part.CanCollide and part.Transparency < 0.5 then
			return part.Name
		end
	end
	local ground = RaycastParams.new()
	ground.FilterType = Enum.RaycastFilterType.Include
	ground.FilterDescendantsInstances = { workspace.Terrain }
	return if workspace:Raycast(point + Vector3.yAxis * 30, Vector3.yAxis * -30, ground) then "Terrain" else nil
end

local signs = {}
for _, home in { root, workspace } do
	for _, item in home:GetDescendants() do
		if item:IsA("BillboardGui") and item.Enabled then
			table.insert(signs, item)
		end
	end
end
for _, sign in signs do
	local label
	for _, child in sign:GetDescendants() do
		if child:IsA("TextLabel") and child.Visible and child.Text ~= "" and child.TextTransparency < 0.9 then
			label = child
			break
		end
	end
	local point, on = spot(sign)
	if not label or not point then
		continue
	end
	local middle, ahead = camera:WorldToScreenPoint(point)
	local far = (point - camera.CFrame.Position).Magnitude
	if not ahead or far > math.min(NEAR, sign.MaxDistance) then
		continue
	end
	local where, words = sign:GetFullName(), label.Text:sub(1, 40)
	if not sign.AlwaysOnTop then
		local foot = point - Vector3.yAxis * sign.Size.Y.Scale * 0.4
		local inside = sunk(foot, on)
		if inside and #problems < 40 then
			table.insert(
				problems,
				{ kind = "label sunk in the ground", where = where, detail = `{words}: inside {inside}` }
			)
		end
	end
	local half = sign.AbsoluteSize / 2
	local rect = {
		min = Vector2.new(middle.X, middle.Y) - half,
		max = Vector2.new(middle.X, middle.Y) + half,
	}
	for _, button in buttons do
		if overlap(rect, button) > sign.AbsoluteSize.X * sign.AbsoluteSize.Y * 0.25 and #problems < 40 then
			table.insert(
				problems,
				{ kind = "label behind a button", where = where, detail = `{words}: behind {path(button.item)}` }
			)
			break
		end
	end
end

local function related(a, b)
	return a:IsDescendantOf(b) or b:IsDescendantOf(a)
end
local function clash(list, kind)
	for i = 1, #list do
		for j = i + 1, #list do
			local a, b = list[i], list[j]
			if a.order == b.order and not related(a.item, b.item) then
				local shared = overlap(a, b)
				local smaller =
					math.min((a.max.X - a.min.X) * (a.max.Y - a.min.Y), (b.max.X - b.min.X) * (b.max.Y - b.min.Y))
				if shared > smaller * 0.2 then
					problem(kind, a.item, `with {path(b.item)}`)
				end
			end
		end
	end
end
clash(buttons, "buttons on top of each other")
if #texts <= 150 then
	clash(texts, "text on top of text")
end

return HttpService:JSONEncode({
	screen = { math.floor(screen.X), math.floor(screen.Y) },
	touch = touch,
	texts = #texts,
	buttons = #buttons,
	problems = problems,
})
