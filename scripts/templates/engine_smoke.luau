-- Loads the server and shared ModuleScripts of a built place in the real engine (roblox_cloud.py test). The
-- server has no players, so nothing under the Starter containers or Workspace is loaded; a shared module that needs
-- a player at load time shows up as a failure. Third-party package folders are left to the code that uses them.
local modules = {}
for _, root in { "ReplicatedStorage", "ReplicatedFirst", "ServerScriptService", "ServerStorage" } do
	for _, item in game:GetService(root):GetDescendants() do
		if item:IsA("ModuleScript") and not item:FindFirstAncestor("Packages")
			and not item:FindFirstAncestor("ServerPackages") then
			table.insert(modules, item)
		end
	end
end
local loaded, failed = 0, {}
for _, module in modules do
	local done, ok, problem = false, false, nil
	local thread = task.spawn(function()
		ok, problem = pcall(require, module)
		done = true
	end)
	local deadline = os.clock() + 5
	while not done and os.clock() < deadline do
		task.wait()
	end
	if not done then
		task.cancel(thread)
		table.insert(failed, module:GetFullName() .. ": still loading after 5s")
	elseif not ok then
		table.insert(failed, module:GetFullName() .. ": " .. tostring(problem))
	else
		loaded += 1
	end
end
for _, line in failed do
	print("FAIL", line)
end
print(`loaded {loaded} of {#modules} modules`)
if #modules == 0 or #failed > 0 then
	error(`{#failed} of {#modules} modules did not load`)
end
return loaded
