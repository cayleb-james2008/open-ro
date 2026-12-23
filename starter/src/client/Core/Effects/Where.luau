-- What the effects have in common: where something is, and how many of them there may be.
-- `where` is a position, a part, a model or something on the screen.
local Layers = require(script.Parent.Parent.Ui.Layers)
local Make = require(script.Parent.Parent.Ui.Make)

local AT_ONCE = 12 -- of one kind. A new one takes the place of the oldest, so a phone stays fast

-- terrain: what points in the world hang on. It is always there and never moves.
local Where = { layer = Layers.gui("Effects", 50), terrain = workspace:WaitForChild("Terrain") }

function Where.isOnScreen(where)
	return typeof(where) == "Instance" and where:IsA("GuiObject")
end

-- The middle of something in the world and how far up it reaches.
function Where.inWorld(where)
	if typeof(where) == "CFrame" then
		return where.Position, 0
	elseif typeof(where) ~= "Instance" then
		return where, 0
	elseif where:IsA("Model") then
		local middle, size = where:GetBoundingBox()
		return middle.Position, size.Y / 2
	elseif where:IsA("BasePart") then
		return where.Position, where.Size.Y / 2
	end
	return where.WorldPosition, 0
end

-- The middle of something on the screen, for a thing in Where.layer.
function Where.onScreen(object)
	local middle = object.AbsolutePosition + object.AbsoluteSize / 2 - Where.layer.AbsolutePosition
	return UDim2.fromOffset(middle.X, middle.Y)
end

-- An invisible point in the world that particles, words and sounds can hang on.
function Where.anchor(position, name)
	local place = Make.new("Attachment", { Name = name or "Effect" }, Where.terrain)
	place.WorldPosition = position
	return place
end

-- Keeps the newest few of a list and removes each after its time.
function Where.keep(list, object, seconds)
	table.insert(list, object)
	if #list > AT_ONCE then
		table.remove(list, 1):Destroy()
	end
	task.delay(seconds, function()
		local at = table.find(list, object)
		if at then
			table.remove(list, at)
		end
		object:Destroy()
	end)
end

return Where
