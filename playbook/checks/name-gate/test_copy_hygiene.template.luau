--!strict
-- Copy hygiene gate template for any Roblox game repo (adoption guide: README.md).
-- What it checks:
--   * no project-configured term in shipped string literals (NameGate)
--   * no banned word or substring in string literals, and optionally in all source
--   * saved-compat ids are the only allowlisted literals
-- Install:
--   1. NameGate.luau -> src/shared/Config/NameGate.luau (or your shared config folder)
--   2. copy_hygiene_config.example.luau -> tests/copy_hygiene_config.luau, then fill it
--   3. this file -> tests/test_copy_hygiene.luau
--   4. add `lune run tests/test_copy_hygiene.luau` to your verify script
-- Run from the repo root: lune run tests/test_copy_hygiene.luau

local fs = require("@lune/fs")

local CONFIG = require("./copy_hygiene_config")
local NameGate = require("../src/shared/Config/NameGate")

NameGate.configure({ banned = CONFIG.banned, caseSensitive = CONFIG.caseSensitive })

local passed = 0
local function check(cond: boolean, msg: string)
  assert(cond, "TEST FAIL: " .. msg)
  passed += 1
end

local function isSavedCompat(text: string): boolean
  return CONFIG.savedCompatIds ~= nil and CONFIG.savedCompatIds[text] == true
end

local function words(text: string): { string }
  local out: { string } = {}
  for word in string.gmatch(string.lower(text), "%a+") do
    table.insert(out, word)
  end
  return out
end

local function auditString(text: string, context: string)
  if isSavedCompat(text) then
    return
  end
  local hits = NameGate.scan(text)
  check(#hits == 0, string.format("configured term in %s: %q (%s)", context, text, table.concat(hits, ", ")))
  for _, banned in ipairs(CONFIG.forbiddenWords or {}) do
    local hit = false
    for _, word in ipairs(words(text)) do
      if word == string.lower(banned) then
        hit = true
      end
    end
    check(not hit, string.format("forbidden word %q in %s: %q", banned, context, text))
  end
  for _, banned in ipairs(CONFIG.forbiddenSubstrings or {}) do
    check(
      string.find(string.lower(text), string.lower(banned), 1, true) == nil,
      string.format("forbidden substring %q in %s: %q", banned, context, text)
    )
  end
end

local function collect(dirPath: string, out: { string })
  if not fs.isDir(dirPath) then
    return
  end
  for _, entry in ipairs(fs.readDir(dirPath)) do
    local full = dirPath .. "/" .. entry
    if fs.isDir(full) then
      collect(full, out)
    elseif string.sub(entry, -5) == ".luau" then
      table.insert(out, full)
    end
  end
end

-- The gate's own behavior (mixed case, ALL CAPS, English-word collisions).
local probe = CONFIG.banned[1]
if probe ~= nil then
  check(#NameGate.scan(string.upper(probe)) > 0, "NameGate catches ALL CAPS " .. probe)
  check(#NameGate.scan(string.lower(probe)) > 0, "NameGate catches lowercase " .. probe)
end
check(#NameGate.scan("Gone with the wind") == 0, "NameGate ignores ordinary English")

local files: { string } = {}
for _, root in ipairs(CONFIG.roots or { "src" }) do
  collect(root, files)
end
check(#files > 0, "no Luau files found under the configured roots")

for _, path in ipairs(files) do
  local src = fs.readFile(path)
  -- NameGate.luau holds the banned list itself; it is a gate, not shipped copy.
  if string.find(path, "NameGate", 1, true) == nil then
    for _, literal in ipairs(NameGate.sourceStrings(src)) do
      auditString(literal, path)
    end
  end
  if CONFIG.scanAllSrcForForbiddenWords then
    for _, banned in ipairs(CONFIG.forbiddenWords or {}) do
      for _, word in ipairs(words(src)) do
        check(word ~= string.lower(banned), string.format("forbidden word %q anywhere in %s", banned, path))
      end
    end
    for _, banned in ipairs(CONFIG.forbiddenSubstrings or {}) do
      check(
        string.find(string.lower(src), string.lower(banned), 1, true) == nil,
        string.format("forbidden substring %q anywhere in %s", banned, path)
      )
    end
  end
end

print(string.format("[test_copy_hygiene] PASS (%d assertions)", passed))
