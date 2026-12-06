--!strict
-- SanctumBackdropKit: Client-only Torii Sanctum 3D backdrop + Lighting.BlurEffect + orbital Scriptable camera
-- designed for pure-2D UI games (Players.CharacterAutoLoads = false, LocalPlayer.Character == nil)
-- so 90% opacity glass panels (BackgroundTransparency = 0.10) float over rich atmospheric depth.

local Lighting = game:GetService("Lighting")
local RunService = game:GetService("RunService")
local Workspace = game:GetService("Workspace")

export type SanctumOptions = {
	blurSize: number?,
	orbitRadius: number?,
	orbitSpeed: number?,
	focalHeight: number?,
}

local SanctumBackdropKit = {}

local function part(name: string, parent: Instance, size: Vector3, cframe: CFrame, color: Color3, mat: Enum.Material): Part
	local p = Instance.new("Part")
	p.Name = name
	p.Anchored = true
	p.CanCollide = false
	p.CanQuery = false
	p.CanTouch = false
	p.CastShadow = false
	p.Size = size
	p.CFrame = cframe
	p.Color = color
	p.Material = mat
	p.Parent = parent
	return p
end

function SanctumBackdropKit.mount(opts: SanctumOptions?): () -> ()
	local cfg = opts or {} :: SanctumOptions
	local blurSize = cfg.blurSize or 9
	local radius = cfg.orbitRadius or 28
	local speed = cfg.orbitSpeed or 0.08
	local focalY = cfg.focalHeight or 8

	local existing = Workspace:FindFirstChild("SanctumBackdrop")
	if existing then
		existing:Destroy()
	end

	local model = Instance.new("Model")
	model.Name = "SanctumBackdrop"

	part("SanctumDais", model, Vector3.new(36, 1.5, 36), CFrame.new(0, 0, 0), Color3.fromRGB(22, 24, 34), Enum.Material.Slate)
	part("ToriiPillarL", model, Vector3.new(2, 16, 2), CFrame.new(-7, 8.75, -2), Color3.fromRGB(162, 28, 44), Enum.Material.SmoothPlastic)
	part("ToriiPillarR", model, Vector3.new(2, 16, 2), CFrame.new(7, 8.75, -2), Color3.fromRGB(162, 28, 44), Enum.Material.SmoothPlastic)
	part("ToriiKasagi", model, Vector3.new(22, 1.6, 2.6), CFrame.new(0, 17, -2), Color3.fromRGB(28, 30, 42), Enum.Material.Slate)
	part("ToriiNuki", model, Vector3.new(17, 1.1, 1.6), CFrame.new(0, 13.8, -2), Color3.fromRGB(162, 28, 44), Enum.Material.SmoothPlastic)

	local lanternColors = {
		Color3.fromRGB(250, 204, 21),
		Color3.fromRGB(244, 63, 94),
	}
	for i, x in ipairs({ -11, 11 }) do
		part("LanternPost_" .. i, model, Vector3.new(1.2, 6, 1.2), CFrame.new(x, 3.75, 4), Color3.fromRGB(36, 40, 54), Enum.Material.Slate)
		part("LanternCore_" .. i, model, Vector3.new(1.6, 1.6, 1.6), CFrame.new(x, 7.2, 4), lanternColors[i], Enum.Material.Neon)
	end
	model.Parent = Workspace

	local blur = Instance.new("BlurEffect")
	blur.Name = "SanctumBlurEffect"
	blur.Size = blurSize
	blur.Enabled = true
	blur.Parent = Lighting

	local angle = 0.35
	local conn = RunService.RenderStepped:Connect(function(dt: number)
		local cam = Workspace.CurrentCamera
		if not cam then
			return
		end
		if cam.CameraType ~= Enum.CameraType.Scriptable then
			cam.CameraType = Enum.CameraType.Scriptable
		end
		angle += dt * speed
		local camPos = Vector3.new(math.cos(angle) * radius, focalY + 3.5 + math.sin(angle * 0.5) * 1.4, math.sin(angle) * radius)
		cam.CFrame = CFrame.lookAt(camPos, Vector3.new(0, focalY, -1))
	end)

	return function()
		conn:Disconnect()
		if blur.Parent then
			blur:Destroy()
		end
		if model.Parent then
			model:Destroy()
		end
	end
end

return SanctumBackdropKit
