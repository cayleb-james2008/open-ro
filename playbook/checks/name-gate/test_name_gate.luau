--!strict
-- Self-test for the portable NameGate. Run from this folder: lune run test_name_gate.luau
local NameGate = require("./NameGate")

NameGate.configure({
  banned = { "Gojo", "Demon Slayer", "Todo", "Guts", "Gon", "Maki" },
  caseSensitive = { Todo = true, Guts = true },
})

local passed = 0
local function check(cond: boolean, msg: string)
  assert(cond, "TEST FAIL: " .. msg)
  passed += 1
end

check(#NameGate.scan("GOJO") > 0, "NameGate catches ALL CAPS Gojo")
check(#NameGate.scan("gOJo") > 0, "NameGate catches mixed-case gOJo")
check(#NameGate.scan("DEMON SLAYER") > 0, "NameGate catches ALL CAPS Demon Slayer")
check(#NameGate.scan("GUTS") > 0, "NameGate catches ALL CAPS Guts")
check(#NameGate.scan("AOI TODO") > 0, "NameGate catches ALL CAPS Todo")
check(#NameGate.scan("Gone") == 0, "NameGate ignores Gone (word-bounded Gon)")
check(#NameGate.scan("todo") == 0, "NameGate ignores lowercase todo")
check(#NameGate.scan("takes guts") == 0, "NameGate ignores lowercase guts")
check(NameGate.isClean("a shadow monarch rises"), "NameGate passes clean text")
check(#NameGate.scanSource('local x = "Gojo"') > 0, "NameGate scans short string literals")
check(#NameGate.scanSource("-- Gojo only in a comment") == 0, "NameGate skips comments")
check(#NameGate.scanSource("local x = [[Demon Slayer]]") > 0, "NameGate scans long strings")
check(#NameGate.scanSource("local s = `Gojo wins`") > 0, "NameGate scans backtick strings")
check(#NameGate.scanSource("local s = `wins {1 + 1} Gojo`") > 0, "NameGate scans backtick text around an interpolation")

print(string.format("[test_name_gate] PASS (%d assertions)", passed))
