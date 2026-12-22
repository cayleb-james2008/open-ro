-- Shows a new player one thing to do: a card at the top, an arrow over the place, and a line of stars that leads there.
-- local hint = FirstSteps(core, { text = "Go to the shop", place = workspace.Map.Shop, near = 8, -- a position, a part or a model
--     done = function() core.ui.toast("Well done!", { color = "good" }) end })
-- hint.open() hint.close() -- it closes by itself when the player is there
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

return function(core, options)
	local ui = core.ui
	local card = ui.panel(ui.place("top"), { name = "Hint", visible = false, padding = 9, color = "main" })
	local line = ui.row(card, { gap = 10 })
	ui.icon(line, { icon = options.icon or "map", pixels = 34 })
	ui.text(line, { text = options.text, size = UDim2.new(1, -34 - 74 - 20, 0, 40), lines = 2 })
	local far = ui.text(line, { name = "Far", text = "", align = "right", size = UDim2.fromOffset(74, 24) })
	local box, frames = nil, nil

	local function make(class, parent, properties)
		local object = Instance.new(class)
		for key, value in properties do
			object[key] = value
		end
		object.Parent = parent
		return object
	end
	local function goal()
		local place = options.place
		if typeof(place) == "Vector3" then
			return place
		elseif place:IsA("Model") then
			local middle, size = place:GetBoundingBox()
			return middle.Position - Vector3.new(0, size.Y / 2, 0)
		end
		return place.Position - Vector3.new(0, place.Size.Y / 2, 0)
	end

	local hint = {}
	function hint.close()
		if box then
			frames:Disconnect()
			box:Destroy()
			box = nil
		end
		card.Visible = false
	end
	function hint.open()
		hint.close()
		card.Visible = true
		box = make("Folder", workspace, { Name = "Hint" })
		local post = make(
			"Part",
			box,
			{ Anchored = true, CanCollide = false, CanQuery = false, Transparency = 1, Size = Vector3.one }
		)
		local from, to = make("Attachment", post, {}), make("Attachment", post, {})
		local color = ColorSequence.new(Color3.fromRGB(255, 226, 120))
		make("Beam", post, {
			Attachment0 = from,
			Attachment1 = to,
			Texture = "rbxasset://textures/particles/sparkles_main.dds",
			TextureMode = Enum.TextureMode.Static,
			TextureLength = 3,
			TextureSpeed = 1.2,
			Color = color,
			Width0 = 2.6,
			Width1 = 2.6,
			LightEmission = 0.8,
			LightInfluence = 0,
			Brightness = 3,
			FaceCamera = true,
			Segments = 1,
		})
		local sky = make(
			"BillboardGui",
			post,
			{ Size = UDim2.fromScale(4.4, 4.4), LightInfluence = 0, AlwaysOnTop = true, MaxDistance = 500 }
		)
		local arrow = ui.icon(sky, { icon = "up", color = "gold", size = UDim2.fromScale(1, 1) })
		arrow.Rotation = 180
		local time = 0
		frames = RunService.PreRender:Connect(function(delta)
			local character = Players.LocalPlayer.Character
			local root = character and character:FindFirstChild("HumanoidRootPart")
			if not root then
				return
			end
			time += delta
			local there = goal()
			local feet = root.Position - Vector3.new(0, 2.4, 0)
			post.CFrame = CFrame.new(there)
			from.WorldPosition, to.WorldPosition = feet, there + Vector3.new(0, 0.6, 0)
			sky.StudsOffsetWorldSpace = Vector3.new(0, 8 + math.sin(time * 4) * 0.8, 0)
			local distance = (feet - there).Magnitude
			far.Text = `{math.floor(distance)} m`
			if distance < (options.near or 8) then
				hint.close()
				if options.done then
					options.done()
				end
			end
		end)
	end
	return hint
end
