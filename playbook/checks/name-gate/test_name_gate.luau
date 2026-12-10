--!strict
-- Self-test for the portable NameGate. Run from this folder: lune run test_name_gate.luau
local NameGate = require("./NameGate")

NameGate.configure({
  banned = { "Bluewhale", "Silver Bell", "Taskword", "Strongword", "Arc", "Bridgeword" },
  caseSensitive = { Taskword = true, Strongword = true },
})

local passed = 0
local function check(cond: boolean, msg: string)
  assert(cond, "TEST FAIL: " .. msg)
  passed += 1
end

check(#NameGate.scan("BLUEWHALE") > 0, "NameGate catches ALL CAPS Bluewhale")
check(#NameGate.scan("bLuEwHaLe") > 0, "NameGate catches mixed-case bLuEwHaLe")
check(#NameGate.scan("SILVER BELL") > 0, "NameGate catches ALL CAPS Silver Bell")
check(#NameGate.scan("STRONGWORD") > 0, "NameGate catches ALL CAPS Strongword")
check(#NameGate.scan("AOI TASKWORD") > 0, "NameGate catches ALL CAPS Taskword")
check(#NameGate.scan("Arce") == 0, "NameGate ignores Arce (word-bounded Arc)")
check(#NameGate.scan("taskword") == 0, "NameGate ignores lowercase taskword")
check(#NameGate.scan("takes strongword") == 0, "NameGate ignores lowercase strongword")
check(NameGate.isClean("a shadow monarch rises"), "NameGate passes clean text")
check(#NameGate.scanSource('local x = "Bluewhale"') > 0, "NameGate scans short string literals")
check(#NameGate.scanSource("-- Bluewhale only in a comment") == 0, "NameGate skips comments")
check(#NameGate.scanSource("local x = [[Silver Bell]]") > 0, "NameGate scans long strings")
check(#NameGate.scanSource("local s = `Bluewhale wins`") > 0, "NameGate scans backtick strings")
check(#NameGate.scanSource("local s = `wins {1 + 1} Bluewhale`") > 0, "NameGate scans backtick text around an interpolation")

print(string.format("[test_name_gate] PASS (%d assertions)", passed))
