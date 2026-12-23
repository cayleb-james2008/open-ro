-- The stage of a story. `Stage.set(shot)` puts everything up, `Stage.show(t)` is one moment of it. `./ro video` films it.
local Http = game:GetService("HttpService")
local Selection = game:GetService("Selection")
local Storage = game:GetService("ServerStorage")

local Air = require(script.Air)
local Cast = require(script.Cast)
local light = require(script.Light)
local make = require(script.Make)
local Moves = require(script.Moves)
local thing = require(script.Things)
local Town = require(script.Town)
local View = require(script.View)

local DARK = { night = true, spooky = true, space = true }

local Stage = {}
local people, set, now = {}, nil, nil

local function fresh(name)
	local old = workspace:FindFirstChild(name)
	if old then
		old:Destroy()
	end
	local folder = Instance.new("Folder")
	folder.Name, folder.Parent = name, workspace
	return folder
end

local function build(scene)
	local place, mood, snow =
		scene["in"] or "street", scene.light or "sunny", scene.weather == "snow" or scene.light == "winter"
	local key = `{place} {mood} {snow}`
	if set and set.key == key then
		return
	end
	light(mood, place == "room")
	local home = fresh("Set")
	set = { key = key, home = home }
	if Town.places[place] then
		set.ground, set.walls, set.moves = Town.places[place](home, DARK[mood], snow)
	else
		local own = Storage.Own:FindFirstChild(place, true)
		if not own then
			error(
				`There is no place "{place}". There is: street, field, room, spotlight, or the name of a model in the game's assets folder`,
				0
			)
		end
		local copy = own:Clone()
		copy.Parent = home
		copy:PivotTo(CFrame.new())
		set.ground = { copy }
	end
	set.floor = RaycastParams.new()
	set.floor.FilterType, set.floor.FilterDescendantsInstances = Enum.RaycastFilterType.Include, set.ground
	return true
end

-- at = { right, away } in studs. Away from the camera is -Z.
local function spot(at, up)
	local x, z = at[1] or 0, -(at[2] or 0)
	local hit = workspace:Raycast(Vector3.new(x, 80, z), Vector3.new(0, -160, 0), set.floor)
	return Vector3.new(x, (hit and hit.Position.Y or 0) + (up or 0), z)
end

function Stage.set(text)
	local shot = Http:JSONDecode(text)
	local scene = shot.scene
	local rebuilt = build(scene)
	for name, person in people do
		if not shot.cast[name] or person.looks ~= Http:JSONEncode(shot.cast[name]) then
			person.model:Destroy()
			people[name] = nil
		else
			person.model.Parent = nil -- only who is in this shot comes back
		end
	end
	local dressed = false
	now = { shot = scene, long = shot.seconds, all = {}, props = fresh("Props"), effects = {} }
	for _, about in scene.who or {} do
		local looks = shot.cast[about.is]
		if not looks then
			error(`"{about.is}" is not in "cast"`, 0)
		end
		Moves.known(about.does or "stand")
		local person = people[about.is]
		if not person then
			person = Cast.build(about.is, looks)
			person.looks = Http:JSONEncode(looks)
			people[about.is], dressed = person, true
		end
		person.model.Parent = workspace
		local key -- at night a warm light in front of the face, or everybody is blue. Who glows has a light of their own.
		if DARK[scene.light] and not looks.glow then
			key = make(now.props, Vector3.one * 0.1, CFrame.new(), Color3.new(), { clear = 1, shadow = false })
			local glow = Instance.new("PointLight")
			glow.Color, glow.Brightness, glow.Range, glow.Parent = Color3.fromRGB(255, 208, 172), 0.28, 8 * person.size, key
		end
		table.insert(now.all, {
			key = key,
			name = about.is,
			person = person,
			model = person.model,
			about = about,
			wide = 3.4 * person.size,
			high = person.high,
		})
	end
	for _, about in scene.things or {} do
		table.insert(now.all, thing(about, now.props))
	end
	for _, about in scene.effects or {} do
		table.insert(now.effects, { about = about, show = Air.effect(now.props, about.is, about.color) })
	end
	now.air = scene.weather and Air.weather(now.props, scene.weather)
	if dressed then -- clothes and pictures come from Roblox: without this the first frames are grey
		game:GetService("ContentProvider"):PreloadAsync({ workspace })
	end
	now.camera = if type(scene.camera) == "string" then { shot = scene.camera } else scene.camera or {}
	for _, one in workspace:GetDescendants() do -- Studio draws lines around what lies under the mouse, and around what is chosen
		if one:IsA("BasePart") then
			one.Locked = true
		end
	end
	Selection:Set({})
	Stage.show(0)
	return if dressed or rebuilt then "new" else "ok"
