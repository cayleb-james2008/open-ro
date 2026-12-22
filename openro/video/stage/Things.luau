-- The things in a scene: the stage's own models, the game's own models, and pictures on a card.
local Storage = game:GetService("ServerStorage")

local color = require(script.Parent.color)
local make = require(script.Parent.Make)
local Town = require(script.Parent.Town)

local DOES = { "drop", "float", "grow", "open", "shake", "spin", "stand" }
-- The parts that turn when something opens, and how far.
local OPENS = {
	Lid = Vector3.new(math.rad(105), 0),
	LeftDoor = Vector3.new(0, math.rad(95)),
	RightDoor = Vector3.new(0, math.rad(-95)),
}

local function size(model)
	local _, box = model:GetBoundingBox()
	return box
end

local function picture(about)
	local wide = about.high * (about.shape or 0.72)
	local model = Instance.new("Model")
	local card =
		make(model, Vector3.new(wide, about.high, 0.16), CFrame.new(0, about.high / 2, 0), color(about.color or "gold"))
	for _, face in { Enum.NormalId.Front, Enum.NormalId.Back } do
		local gui = Instance.new("SurfaceGui")
		gui.Face, gui.LightInfluence, gui.SizingMode, gui.PixelsPerStud, gui.Parent =
			face, 0.2, Enum.SurfaceGuiSizingMode.PixelsPerStud, 110, card
		local image = Instance.new("ImageLabel")
		image.Size, image.Position, image.BorderSizePixel = UDim2.fromScale(0.92, 0.94), UDim2.fromScale(0.04, 0.03), 0
		image.ScaleType, image.Image, image.Parent = Enum.ScaleType.Crop, `rbxassetid://{about.image}`, gui
	end
	model.PrimaryPart, model.WorldPivot = card, CFrame.new()
	return model
end

return function(about, home)
	if about.does and not table.find(DOES, about.does) then
		error(`Things cannot "{about.does}". They can: {table.concat(DOES, ", ")}`, 0)
	end
	about.high = about.high or (about.image and 4)
	local own = Storage.Own:FindFirstChild(about.is or "", true)
	local model = if about.image
		then picture(about)
		elseif own then own:Clone()
		else Town.prop(about.is or "", { color = about.color and color(about.color), text = about.text })
	if not model then
		error(
			`There is no thing "{about.is}". It is chest, crate, crystal, gate, sign, another model in the stage's props folder, or one in the game's assets folder`,
			0
		)
	end
	if not model:IsA("Model") then
		local whole = Instance.new("Model")
		model.Parent, model = whole, whole
	end
	for _, one in model:GetDescendants() do
		if one:IsA("LuaSourceContainer") then
			one:Destroy()
		elseif one:IsA("BasePart") then
			one.Anchored, one.CanCollide = true, false
			if about.tint then -- frozen, burnt or golden: every color goes halfway to this one
				one.Color = one.Color:Lerp(color(about.tint), 0.5)
			end
		end
	end
	if about.high then
		model:ScaleTo(model:GetScale() * about.high / size(model).Y)
	end
	local middle, box = model:GetBoundingBox()
	model.WorldPivot = CFrame.new(middle.Position - Vector3.new(0, box.Y / 2, 0))
		* (if own then model:GetPivot().Rotation else CFrame.new()) -- it stands on its feet
	model.Name, model.Parent = about.name or about.is or "picture", home
	local doors = {}
	for name, far in OPENS do
		local door = model:FindFirstChild(name)
		if door then
			doors[door] = { model:GetPivot():ToObjectSpace(door:GetPivot()), far }
		end
	end
	return {
		open = function(_, part) -- part: from 0, closed, to 1, open
			for door, how in doors do
				door:PivotTo(model:GetPivot() * how[1] * CFrame.Angles(how[2].X * part, how[2].Y * part, 0))
			end
		end,
		name = about.name or about.is or "picture",
		model = model,
		scale = model:GetScale(),
		wide = math.max(box.X, box.Z),
		high = box.Y,
		about = about,
	}
end
