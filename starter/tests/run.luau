--!nonstrict
-- Runs every test in this folder: lune run tests/run.luau. One line for each file, and an error code when one fails.
-- lune run tests/run.luau saves   runs only the files with "saves" in their name.
local fs = require("@lune/fs")
local process = require("@lune/process")

local HERE = string.match(string.gsub(debug.info(1, "s"), "\\", "/"), '^%[?s?t?r?i?n?g? ?"?(.*)/run') or "tests"
local only = process.args[1]
local failed, count = 0, 0

local function visit(folder, path)
	local names = fs.readDir(folder)
	table.sort(names)
	for _, name in names do
		if fs.isDir(`{folder}/{name}`) then
			visit(`{folder}/{name}`, `{path}/{name}`)
		elseif string.match(name, "%.spec%.luau$") and (not only or string.find(name, only, 1, true)) then
			local began = os.clock()
			local ran, result = pcall(require, `{path}/{string.gsub(name, "%.luau$", "")}`)
			local failures = if ran then result.failures else { tostring(result) }
			local label = string.gsub(name, "%.spec%.luau$", "")
			count += 1
			if ran and #failures == 0 and result.passed > 0 then
				print(string.format("ok    %-10s %4d checks, %.1f s", label, result.passed, os.clock() - began))
			else
				failed += 1
				print(`FAIL  {label}: {#failures} of {#failures + if ran then result.passed else 0} checks`)
				for index = 1, math.min(10, #failures) do
					print(`      {failures[index]}`)
				end
			end
		end
	end
end
visit(HERE, ".")

print(if failed == 0 then `All {count} test files passed.` else `{failed} of {count} test files failed.`)
process.exit(if failed == 0 and count > 0 then 0 else 1)
