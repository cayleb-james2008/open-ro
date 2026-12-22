-- The people of a story: real Roblox characters with six joints, dressed in free things that Roblox itself made.
local Players = game:GetService("Players")

local Face = require(script.Parent.Face)
local color = require(script.Parent.color)
local make = require(script.Parent.Make)
local wear = require(script.Parent.Wear)

local new, vec = CFrame.new, Vector3.new

-- Old hair from Roblox's shop. Newer hair is made for characters with more joints and does not show on these.
local HAIR = {
	["short brown"] = 32278814,
	["side brown"] = 20573078,
	["messy brown"] = 63690008,
	["shaggy brown"] = 417457139,
	["long brown"] = 29952810,
	["slick black"] = 15913837,
	["messy black"] = 295456068,
	["manga black"] = 398672920,
	["long black"] = 1772372988,
	["pony black"] = 1708329071,
	["pigtails black"] = 11913660,
	["braids"] = 3814476174,
	["shaved"] = 3814474927,
	["spiky blonde"] = 233615637,
	["long blonde"] = 13476917,
	["pony blonde"] = 398673196,
	["spiky ginger"] = 17877340,
	["long ginger"] = 13745548,
	["scene ginger"] = 323476364,
	["spiky red"] = 221175027,
	["shaggy red"] = 553722174,
	["spiky white"] = 3185830268,
	["messy blue"] = 76059443,
	["spiky blue"] = 451221329,
	["pony purple"] = 398673423,
	["pink"] = 451220849,
	["neon"] = 456225312,
	["beanie brown"] = 1772336109,
	["beanie black"] = 1103003368,
}
local GROWN = { afro = true, puffs = true, buzz = true } -- made of parts, in any color
local SHIRTS = {
	denim = 398633584,
	["black jacket"] = 607785314,
	["blue jacket"] = 144076358,
	jersey = 382538059,
	plaid = 398635081,
	["gray jacket"] = 398634295,
	teal = 382537702,
	pizza = 382537085,
	["leather jacket"] = 4047884046,
	stripes = 144076436,
}
local PANTS = {
	["black jeans"] = 398633812,
	["green jeans"] = 144076760,
	["sneakers"] = 382538503,
	["jean shorts"] = 382537950,
	["skater"] = 398635338,
	["ripped jeans"] = 398634487,
}
local SKIN = {
	light = "#ffcc99",
	tan = "#e0a878",
	brown = "#a5704a",
	dark = "#6e4a34",
	green = "#7dbb62",
	blue = "#a9c6f2",
	gray = "#9aa3b4",
	grey = "#9aa3b4",
}
local GLASSES = { shades = 376527500, aviators = 376526673 }

local Cast = {}

local function known(list, name, what)
	if type(name) == "number" then -- the number of something in Roblox's shop
		return name
	end
	if name and not list[name] then
		local names = {}
		for key in list do
			table.insert(names, key)
		end
		table.sort(names)
		error(`There is no {what} "{name}". There is: {table.concat(names, ", ")}`, 0)
	end
	return name and list[name]
end

-- One person, 5.5 studs high unless the story says otherwise.
function Cast.build(name, about)
	local description = Instance.new("HumanoidDescription")
	local skin = color(SKIN[about.skin or "light"] or about.skin)
	local grown = GROWN[about.hair]
	local hair = about.hair ~= "none" and not grown and known(HAIR, about.hair or "messy brown", "hair") or nil
	description.HairAccessory = hair and tostring(hair) or ""
	description.FaceAccessory = tostring(known(GLASSES, about.glasses, "glasses") or "")
	local shirt, pants = SHIRTS[about.shirt or "plaid"], PANTS[about.pants or "black jeans"]
	description.Shirt, description.Pants = shirt or 0, pants or 0
	local torso = shirt and skin or color(about.shirt)
	local legs = pants and skin or color(about.pants)
	description.HeadColor = skin
	description.TorsoColor, description.LeftArmColor, description.RightArmColor = torso, torso, torso
	description.LeftLegColor, description.RightLegColor = legs, legs
	local model
	for try = 1, 3 do -- the clothes come from Roblox, and that fails now and then
		local fine, made =
			pcall(Players.CreateHumanoidModelFromDescriptionAsync, Players, description, Enum.HumanoidRigType.R6)
		if fine then
			model = made
			break
		elseif try == 3 then
			error(`{name} could not be dressed: {made}`, 0)
		end
		task.wait(try * 2)
	end
	model.Name = name
	for _, thing in model:GetDescendants() do
		if thing:IsA("LuaSourceContainer") then
			thing:Destroy()
		elseif thing:IsA("BasePart") then
			thing.CanCollide, thing.CanTouch, thing.Anchored = false, false, false
		end
	end
	local head, root = model.Head, model.HumanoidRootPart
	local old = head:FindFirstChildOfClass("Decal")
	if old then
		old:Destroy()
	end
	root.Anchored = true
	local plate = make(model, vec(1.2, 1.2, 0.05), head.CFrame * new(0, 0, -0.62), skin, { clear = 1, shadow = false })
	plate.Name, plate.Anchored, plate.CanQuery = "Plate", false, false
	local weld = Instance.new("WeldConstraint")
	weld.Part0, weld.Part1, weld.Parent = head, plate, plate
	if grown then
		wear(about.hair, about["hair color"] and color(about["hair color"]), head, model)
	end
	if about.hat then
		wear(about.hat, about["hat color"] and color(about["hat color"]), head, model)
	end
	for kind, tint in about.wears or {} do
		wear(kind, if type(tint) == "string" then color(tint) else nil, model.Torso, model)
	end
	local human = model:FindFirstChildOfClass("Humanoid")
	human.DisplayDistanceType = Enum.HumanoidDisplayDistanceType.None
	human.EvaluateStateMachine = false
	if about.glow then
		local shine = Instance.new("Highlight")
		shine.FillTransparency, shine.OutlineColor, shine.OutlineTransparency = 0.94, color(about.glow), 0.1
		shine.FillColor, shine.DepthMode, shine.Parent = color(about.glow), Enum.HighlightDepthMode.Occluded, model
		local light = Instance.new("PointLight")
		light.Color, light.Range, light.Brightness, light.Parent = color(about.glow), 13, 0.5, model.Torso
	end
	local size = (about.high or 5.5) / 5.5
	if size ~= 1 then
		model:ScaleTo(size)
	end
	local joints = {}
	for _, joint in model:GetDescendants() do
		if joint:IsA("Motor6D") then
			joints[joint.Name] = { motor = joint, home = joint.C0 }
		end
	end
	return {
		name = name,
		model = model,
		size = size,
		joints = joints,
		high = 5.5 * size,
		face = Face.new(plate, about.eyes and color(about.eyes)),
	}
end

return Cast
