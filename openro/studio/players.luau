--!nonstrict
-- Several players at once. `./ro play --players 2` puts this into the open game twice, once for the server and once for
-- every player, starts Studio's own test with that many players, and takes it out again.
local Http = game:GetService("HttpService")
local Log = game:GetService("LogService")
local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")

local NAME = "OpenRoPlayers"
local MANY = script:GetAttribute("Many") or 2
local SECONDS = script:GetAttribute("Seconds") or 15

local function errors(tell: (string) -> ())
	for _, row in Log:GetLogHistory() do
		if row.messageType == Enum.MessageType.MessageError then
			tell(row.message:sub(1, 400))
		end
	end
	Log.MessageOut:Connect(function(message, kind)
		if kind == Enum.MessageType.MessageError then
			tell(message:sub(1, 400))
		end
	end)
end

if RunService:IsClient() then
	local post = ReplicatedStorage:WaitForChild(NAME, 60)
	if post then
		errors(function(message)
			post:FireServer(message)
		end)
	end
	return
end

local Test = game:GetService("StudioTestService")
if Test:GetTestArgs() ~= NAME then
	return
end
local rows, start = {}, os.clock()
local function note(side: string, message: string)
	if #rows < 60 then
		table.insert(rows, { side = side, say = message })
	end
end
local post = Instance.new("RemoteEvent")
post.Name = NAME
post.OnServerEvent:Connect(function(player, message)
	note(player.Name, tostring(message):sub(1, 400))
end)
post.Parent = ReplicatedStorage
errors(function(message)
	note("the server", message)
end)

local function standing(): { Player }
	local found = {}
	for _, player in Players:GetPlayers() do
		if player.Character and player.Character:FindFirstChild("HumanoidRootPart") then
			table.insert(found, player)
		end
	end
	return found
end

repeat
	task.wait(0.5)
until #standing() >= MANY or os.clock() - start > 90

-- They walk to each other and past each other, because most trouble starts where two players meet.
local joined, check = #standing(), nil
local finish = os.clock() + SECONDS
if joined >= MANY and script:FindFirstChild("Check") then
	local ok, answer = pcall(function()
		return require(script.Check)(standing())
	end)
	check = { ok = ok, say = if type(answer) == "table" then Http:JSONEncode(answer) else tostring(answer) }
end
while os.clock() < finish do
	local all = standing()
	for number, player in all do
		local other = all[number % #all + 1]
		local human = player.Character and player.Character:FindFirstChildOfClass("Humanoid")
		if human and other.Character then
			human:MoveTo(other.Character:GetPivot().Position + Vector3.new(math.random(-6, 6), 0, math.random(-6, 6)))
		end
	end
	task.wait(1.5)
end
Test:EndTest(Http:JSONEncode({ joined = joined, left = joined - #standing(), rows = rows, check = check }))