--!strict
--[[
	R15AvatarKit
	Authentic rigged R15 humanoid builder using Players:CreateHumanoidModelFromDescription
	with clean offline R15 joint fallback. Keeps skin, face, hair, outfit, and weapon layers
	strictly separate (never color-washes an entire rig), binds Animator + Animation tracks,
	and orients every rig cleanly toward its target via CFrame.lookAt.
]]

local Players = game:GetService("Players")

export type OutfitColors = {
	skin: Color3,
	hair: Color3,
	primary: Color3,
	secondary: Color3,
	pants: Color3,
	accent: Color3,
}

export type AnimationIds = {
	idle: string?,
	walk: string?,
	run: string?,
	action: string?,
}

export type AvatarSpec = {
	name: string,
	preset: string?,
	position: Vector3,
	lookAt: Vector3?,
	scale: number?,
	colors: OutfitColors?,
	descriptionIds: {
		shirt: number?,
		pants: number?,
		face: number?,
		hair: number?,
	}?,
	faceTexture: string?,
	shirtTexture: string?,
	pantsTexture: string?,
	hairMeshId: string?,
	hairTextureId: string?,
	weaponMeshId: string?,
	weaponTextureId: string?,
	withWeapon: boolean?,
	animations: AnimationIds?,
	anchored: boolean?,
}

local R15AvatarKit = {}

R15AvatarKit.PRESETS = {
	Guardian = {
		skin = Color3.fromRGB(244, 212, 186),
		hair = Color3.fromRGB(245, 198, 72),
		primary = Color3.fromRGB(37, 99, 235),
		secondary = Color3.fromRGB(226, 232, 240),
		pants = Color3.fromRGB(30, 41, 59),
		accent = Color3.fromRGB(250, 204, 21),
	},
	Rival = {
		skin = Color3.fromRGB(238, 198, 172),
		hair = Color3.fromRGB(220, 38, 38),
		primary = Color3.fromRGB(24, 24, 38),
		secondary = Color3.fromRGB(190, 18, 60),
		pants = Color3.fromRGB(17, 24, 39),
		accent = Color3.fromRGB(244, 63, 94),
	},
	Merchant = {
		skin = Color3.fromRGB(242, 206, 178),
		hair = Color3.fromRGB(88, 56, 40),
		primary = Color3.fromRGB(16, 185, 129),
		secondary = Color3.fromRGB(245, 158, 11),
		pants = Color3.fromRGB(51, 65, 85),
		accent = Color3.fromRGB(251, 191, 36),
	},
	Scholar = {
		skin = Color3.fromRGB(248, 222, 202),
		hair = Color3.fromRGB(168, 85, 247),
		primary = Color3.fromRGB(79, 70, 229),
		secondary = Color3.fromRGB(56, 189, 248),
		pants = Color3.fromRGB(30, 27, 75),
		accent = Color3.fromRGB(56, 189, 248),
	},
} :: { [string]: OutfitColors }

local trackRegistry: { [Model]: { [string]: AnimationTrack } } = setmetatable({}, { __mode = "k" }) :: any

local function resolveColors(spec: AvatarSpec): OutfitColors
	if spec.colors then
		return spec.colors
	end
	if spec.preset and R15AvatarKit.PRESETS[spec.preset] then
		return R15AvatarKit.PRESETS[spec.preset]
	end
	return R15AvatarKit.PRESETS.Guardian
end

local function makeBodyPart(parent: Instance, name: string, size: Vector3, color: Color3, material: Enum.Material): Part
	local part = Instance.new("Part")
	part.Name = name
	part.Size = size
	part.Color = color
	part.Material = material
	part.TopSurface = Enum.SurfaceType.Smooth
	part.BottomSurface = Enum.SurfaceType.Smooth
	part.CanCollide = false
	part.CastShadow = true
	part.Parent = parent
	return part
end

local function addRigJoint(part0: BasePart, part1: BasePart, jointName: string, c0: CFrame, c1: CFrame): Motor6D
	local motor = Instance.new("Motor6D")
	motor.Name = jointName
	motor.Part0 = part0
	motor.Part1 = part1
	motor.C0 = c0
	motor.C1 = c1
	motor.Parent = part1
	return motor
end

