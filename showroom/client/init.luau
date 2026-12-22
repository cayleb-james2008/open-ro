-- The player's side of the showroom: it knows at which stand somebody is, plays it, and shows its number on a card.
local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")
local StarterGui = game:GetService("StarterGui")

local Layout = require(ReplicatedStorage.Shared.Layout)
local List = require(ReplicatedStorage.Shared.List)

local Card = require(script.Card)
local See = require(script.See)
local Settings = require(script.Parent.Core.Settings)
local Shows = require(script.Shows)

local NEAR = 6 -- studs from a stand, or from the best place in front of it
local STAY = 1.5 -- another stand has to be so much closer before it takes over
local DEEP = -35 -- whoever is lower has fallen off an island

-- How far somebody is from a stand, on the ground.
local function away(stand, position)
	local flat = Vector3.new(1, 0, 1)
	local edge = ((stand.place.Position - position) * flat).Magnitude - stand.base
	return math.min(math.max(edge, 0), ((Layout.viewer(stand) - position) * flat).Magnitude)
end

local function closest(stands, position, now)
	local best, least = nil, NEAR
	for number, stand in stands do
		local far = away(stand, position) - (if number == now then STAY else 0)
		if far < least then
			best, least = number, far
		end
	end
	return best
end

-- The large pictures over the islands turn slowly.
local function turnIcons(icons)
	local homes, time = {}, 0
	for _, icon in icons:GetChildren() do
		homes[icon] = icon:GetPivot()
	end
	RunService.PreRender:Connect(function(delta)
		if not Settings.calm() then
			time += delta
			for icon, home in homes do
				icon:PivotTo(home * CFrame.Angles(0, math.sin(time * 0.5) * 0.7, 0))
			end
		end
	end)
end

local function start(core)
	StarterGui:SetCoreGuiEnabled(Enum.CoreGuiType.PlayerList, false)
	local map = workspace:WaitForChild("Map")
	local home, stands, rows = map:WaitForChild("Stands"), Layout.stands(List), {}
	for _, row in List do
		rows[row.number] = row
	end
	turnIcons(map:WaitForChild("Icons"))

	local card, now, finish, safe = Card(core), nil, nil, nil
	local function leave()
		if finish then
			finish()
		end
		now, finish = nil, nil
		card.hide()
	end
	local function visit(number)
		local row, stand = rows[number], stands[number]
		now = number
		card.show(row, Layout.areas[stand.area].color)
		finish = Shows.start(core, row, stand, home:WaitForChild(tostring(number)))
	end
	local see = See(core, { stands = stands, rows = rows, home = home, leave = leave })

	while true do
		task.wait(0.1)
		card.fit()
		local character = Players.LocalPlayer.Character
		local root = character and character:FindFirstChild("HumanoidRootPart")
		local humanoid = character and character:FindFirstChildOfClass("Humanoid")
		if see.busy() or not root or not humanoid then
			continue
		elseif root.Position.Y < DEEP then
			-- Back to where the ground was, a little further in.
			root.AssemblyLinearVelocity = Vector3.zero
			character:PivotTo(CFrame.new(safe or Layout.middle(Layout.start).Position) + Vector3.new(0, 5, 0))
			continue
		elseif humanoid.FloorMaterial ~= Enum.Material.Air and root.Position.Y > 0 then
			safe = root.Position:Lerp(Vector3.new(0, root.Position.Y, 0), 0.03)
		end
		local number = closest(stands, root.Position, now)
		if number ~= now then
			leave()
			if number then
				visit(number)
			end
		end
	end
end

return { start = start }