end

local function named(name)
	for _, one in now.all do
		if one.name == name then
			return one
		end
	end
	error(`Nobody and nothing is called "{name}" in this shot`, 0)
end

-- Where somebody is at this moment, and how far they have walked.
local function walk(one, part)
	local about = one.about
	local from, to = about.at or { 0, 0 }, about.to
	if not to then
		return spot(from, about.up), 0
	end
	local at = { from[1] + (to[1] - from[1]) * part, from[2] + (to[2] - from[2]) * part }
	return spot(at, about.up), math.sqrt((to[1] - from[1]) ^ 2 + (to[2] - from[2]) ^ 2) * part
end

local function hand(one, side)
	local arm = one.model[side]
	return (arm.CFrame * CFrame.new(0, -arm.Size.Y / 2, 0)).Position
end

local function yaw(one, camera)
	local about, faces = one.about, one.about.faces
	if type(faces) == "number" then
		return math.rad(faces)
	elseif faces == "away" then
		return camera
	elseif faces and faces ~= "camera" then
		local gap = named(faces).at - one.at
		local straight = math.atan2(-gap.X, -gap.Z)
		-- An actor turns a little to the audience, or nobody sees the face.
		local off = (straight - camera - math.pi + math.pi) % (2 * math.pi) - math.pi
		return camera + math.pi + math.clamp(off, -1.05, 1.05)
	elseif about.to and not faces then
		return math.atan2(-(about.to[1] - about.at[1]), about.to[2] - about.at[2])
	end
	return camera + math.pi
end

local function moved(one, t)
	local about, cf = one.about, CFrame.new(one.at)
	local does = about.does
	local high = if does == "float"
		then 0.5 + math.sin(t * 2.2) * 0.35
		elseif does == "drop" then math.abs(math.cos(math.min(t * 3.4, 7.85))) * 16 * math.exp(-t * 2.4)
		else 0
	if does == "grow" then -- from small to its full size, with a little jump at the end
		local part = math.min(t / math.max(now.long * 0.7, 0.4), 1)
		one.model:ScaleTo(one.scale * math.max(0.25, 0.4 + 0.6 * part + math.sin(part * math.pi) * 0.12))
	end
	-- A floating picture only bobs: turned sideways nobody could see what is on it.
	local spin = if does == "spin" or (does == "float" and not about.image) then t * 1.1 else 0
	local lean = if does == "shake" then math.sin(t * 44) * 0.05 else 0
	return cf * CFrame.new(0, high, 0) * CFrame.Angles(0, math.pi + math.rad(about.turn or 0) + spin, lean)
end

