-- What the server sends to a player's screen: a fresh view when something changed, and single messages.
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local safely = require(script.Parent.safely)

local EVERY = 0.1 -- seconds between two views for one player, at least

local link = Instance.new("Folder")
link.Name = "Link"
local function remote(name)
	local made = Instance.new("RemoteEvent")
	made.Name = name
	made.Parent = link
	return made
end

local Screens = { ask = remote("Ask"), build = nil }
local tell, view = remote("Tell"), remote("View")
link.Parent = ReplicatedStorage

function Screens.tell(session, kind, data)
	tell:FireClient(session.player, kind, data)
end

function Screens.tellAll(kind, data)
	tell:FireAllClients(kind, data)
end

-- Many changes in a moment become one message. Screens.build(session) makes the view.
function Screens.changed(session)
	if session.viewDue or not session.ready then
		return
	end
	session.viewDue = true
	task.delay(math.max(0, (session.viewSent or -EVERY) + EVERY - os.clock()), function()
		session.viewDue = false
		session.viewSent = os.clock()
		if session.closed then
			return
		end
		local ran, seen = safely("view", Screens.build, session)
		if ran then
			view:FireClient(session.player, seen, {
				passes = session.passes,
				settings = session.kept.settings,
				canSave = session.canSave,
				noLuck = session.noLuck,
			})
		end
	end)
end

return Screens