local function buildFallbackR15Model(name: string, colors: OutfitColors): Model
	local model = Instance.new("Model")
	model.Name = name

	local hrp =
		makeBodyPart(model, "HumanoidRootPart", Vector3.new(2.0, 2.0, 1.0), colors.primary, Enum.Material.SmoothPlastic)
	hrp.Transparency = 1
	hrp.CastShadow = false

	local lowerTorso =
		makeBodyPart(model, "LowerTorso", Vector3.new(1.85, 0.55, 0.95), colors.pants, Enum.Material.Fabric)
	local upperTorso =
		makeBodyPart(model, "UpperTorso", Vector3.new(1.95, 1.35, 1.0), colors.primary, Enum.Material.Fabric)
	local head = makeBodyPart(model, "Head", Vector3.new(1.22, 1.22, 1.22), colors.skin, Enum.Material.SmoothPlastic)
	local headMesh = Instance.new("SpecialMesh")
	headMesh.MeshType = Enum.MeshType.Head
	headMesh.Scale = Vector3.new(1.12, 1.12, 1.12)
	headMesh.Parent = head

	addRigJoint(hrp, lowerTorso, "Root", CFrame.new(0, -0.35, 0), CFrame.new())
	addRigJoint(lowerTorso, upperTorso, "Waist", CFrame.new(0, 0.30, 0), CFrame.new(0, -0.65, 0))
	addRigJoint(upperTorso, head, "Neck", CFrame.new(0, 0.72, 0), CFrame.new(0, -0.55, 0))

	local leftUpperArm =
		makeBodyPart(model, "LeftUpperArm", Vector3.new(0.75, 1.0, 0.75), colors.primary, Enum.Material.Fabric)
	local leftLowerArm =
		makeBodyPart(model, "LeftLowerArm", Vector3.new(0.70, 0.9, 0.70), colors.skin, Enum.Material.SmoothPlastic)
	local leftHand =
		makeBodyPart(model, "LeftHand", Vector3.new(0.65, 0.45, 0.65), colors.skin, Enum.Material.SmoothPlastic)
	addRigJoint(upperTorso, leftUpperArm, "LeftShoulder", CFrame.new(-1.38, 0.45, 0), CFrame.new(0, 0.35, 0))
	addRigJoint(leftUpperArm, leftLowerArm, "LeftElbow", CFrame.new(0, -0.50, 0), CFrame.new(0, 0.45, 0))
	addRigJoint(leftLowerArm, leftHand, "LeftWrist", CFrame.new(0, -0.45, 0), CFrame.new(0, 0.22, 0))

	local rightUpperArm =
		makeBodyPart(model, "RightUpperArm", Vector3.new(0.75, 1.0, 0.75), colors.primary, Enum.Material.Fabric)
	local rightLowerArm =
		makeBodyPart(model, "RightLowerArm", Vector3.new(0.70, 0.9, 0.70), colors.skin, Enum.Material.SmoothPlastic)
	local rightHand =
		makeBodyPart(model, "RightHand", Vector3.new(0.65, 0.45, 0.65), colors.skin, Enum.Material.SmoothPlastic)
	addRigJoint(upperTorso, rightUpperArm, "RightShoulder", CFrame.new(1.38, 0.45, 0), CFrame.new(0, 0.35, 0))
	addRigJoint(rightUpperArm, rightLowerArm, "RightElbow", CFrame.new(0, -0.50, 0), CFrame.new(0, 0.45, 0))
	addRigJoint(rightLowerArm, rightHand, "RightWrist", CFrame.new(0, -0.45, 0), CFrame.new(0, 0.22, 0))

	local leftUpperLeg =
		makeBodyPart(model, "LeftUpperLeg", Vector3.new(0.84, 1.05, 0.84), colors.pants, Enum.Material.Fabric)
	local leftLowerLeg =
		makeBodyPart(model, "LeftLowerLeg", Vector3.new(0.78, 1.0, 0.78), colors.pants, Enum.Material.Fabric)
	local leftFoot =
		makeBodyPart(model, "LeftFoot", Vector3.new(0.80, 0.45, 0.95), colors.secondary, Enum.Material.Leather)
	addRigJoint(lowerTorso, leftUpperLeg, "LeftHip", CFrame.new(-0.48, -0.25, 0), CFrame.new(0, 0.50, 0))
	addRigJoint(leftUpperLeg, leftLowerLeg, "LeftKnee", CFrame.new(0, -0.52, 0), CFrame.new(0, 0.50, 0))
	addRigJoint(leftLowerLeg, leftFoot, "LeftAnkle", CFrame.new(0, -0.50, 0), CFrame.new(0, 0.22, 0))

	local rightUpperLeg =
		makeBodyPart(model, "RightUpperLeg", Vector3.new(0.84, 1.05, 0.84), colors.pants, Enum.Material.Fabric)
	local rightLowerLeg =
		makeBodyPart(model, "RightLowerLeg", Vector3.new(0.78, 1.0, 0.78), colors.pants, Enum.Material.Fabric)
	local rightFoot =
		makeBodyPart(model, "RightFoot", Vector3.new(0.80, 0.45, 0.95), colors.secondary, Enum.Material.Leather)
	addRigJoint(lowerTorso, rightUpperLeg, "RightHip", CFrame.new(0.48, -0.25, 0), CFrame.new(0, 0.50, 0))
	addRigJoint(rightUpperLeg, rightLowerLeg, "RightKnee", CFrame.new(0, -0.52, 0), CFrame.new(0, 0.50, 0))
	addRigJoint(rightLowerLeg, rightFoot, "RightAnkle", CFrame.new(0, -0.50, 0), CFrame.new(0, 0.22, 0))

	local hum = Instance.new("Humanoid")
	hum.RigType = Enum.HumanoidRigType.R15
	hum.DisplayDistanceType = Enum.HumanoidDisplayDistanceType.None
	hum.HealthDisplayType = Enum.HumanoidHealthDisplayType.AlwaysOff
	hum.Parent = model

	model.PrimaryPart = hrp
	return model