-- One moment. angle: how much the camera sees from top to bottom. Returns where it stands and where it looks.
function Stage.show(t, angle)
	local part, turned = math.clamp(t / now.long, 0, 1), math.rad(now.camera.from or 0)
	for _, one in now.all do
		one.at, one.gone = walk(one, part)
	end
	for _, one in now.all do
		if one.person then
			local about = one.about
			local does = about.does or (about.to and "walk" or "stand")
			Moves.pose(one.person, does, one.at, yaw(one, turned), t, one.gone / one.person.size, about.head)
			one.person.face:show(about.face or "neutral", t, about.talks)
			if one.key then
				local head = one.model.Head.CFrame
				one.key.Position = head.Position + (head.LookVector * 3.6 + Vector3.new(0, 1, 0)) * one.person.size
			end
		elseif one.about.held then
			local holder = named(one.about.held)
			local at = hand(holder, "Right Arm")
			if holder.about.does == "carry" then -- in both arms, against the body
				at = at:Lerp(hand(holder, "Left Arm"), 0.5)
			end
			local front = Vector3.new(math.sin(turned), 0, math.cos(turned)) * (if one.about.image then 0.7 else 0) -- or the hand comes through the picture
			one.at = at + front * holder.person.size - Vector3.new(0, one.high * 0.12, 0)
			one.model:PivotTo(
				CFrame.new(one.at) * CFrame.Angles(0, turned + math.pi + math.rad(one.about.turn or 0), 0)
			)
		else
			one.model:PivotTo(moved(one, t))
			if one.about.does == "open" then
				one:open(math.min(t / math.max(now.long * 0.5, 0.4), 1))
			end
		end
	end
	local on = now.camera.on
	local boxes, seen = {}, {}
	for _, one in now.all do
		if
			on == nil and #boxes == 0 and not one.about.held
			or on == one.name
			or type(on) == "table" and table.find(on, one.name)
			or seen[one.about.held] -- what somebody holds belongs in the picture with them
		then
			seen[one.name] = true
			table.insert(
				boxes,
				{ middle = one.at, wide = if one.person then 2.6 * one.person.size else one.wide, high = one.high }
			)
		end
	end
	if #boxes == 0 then
		boxes[1] =
			{ middle = spot(type(on) == "table" and type(on[1]) == "number" and on or { 0, 0 }), wide = 6, high = 8 }
	end
	local cf = View.place(boxes, now.camera, part, t)
	now.cf, now.boxes = cf, boxes
	for _, wall in set.walls or {} do -- the camera looks through a wall it stands behind
		local middle = wall:GetBoundingBox().Position
		local hide = (cf.Position - middle):Dot(Vector3.new(middle.X, 0, middle.Z)) > 0
			and (cf.Position - middle).Magnitude > 0
		for _, one in wall:GetChildren() do
			one.Transparency = if hide then 1 else 0
		end
	end
	if set.moves then
		set.moves(t)
	end
	if now.air then
		now.air(t, boxes[1].middle, cf)
	end
	for _, effect in now.effects do
		local since = t - (effect.about.from or 0)
		local one = if effect.about.on then named(effect.about.on) else now.all[1]
		if since >= 0 and one then
			effect.show(since, one.at, one.wide, one.high, cf)
		end
	end
	return Http:JSONEncode(View.use(cf, angle))
end

-- What a viewer could not see right now, as sentences.
function Stage.look()
	local wrong = {}
	for _, box in now.boxes do
		for _, one in now.all do
			if one.person and one.at == box.middle then
				local head = one.model.Head
				local x, y, far = View.spot(now.cf, head.Position)
				if far < 0 or x < 0.08 or x > 0.92 or y < 0.04 or y > 0.62 then
					table.insert(wrong, `the face of {one.name} is not in the picture`)
				end
				local ray = RaycastParams.new()
				ray.FilterDescendantsInstances = { one.model }
				local hit = workspace:Raycast(now.cf.Position, (head.Position - now.cf.Position) * 0.97, ray)
				if hit and hit.Instance.Transparency < 0.5 then
					local what = hit.Instance:FindFirstAncestorOfClass("Model")
					table.insert(wrong, `{what and what.Name or "something"} stands in front of the face of {one.name}`)
				end
			end
		end
	end
	return Http:JSONEncode({ wrong = wrong })
end

return Stage
