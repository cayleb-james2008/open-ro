-- How people move. Every pose is worked out from the time alone, so the same moment always looks the same.
local new, turn, rad, sin = CFrame.new, CFrame.Angles, math.rad, math.sin

-- now: seconds since the shot began. gone: studs walked, already divided by the size.
-- arms and legs: how far forward, then how far away from the body, in degrees. nod: head down. lean: body forward.
-- up: studs over the ground.
local MOVES = {}

function MOVES.stand(now)
	local slow = sin(now * 2.1)
	return { right = { 2, 5 + slow * 1.6 }, left = { 2, 5 + slow * 1.6 }, up = slow * 0.03, nod = sin(now * 0.9) * 2 }
end

local function step(gone, legs, arms, stride)
	local swing = sin(gone / stride * math.pi)
	return {
		right = { -swing * arms, 5 },
		left = { swing * arms, 5 },
		rightLeg = swing * legs,
		leftLeg = -swing * legs,
		up = math.abs(math.cos(gone / stride * math.pi)) * 0.16,
	}
end

function MOVES.walk(_, gone)
	return step(gone, 34, 32, 3.6)
end

function MOVES.run(_, gone)
	local pose = step(gone, 52, 66, 5.6)
	pose.lean, pose.up = 12, pose.up * 2.6
	return pose
end

function MOVES.sneak(now, gone)
	local pose = step(gone, 24, 8, 2.8)
	pose.right, pose.left, pose.lean, pose.nod = { 48 + sin(now * 3) * 4, 0 }, { 40 - sin(now * 3) * 4, 0 }, 16, -8
	return pose
end

function MOVES.reach(now, gone)
	local pose = step(gone, 26, 0, 3.4)
	pose.right, pose.left, pose.sway = { 92 + sin(now * 4) * 5, 2 }, { 84 - sin(now * 4) * 5, 2 }, sin(now * 3) * 4
	return pose
end

function MOVES.shake(now)
	local fast = sin(now * 46)
	return {
		right = { 74 + fast * 3, -12 },
		left = { 74 - fast * 3, -12 },
		sway = fast * 1.1,
		nod = 4 + fast * 1.4,
		up = 0,
	}
end

function MOVES.wave(now)
	return { right = { 172, 24 + sin(now * 10) * 20 }, left = { 2, 6 }, turn = sin(now * 5) * 4 }
end

function MOVES.point(now)
	return { right = { 92 + sin(now * 2) * 1.5, 4 }, left = { 2, 6 }, lean = 3 }
end

function MOVES.hold(now) -- beside the face, for everybody to see
	return { right = { 104 + sin(now * 2.4) * 2, 20 }, left = { 4, 8 }, turn = 4 }
end

function MOVES.carry(now, gone) -- in both arms, under the face, also while walking
	local pose, arm = step(gone, 26, 0, 3.4), 56 + sin(now * 2.2) * 1.5
	pose.right, pose.left, pose.lean = { arm, -4 }, { arm, -4 }, -4
	pose.up = if gone > 0 then pose.up else 0
	return pose
end

function MOVES.cheer(now)
	local hop = math.abs(sin(now * 7))
	return {
		right = { 168, 18 + sin(now * 14) * 9 },
		left = { 168, 18 - sin(now * 14) * 9 },
		up = hop * 1.25,
		nod = -10,
		rightLeg = -hop * 14,
		leftLeg = -hop * 14,
	}
end

function MOVES.jump(now)
	local part = math.clamp((now % 1.25 - 0.18) / 0.72, 0, 1)
	local high = 4 * part * (1 - part)
	return {
		right = { 150 * high, 12 },
		left = { 150 * high, 12 },
		up = high * 4.6,
		rightLeg = 18 * high,
		leftLeg = -24 * high,
	}
end

function MOVES.fall(now)
	local part = math.clamp((now - 0.25) / 0.45, 0, 1)
	part = part * part
	local still = sin(math.min(now * 9, 14)) * (1 - part) * 4
	return {
		right = { 60 + 90 * part, 30 },
		left = { 60 + 90 * part, 30 },
		back = 88 * part,
		up = -2.45 * part,
		nod = still,
		rightLeg = 26 * (1 - part) + 12,
		leftLeg = 8,
	}
end

function MOVES.lie()
	return { right = { 4, 10 }, left = { 4, 10 }, back = 90, up = -2.5 }
end

function MOVES.sit(now)
	return {
		right = { 34, 4 },
		left = { 34, 4 },
		rightLeg = 88,
		leftLeg = 88,
		up = -1.95 + sin(now * 2) * 0.02,
		nod = sin(now) * 3,
	}
end

function MOVES.swing(now)
	local part = now % 0.85 / 0.85
	local arm = if part < 0.45 then 176 * math.min(part / 0.3, 1) else 176 - 150 * math.min((part - 0.45) / 0.14, 1)
	return {
		right = { arm, 6 },
		left = { 12, 8 },
		lean = if part < 0.45 then -6 else 14,
		turn = if part < 0.45 then -14 else 16,
	}
end

function MOVES.dance(now)
	local beat = sin(now * 8)
	return {
		right = { 90 + beat * 70, 22 },
		left = { 90 - beat * 70, 22 },
		sway = beat * 8,
		up = math.abs(beat) * 0.35,
		turn = sin(now * 4) * 22,
		rightLeg = beat * 12,
		leftLeg = -beat * 12,
	}
end

function MOVES.float(now)
	return {
		right = { 18 + sin(now * 2) * 6, 26 },
		left = { 18 - sin(now * 2) * 6, 26 },
		up = 2.4 + sin(now * 2.4) * 0.45,
		lean = 6,
		rightLeg = -14,
		leftLeg = -20,
	}
end

local Moves = { names = {} }
for name in MOVES do
	table.insert(Moves.names, name)
end
table.sort(Moves.names)

function Moves.known(name)
	if not MOVES[name] then
		error(`Nobody can "{name}" yet. They can: {table.concat(Moves.names, ", ")}`, 0)
	end
end

-- Puts a person at a place on the ground, looking `yaw`, in the pose of this moment. look: how far the head turns, in degrees.
function Moves.pose(person, name, ground, yaw, now, gone, look)
	local pose, size, joints = MOVES[name](now, gone), person.size, person.joints
	local function limb(joint, side, forward, out)
		local found = joints[joint]
		found.motor.C0 = found.home * turn(0, 0, rad(forward or 0) * side) * turn(-rad(out or 0), 0, 0)
	end
	limb("Right Shoulder", 1, pose.right[1], pose.right[2])
	limb("Left Shoulder", -1, pose.left[1], pose.left[2])
	limb("Right Hip", 1, pose.rightLeg)
	limb("Left Hip", -1, pose.leftLeg)
	joints.Neck.motor.C0 = joints.Neck.home * turn(rad(pose.nod or 0), 0, rad(look or 0))
	person.model.HumanoidRootPart.CFrame = new(ground + Vector3.new(0, (3 + (pose.up or 0)) * size, 0))
		* turn(0, yaw + rad(pose.turn or 0), 0)
		* turn(rad((pose.back or 0) - (pose.lean or 0)), 0, rad(pose.sway or 0))
end

return Moves
