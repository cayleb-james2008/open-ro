--!nonstrict
-- Bursts, rising words, pops and shakes: they show up, stay few, clean up after themselves and respect "less movement".
local roblox = require("@lune/roblox")
local World = require("./World")
local check = require("./check")("effects")

local CFrame, UDim2, Vector3 = roblox.CFrame, roblox.UDim2, roblox.Vector3

local function open(calm)
	local core, server
	local world = World.new({
		rules = {
			newSave = function()
				return {}
			end,
			start = function(given)
				server = given
			end,
		},
		screens = {
			start = function(given)
				core = given
			end,
		},
	})
	local person = world.join(1001, { device = "phone", calm = calm })
	world.step(1)
	return world, person, core, server
end

local function ground(person)
	return person.game:GetService("Workspace"):FindFirstChildOfClass("Terrain")
end

-- What effects have left behind. The emitters of the bursts stay: they are used again.
local function rest(person)
	local count = 0
	for _, object in ground(person):GetChildren() do
		count += if object.Name == "Effect" then 1 else 0
	end
	for _, layer in person.gui:GetChildren() do
		if layer.Name == "Effects" then
			count += #layer:GetChildren()
		elseif layer.ClassName == "BillboardGui" then
			count += 1
		end
	end
	return count
end

do -- in every place a game may name
	local world, person, core = open()
	local objects, workspace = person.objects, person.game:GetService("Workspace")
	local part = objects.new("Part", workspace)
	local model = objects.new("Model", workspace)
	objects.new("Part", model)
	local point = objects.new("Attachment", part)
	local button = core.ui.button(core.ui.place("bottom"), { text = "Here" })
	world.step(0.1)
	for name, where in
		{
			position = Vector3.new(1, 2, 3),
			spot = CFrame.new(1, 2, 3),
			part = part,
			model = model,
			point = point,
			button = button,
		}
	do
		local before = #person.bursts
		core.effects.burst(where)
		core.effects.floatUp(where, "+5", { color = "gold" })
		world.step(0.1)
		check.that(rest(person) >= 2, `words show up at a {name}`)
		check.same(#person.bursts - before, if name == "button" then 0 else 2, `bits and a ring fly out of a {name}`)
		check.reads(person, if name == "button" then "+5" else "", "the words can be read")
		world.step(3)
		check.same(rest(person), 0, `nothing is left of them at a {name}`)
	end
	core.effects.burst(nil)
	core.effects.floatUp(nil, "+5")
	core.effects.pop(nil)
	check.same(rest(person), 0, "something that is not loaded is no mistake")
	check.quiet(world, "effects everywhere")
end

do -- bursts in the world: at the right place, in the right color, from the first moment on
	local early
	local world = World.new({
		rules = {
			newSave = function()
				return {}
			end,
		},
		screens = {
			start = function(core)
				early = core
				core.effects.burst(Vector3.new(7, 8, 9), { color = roblox.Color3.new(1, 0, 0) })
			end,
		},
	})
	local person = world.join(1001)
	world.step(1)
	check.same(#person.bursts, 2, "a burst in the first moment is seen")
	early.effects.burst(Vector3.new(1, 2, 3))
	world.step(0.1)
	local red, other = 0, 0
	for _, place in ground(person):GetChildren() do
		local bits = place:FindFirstChildOfClass("ParticleEmitter")
		if not bits then
			continue
		elseif place.WorldPosition == Vector3.new(7, 8, 9) then
			red += if bits.Color.Keypoints[2].Value == roblox.Color3.new(1, 0, 0) then 1 else 0
		elseif place.WorldPosition == Vector3.new(1, 2, 3) then
			other += 1
		end
	end
	check.that(red == 1 and other == 1, "each burst has its own place and color")
	check.quiet(world, "bursts in the first moment")
end

do -- many at once
	local world, person, core = open()
	local before = #ground(person):GetDescendants()
	for _ = 1, 100 do
		core.effects.burst(Vector3.zero)
		core.effects.floatUp(Vector3.zero, "+1")
	end
	world.step(0.05)
	check.that(rest(person) <= 60, `a hundred at once do not slow a phone down, not {rest(person)}`)
	check.that(#person.bursts <= 24, `nor do their bits: {#person.bursts} emitters at once`)
	world.step(3)
	check.same(#ground(person):GetDescendants(), before, "after many everything is as before")
	check.same(rest(person), 0, "after many nothing is left")
	core.effects.burst(Vector3.zero)
	world.step(0.1)
	check.that(#person.bursts > 24, "and then there are bursts again")
	check.quiet(world, "many effects")
end

do -- less movement
	local one, lively, core = open()
	core.effects.burst(Vector3.zero)
	one.step(0.1)
	local two, calm, quiet = open(true)
	quiet.effects.burst(Vector3.zero)
	two.step(0.1)
	check.same(#lively.bursts, 2, "usually a burst has bits and a ring")
	check.same(#calm.bursts, 1, "with less movement there is no ring")
	check.that(calm.bursts[1] < lively.bursts[1] / 2, "with less movement there are few bits")
end

do -- pop
	local world, person, core = open()
	local part = person.objects.new("Part", person.game:GetService("Workspace"))
	part.Size = Vector3.new(2, 4, 6)
	local label = core.ui.panel(core.ui.place("bottom"), { size = UDim2.fromOffset(80, 40) })
	local most = 0
	core.effects.pop(part)
	core.effects.pop(label)
	for _ = 1, 20 do
		core.effects.pop(part) -- again while it still moves
		world.step(1 / 30)
		most = math.max(most, part.Size.Y)
	end
	world.step(1)
	check.that(most > 4.2 and most < 5.5, `a pop is seen, and is small: up to {most}`)
	check.same(part.Size, Vector3.new(2, 4, 6), "after a pop it has its own size again")
	check.that(math.abs(label.Rotation) < 0.001, "after a pop it is straight again")
	check.quiet(world, "pop")
end

do -- shake
	local world, person, core = open()
	local camera = person.camera
	local home = CFrame.new(10, 20, 30)
	camera.CFrame = home
	core.effects.shake(1)
	local far = 0
	for _ = 1, 30 do
		world.step(1 / 60)
		far = math.max(far, (camera.CFrame.Position - home.Position).Magnitude)
	end
	check.that(far > 0.05 and far < 2, `a shake is seen, and is gentle: {far} studs`)
	world.step(1)
	check.that((camera.CFrame.Position - home.Position).Magnitude < 1e-4, "after a shake the camera is where it was")

	local other, somebody, calm = open(true)
	somebody.camera.CFrame = home
	calm.effects.shake(1)
	other.step(0.1)
	check.same(somebody.camera.CFrame, home, "with less movement nothing shakes")
	check.quiet(world, "shake")
end

do -- the server can ask for them
	local world, person, _, server = open()
	local session = world.session(person)
	server.tell(session, "burst", Vector3.new(0, 5, 0))
	server.tell(session, "floatUp", { at = Vector3.new(0, 5, 0), text = "+25", color = "good" })
	server.tellAll("shake", 0.4)
	world.step(0.2)
	check.same(#person.bursts, 2, "the server can ask for a burst")
	check.that(rest(person) >= 2, "the server can ask for rising words")
	check.quiet(world, "effects from the server")
end

return check.finish()