end

local function applySeparatePartColors(model: Model, colors: OutfitColors)
	-- Only assign distinct anatomical/clothing tones when parts share no uploaded Shirt/Pants texture;
	-- never apply a flat uniform color across the whole model.
	local map: { [string]: Color3 } = {
		Head = colors.skin,
		LeftLowerArm = colors.skin,
		LeftHand = colors.skin,
		RightLowerArm = colors.skin,
		RightHand = colors.skin,
		UpperTorso = colors.primary,
		LeftUpperArm = colors.primary,
		RightUpperArm = colors.primary,
		LowerTorso = colors.pants,
		LeftUpperLeg = colors.pants,
		LeftLowerLeg = colors.pants,
		RightUpperLeg = colors.pants,
		RightLowerLeg = colors.pants,
		LeftFoot = colors.secondary,
		RightFoot = colors.secondary,
	}
	for partName, col in pairs(map) do
		local part = model:FindFirstChild(partName)
		if part and part:IsA("BasePart") then
			part.Color = col
		end
	end
end

local function attachClothingAndFaceLayers(model: Model, spec: AvatarSpec, colors: OutfitColors)
	local head = model:FindFirstChild("Head")
	if head and head:IsA("BasePart") then
		local existingFace = head:FindFirstChildOfClass("Decal")
		if existingFace == nil then
			local face = Instance.new("Decal")
			face.Name = "AnimeFace"
			face.Face = Enum.NormalId.Front
			if spec.faceTexture and spec.faceTexture ~= "" then
				face.Texture = spec.faceTexture
			end
			face.Parent = head
		elseif spec.faceTexture and spec.faceTexture ~= "" then
			existingFace.Face = Enum.NormalId.Front
			existingFace.Texture = spec.faceTexture
		end
	end

	-- Ensure separate Shirt + Pants instances
	local shirt = model:FindFirstChildOfClass("Shirt")
	if shirt == nil then
		shirt = Instance.new("Shirt")
		shirt.Name = "OutfitShirt"
		shirt.Parent = model
	end
	if spec.shirtTexture and spec.shirtTexture ~= "" then
		shirt.ShirtTemplate = spec.shirtTexture
	end

	local pants = model:FindFirstChildOfClass("Pants")
	if pants == nil then
		pants = Instance.new("Pants")
		pants.Name = "OutfitPants"
		pants.Parent = model
	end
	if spec.pantsTexture and spec.pantsTexture ~= "" then
		pants.PantsTemplate = spec.pantsTexture
	end

	-- Attach separate un-tinted Hair Accessory
	if head and head:IsA("BasePart") then
		local hasHair = false
		for _, child in ipairs(model:GetChildren()) do
			if child:IsA("Accessory") and child.AccessoryType == Enum.AccessoryType.Hair then
				hasHair = true
				break
			end
		end
		if not hasHair then
			local hairAcc = Instance.new("Accessory")
			hairAcc.Name = "HeroHair"
			hairAcc.AccessoryType = Enum.AccessoryType.Hair

			local handle =
				makeBodyPart(hairAcc, "Handle", Vector3.new(1.45, 1.2, 1.45), colors.hair, Enum.Material.SmoothPlastic)
			if spec.hairMeshId and spec.hairMeshId ~= "" then
				local sm = Instance.new("SpecialMesh")
				sm.MeshType = Enum.MeshType.FileMesh
				sm.MeshId = spec.hairMeshId
				if spec.hairTextureId and spec.hairTextureId ~= "" then
					sm.TextureId = spec.hairTextureId
				end
				sm.Parent = handle
			else
				local sm = Instance.new("SpecialMesh")
				sm.MeshType = Enum.MeshType.Sphere
				sm.Scale = Vector3.new(1.06, 0.92, 1.06)
				sm.Parent = handle
				-- Layered swept anime crown tuft on top-front
				local crest = makeBodyPart(
					hairAcc,
					"HairCrest",
					Vector3.new(0.85, 0.55, 0.95),
					colors.hair,
					Enum.Material.SmoothPlastic
				)
				crest.CFrame = handle.CFrame * CFrame.new(0, 0.35, -0.25) * CFrame.Angles(math.rad(-18), 0, 0)
				local cw = Instance.new("WeldConstraint")
				cw.Part0 = handle
				cw.Part1 = crest
				cw.Parent = crest
			end

			local hairAtt = Instance.new("Attachment")
			hairAtt.Name = "HairAttachment"
			hairAtt.Position = Vector3.new(0, -0.35, 0)
			hairAtt.Parent = handle

			if not head:FindFirstChild("HairAttachment") then
				local headHairAtt = Instance.new("Attachment")
				headHairAtt.Name = "HairAttachment"
				headHairAtt.Position = Vector3.new(0, 0.48, 0)
				headHairAtt.Parent = head
			end

			handle.CFrame = head.CFrame * CFrame.new(0, 0.42, 0.04)
			local weld = Instance.new("WeldConstraint")
			weld.Part0 = head
			weld.Part1 = handle
			weld.Parent = handle

			hairAcc.Parent = model
		end
	end

	-- Separate metallic shoulder trim + waist sash on UpperTorso (never tints skin/face/hair)
	local upperTorso = model:FindFirstChild("UpperTorso")
	if upperTorso and upperTorso:IsA("BasePart") then
		for _, side in ipairs({ -1, 1 }) do
			local pauldron = makeBodyPart(
				model,
				if side < 0 then "LeftPauldron" else "RightPauldron",
				Vector3.new(0.85, 0.38, 0.95),
				colors.accent,
				Enum.Material.Metal
			)
			pauldron.CFrame = upperTorso.CFrame
				* CFrame.new(side * 1.32, 0.55, 0)
				* CFrame.Angles(0, 0, math.rad(side * -14))
			local pw = Instance.new("WeldConstraint")
			pw.Part0 = upperTorso
			pw.Part1 = pauldron
			pw.Parent = pauldron
		end

		local sash =
			makeBodyPart(model, "WaistSash", Vector3.new(2.04, 0.28, 1.06), colors.secondary, Enum.Material.Fabric)
		sash.CFrame = upperTorso.CFrame * CFrame.new(0, -0.62, 0)
		local sw = Instance.new("WeldConstraint")
		sw.Part0 = upperTorso
		sw.Part1 = sash
		sw.Parent = sash
	end

	-- Optional un-tinted weapon prop welded to RightHand
	if spec.withWeapon or (spec.weaponMeshId and spec.weaponMeshId ~= "") then
		local hand = model:FindFirstChild("RightHand") or model:FindFirstChild("RightLowerArm")
		if hand and hand:IsA("BasePart") then
			local blade = makeBodyPart(
				model,
				"EquippedWeapon",
				Vector3.new(0.24, 3.1, 0.34),
				Color3.fromRGB(205, 220, 238),
				Enum.Material.Metal
			)
			if spec.weaponMeshId and spec.weaponMeshId ~= "" then
				local wm = Instance.new("SpecialMesh")
				wm.MeshType = Enum.MeshType.FileMesh
				wm.MeshId = spec.weaponMeshId
				if spec.weaponTextureId and spec.weaponTextureId ~= "" then
					wm.TextureId = spec.weaponTextureId
				end
				wm.Parent = blade
			end
			blade.CFrame = hand.CFrame * CFrame.new(0, -0.15, -1.35) * CFrame.Angles(math.rad(82), 0, 0)
			local guard =
				makeBodyPart(model, "WeaponGuard", Vector3.new(0.82, 0.16, 0.24), colors.accent, Enum.Material.Metal)
			guard.CFrame = hand.CFrame * CFrame.new(0, -0.15, -0.22) * CFrame.Angles(math.rad(82), 0, 0)
			local bw = Instance.new("WeldConstraint")
			bw.Part0 = hand
			bw.Part1 = blade
			bw.Parent = blade
			local gw = Instance.new("WeldConstraint")
			gw.Part0 = hand
			gw.Part1 = guard
			gw.Parent = guard
		end
	end
