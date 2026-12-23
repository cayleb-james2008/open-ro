-- Talks to the server. This side only asks; what really happened comes back in the next view.
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local folder = ReplicatedStorage:WaitForChild("Link")
local ask, tell, view = folder:WaitForChild("Ask"), folder:WaitForChild("Tell"), folder:WaitForChild("View")

local Link = { view = nil, own = nil } -- own: what the core itself needs: passes, settings, canSave and noLuck
local viewers, watchers, hearers = {}, {}, {}

function Link.ask(name, ...)
	ask:FireServer(name, ...)
end

-- run(view, before): now if there is a view already, and for every fresh one.
function Link.onView(run)
	table.insert(viewers, run)
	if Link.view then
		task.spawn(run, Link.view, nil)
	end
end

function Link.onOwn(run)
	table.insert(watchers, run)
	if Link.own then
		task.spawn(run, Link.own)
	end
end

function Link.onTell(kind, run)
	hearers[kind] = hearers[kind] or {}
	table.insert(hearers[kind], run)
end

-- Last of all, so that nothing the server said while this side was starting is missed.
function Link.start()
	view.OnClientEvent:Connect(function(fresh, own)
		local before = Link.view
		Link.view, Link.own = fresh, own
		for _, run in watchers do
			task.spawn(run, own)
		end
		for _, run in viewers do
			task.spawn(run, fresh, before)
		end
	end)
	tell.OnClientEvent:Connect(function(kind, data)
		for _, run in hearers[kind] or {} do
			task.spawn(run, data)
		end
	end)
end

return Link
