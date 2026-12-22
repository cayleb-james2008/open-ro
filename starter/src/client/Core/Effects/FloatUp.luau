-- core.effects.floatUp(where, "+5", { color }): words that rise and fade.
local Device = require(script.Parent.Parent.Device)
local Layers = require(script.Parent.Parent.Ui.Layers)
local Make = require(script.Parent.Parent.Ui.Make)
local Settings = require(script.Parent.Parent.Settings)
local Theme = require(script.Parent.Parent.Ui.Theme)
local Where = require(script.Parent.Where)

local LASTS = 1.1 -- seconds

local texts = {}

local function inWorld(where, label)
	local middle, up = Where.inWorld(where)
	local place = Where.anchor(middle + Vector3.new(0, up + 1, 0))
	local sign = Make.new("BillboardGui", {
		Name = "FloatUp",
		Size = label.Size,
		AlwaysOnTop = true,
		LightInfluence = 0,
		MaxDistance = 150,
		ResetOnSpawn = false,
		Adornee = place,
	}, Layers.playerGui)
	label.Parent = sign
	Where.keep(texts, sign, LASTS)
	sign.Destroying:Once(function()
		place:Destroy()
	end)
	if not Settings.calm() then
		Make.tween(sign, 1, { StudsOffsetWorldSpace = Vector3.new(0, 3.5, 0) })
	end
end

local function onScreen(where, label, scale)
	label.AnchorPoint = Vector2.new(0.5, 0.5)
	label.Position = Where.onScreen(where) - UDim2.fromOffset(0, where.AbsoluteSize.Y / 2)
	label.Parent = Where.layer
	Where.keep(texts, label, LASTS)
	if not Settings.calm() then
		Make.tween(label, 1, { Position = label.Position - UDim2.fromOffset(0, 46 * scale) })
	end
end

return function(where, text, more)
	if not where then
		return
	end
	local scale = Device.scale()
	local label = Make.label(nil, "FloatUp", UDim2.fromOffset(220 * scale, 44 * scale))
	local color = Theme.color(more and more.color or "light")
	Make.write(label, "title", color, Theme.shade(color, -0.75))
	label.TextSize *= scale
	label.Text = tostring(text)
	if Where.isOnScreen(where) then
		onScreen(where, label, scale)
	else
		inWorld(where, label)
	end
	task.delay(LASTS - 0.5, function()
		if label.Parent then -- a newer one may have taken its place already
			Make.tween(label, 0.45, { TextTransparency = 1 })
			Make.tween(label:FindFirstChildOfClass("UIStroke"), 0.45, { Transparency = 1 })
		end
	end)
end