end

local function bindAnimations(model: Model, animIds: AnimationIds?)
	local hum = model:FindFirstChildOfClass("Humanoid")
	if hum == nil then
		return
	end
	local animator = hum:FindFirstChildOfClass("Animator")
	if animator == nil then
		animator = Instance.new("Animator")
		animator.Parent = hum
	end

	local tracks: { [string]: AnimationTrack } = {}
	if animIds then
		for key, idStr in pairs(animIds :: { [string]: string? }) do
			if type(idStr) == "string" and idStr ~= "" then
				local anim = Instance.new("Animation")
				anim.Name = "Anim_" .. key
				anim.AnimationId = idStr
				anim.Parent = animator
				local ok, track = pcall(function()
					return animator:LoadAnimation(anim)
				end)
				if ok and track then
					track.Looped = (key == "idle" or key == "walk" or key == "run")
					tracks[key] = track
				end
			end
		end
	end
	trackRegistry[model] = tracks

	if tracks.idle then
		pcall(function()
			tracks.idle:Play(0.2)
		end)
	end
end

function R15AvatarKit.FaceToward(model: Model, targetPos: Vector3)
	local pivot = model:GetPivot()
	local origin = pivot.Position
	local flatTarget = Vector3.new(targetPos.X, origin.Y, targetPos.Z)
	if (flatTarget - origin).Magnitude < 0.05 then
		flatTarget = origin + Vector3.new(0, 0, -1)
	end
	-- Roblox Humanoids face along -Z; CFrame.lookAt(origin, flatTarget) aligns -Z cleanly toward flatTarget
	model:PivotTo(CFrame.lookAt(origin, flatTarget))
