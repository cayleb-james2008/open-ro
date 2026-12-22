-- A big moment: the player finds something new. Rays turn behind the window and the thing jumps out.
-- local found = NewItem(core, { name = "Golden Fish", rarity = "Legendary", icon = "star", color = "gold", text = "It brings luck to everybody near you." })
-- found.open() found.close() found.show({ name = "Old Boot", rarity = "Common", icon = "bag", color = "plain" }) -- something else
local GuiService = game:GetService("GuiService")
local RunService = game:GetService("RunService")

local RAYS, LONG = 7, 1500 -- how many bands of light, and how long they are in pixels

return function(core, options)
	local ui = core.ui
	local menu =
		ui.menu({ title = options.title or "You found something!", icon = "gift", size = "small", button = false })
	local line, sun, frames = nil, nil, nil

	-- The light lies behind the window and reaches far over its edges.
	local function light(color)
		if sun then
			sun:Destroy()
		end
		sun = Instance.new("Frame")
		sun.Name, sun.BackgroundTransparency, sun.ZIndex = "Light", 1, -1
		sun.Size, sun.Position, sun.AnchorPoint =
			UDim2.fromOffset(LONG, LONG), UDim2.fromScale(0.5, 0.5), Vector2.new(0.5, 0.5)
		for index = 1, RAYS do
			local ray = Instance.new("Frame")
			ray.Size, ray.Position, ray.AnchorPoint =
				UDim2.fromScale(0.09, 1), UDim2.fromScale(0.5, 0.5), Vector2.new(0.5, 0.5)
			ray.BorderSizePixel, ray.Rotation, ray.BackgroundColor3 =
				0, index / RAYS * 180, color:Lerp(Color3.new(1, 1, 1), 0.35)
			local fade = Instance.new("UIGradient")
			fade.Rotation = 90
			fade.Transparency = NumberSequence.new({
				NumberSequenceKeypoint.new(0, 1),
				NumberSequenceKeypoint.new(0.5, 0.25),
				NumberSequenceKeypoint.new(1, 1),
			})
			fade.Parent, ray.Parent = ray, sun
		end
		sun.Parent = menu.body.Parent
	end

	local found = {}
	function found.close()
		if frames then
			frames:Disconnect()
			frames = nil
		end
		menu.close()
	end
	-- Fills the window with something else. It does not open it.
	function found.show(item)
		if line then
			line:Destroy()
		end
		local color = ui.color(item.color or "gold")
		light(color)
		line = ui.row(menu.body, { gap = 14 })
		local tile = ui.panel(line, { name = "Tile", color = color, padding = 14, size = UDim2.fromOffset(124, 124) })
		ui.icon(tile, { icon = item.icon or "star", pixels = 96 })
		local words = ui.column(line, { gap = 4, size = UDim2.new(1, -138, 0, 0) })
		words.AutomaticSize = Enum.AutomaticSize.Y
		ui.text(words, { look = "small", color = "soft", text = item.rarity or "New" })
		ui.text(words, { look = "title", text = item.name })
		ui.text(words, { look = "small", text = item.text or "" })
		ui.button(words, { name = "Great", text = options.button or "Great!", color = "good", press = found.close })
	end
	function found.open()
		menu.open()
		core.effects.pop(line.Tile)
		if not frames and not GuiService.ReducedMotionEnabled then
			frames = RunService.PreRender:Connect(function(delta)
				sun.Rotation += delta * 14
				if not menu.isOpen() then -- it was closed with the X
					frames:Disconnect()
					frames = nil
				end
			end)
		end
	end
	found.show(options)
	return found
end
