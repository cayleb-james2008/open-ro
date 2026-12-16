local process = require("@lune/process")

local passed, failed = 0, 0
local Check = {}

function Check.check(name, condition, detail)
	if condition then
		passed += 1
	else
		failed += 1
		print(`FAIL {name}` .. (if detail ~= nil then `: {detail}` else ""))
	end
end

-- verify.sh requires this exact PASS line from every spec, so a spec that never
-- reaches the end cannot count as passing.
function Check.done(spec)
	if failed > 0 or passed == 0 then
		print(`FAILED {spec}: {failed} of {passed + failed}`)
		process.exit(1)
	end
	print(`PASS {spec} ({passed} checks)`)
end

return Check