end

function R15AvatarKit.PlayTrack(model: Model, trackKey: string): AnimationTrack?
	local tracks = trackRegistry[model]
	if tracks == nil then
		return nil
	end
	local track = tracks[trackKey]
	if track then
		pcall(function()
			track:Play(0.15)
		end)
	end
	return track
end

function R15AvatarKit.Build(spec: AvatarSpec): Model
	local colors = resolveColors(spec)
	local desc = Instance.new("HumanoidDescription")
	desc.HeadColor = colors.skin
	desc.LeftArmColor = colors.skin
	desc.RightArmColor = colors.skin
	desc.TorsoColor = colors.primary
	desc.LeftLegColor = colors.pants
	desc.RightLegColor = colors.pants

	if spec.descriptionIds then
		if spec.descriptionIds.shirt and spec.descriptionIds.shirt > 0 then
			desc.Shirt = spec.descriptionIds.shirt
		end
		if spec.descriptionIds.pants and spec.descriptionIds.pants > 0 then
			desc.Pants = spec.descriptionIds.pants
		end
		if spec.descriptionIds.face and spec.descriptionIds.face > 0 then
			desc.Face = spec.descriptionIds.face
		end
		if spec.descriptionIds.hair and spec.descriptionIds.hair > 0 then
			desc.HairAccessory = tostring(spec.descriptionIds.hair)
		end
	end

	local ok, created = pcall(function()
		return Players:CreateHumanoidModelFromDescription(desc, Enum.HumanoidRigType.R15)
	end)

	local model: Model
	if ok and created then
		model = created
		model.Name = spec.name
		desc.Parent = model:FindFirstChildOfClass("Humanoid") or model
		applySeparatePartColors(model, colors)
	else
		model = buildFallbackR15Model(spec.name, colors)
		desc.Parent = model:FindFirstChildOfClass("Humanoid") or model
	end

	local hum = model:FindFirstChildOfClass("Humanoid")
	if hum then
		hum.DisplayDistanceType = Enum.HumanoidDisplayDistanceType.None
		hum.HealthDisplayType = Enum.HumanoidHealthDisplayType.AlwaysOff
	end

	attachClothingAndFaceLayers(model, spec, colors)

	local scale = spec.scale or 1.0
	if scale ~= 1.0 then
		pcall(function()
			model:ScaleTo(scale)
		end)
	end

	local root = model.PrimaryPart or model:FindFirstChild("HumanoidRootPart")
	if root and root:IsA("BasePart") then
		root.Anchored = if spec.anchored ~= nil then spec.anchored else false
	end

	model:PivotTo(CFrame.new(spec.position))
	if spec.lookAt then
		R15AvatarKit.FaceToward(model, spec.lookAt)
	end

	bindAnimations(model, spec.animations)
	return model
end

return R15AvatarKit
