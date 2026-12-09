--!strict
-- Portable IP/copy NameGate for Roblox game repos (adoption guide: README.md).
-- owner(2026-12-09): "audit the untitled anime card game and change all names from any real IP ones"
-- Shipped text may describe a likeness but must never contain an exact copyrighted
-- character, place or thing name. This module only detects; the data itself is fixed
-- separately, and tests/test_copy_hygiene.luau enforces the gate over shipped strings.
--
-- Configure once per process:
--   NameGate.configure({ banned = {...}, caseSensitive = { Todo = true } })
-- Matching is word-bounded and case-insensitive, except tokens listed in
-- caseSensitive (they still match exact case or ALL CAPS, so lowercase English
-- words like "todo" or "guts" do not false-positive).

local NameGate = {}

export type Config = {
  banned: { string },
  caseSensitive: { [string]: boolean }?,
}

local config: Config = { banned = {}, caseSensitive = {} }

function NameGate.configure(newConfig: Config): ()
  config = {
    banned = table.clone(newConfig.banned),
    caseSensitive = table.clone(newConfig.caseSensitive or {}),
  }
end

function NameGate.banned(): { string }
  return config.banned
end

local function containsExactWord(text: string, needle: string): boolean
  local init = 1
  while true do
    local a, b = string.find(text, needle, init, true)
    if a == nil or b == nil then
      return false
    end
    local before = if a > 1 then string.sub(text, a - 1, a - 1) else ""
    local after = if b < #text then string.sub(text, b + 1, b + 1) else ""
    local beforeWord = before ~= "" and string.match(before, "%w") ~= nil
    local afterWord = after ~= "" and string.match(after, "%w") ~= nil
    if not beforeWord and not afterWord then
      return true
    end
    init = b + 1
  end
end

-- True when token appears in text as a whole word (case-insensitive except the
-- tokens configured caseSensitive, which still match exact case or ALL-CAPS).
function NameGate.contains(text: string, token: string): boolean
  if config.caseSensitive[token] then
    return containsExactWord(text, token) or containsExactWord(text, string.upper(token))
  end
  return containsExactWord(string.lower(text), string.lower(token))
end

-- Every banned token found in text, in configured order.
function NameGate.scan(text: string): { string }
  local hits: { string } = {}
  for _, token in ipairs(config.banned) do
    if NameGate.contains(text, token) then
      table.insert(hits, token)
    end
  end
  return hits
end

function NameGate.isClean(text: string): boolean
  return #NameGate.scan(text) == 0
end

-- The string literals of a Luau source file, with comments skipped. Backtick
-- (interpolated) strings are included as their literal text; {...} expressions
-- are scanned as plain text, which fails closed for a name gate.
function NameGate.sourceStrings(source: string): { string }
  local strings: { string } = {}
  local i, n = 1, #source
  while i <= n do
    local c = string.sub(source, i, i)
    if c == "-" and string.sub(source, i, i + 1) == "--" then
      local eq = string.match(source, "^%-%-%[(=*)%[", i)
      if eq then
        local close = "]" .. eq .. "]"
        local j = string.find(source, close, i + 4 + #eq, true)
        i = if j then j + #close else n + 1
      else
        local j = string.find(source, "\n", i, true)
        i = if j then j + 1 else n + 1
      end
    elseif c == '"' or c == "'" then
      local quote = c
      i += 1
      local buf: { string } = {}
      while i <= n do
        local ch = string.sub(source, i, i)
        if ch == "\\" then
          table.insert(buf, string.sub(source, i, i + 1))
          i += 2
        elseif ch == quote then
          i += 1
          break
        else
          table.insert(buf, ch)
          i += 1
        end
      end
      table.insert(strings, table.concat(buf))
    elseif c == "`" then
      i += 1
      local buf: { string } = {}
      local depth = 0
      while i <= n do
        local ch = string.sub(source, i, i)
        if ch == "\\" then
          table.insert(buf, string.sub(source, i, i + 1))
          i += 2
        elseif ch == "{" then
          depth += 1
          table.insert(buf, ch)
          i += 1
        elseif ch == "}" and depth > 0 then
          depth -= 1
          table.insert(buf, ch)
          i += 1
        elseif ch == "`" and depth == 0 then
          i += 1
          break
        else
          table.insert(buf, ch)
          i += 1
        end
      end
      table.insert(strings, table.concat(buf))
    elseif c == "[" and string.match(source, "^%[=*%[", i) then
      local eq = string.match(source, "^%[(=*)%[", i) or ""
      local close = "]" .. eq .. "]"
      local j = string.find(source, close, i + 2 + #eq, true)
      table.insert(strings, string.sub(source, i + 2 + #eq, (j or n) - 1))
      i = if j then j + #close else n + 1
    else
      i += 1
    end
  end
  return strings
end

-- Banned tokens in a source file's string literals, as "token: snippet".
function NameGate.scanSource(source: string): { string }
  local found: { string } = {}
  for _, text in ipairs(NameGate.sourceStrings(source)) do
    for _, token in ipairs(NameGate.scan(text)) do
      local where = string.find(text, token, 1, true)
      local from = math.max(1, (where or 1) - 24)
      local snippet = string.sub(text, from, math.min(#text, from + 64))
      table.insert(found, token .. ": " .. snippet)
    end
  end
  return found
end

return NameGate
