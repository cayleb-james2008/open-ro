--!strict
-- Copy to tests/copy_hygiene_config.luau and fill from YOUR project's private mapping.
-- The banned list is detection data: keep it in the repo, keep any title-to-source
-- mapping private, and never use it to rename characters the owner chose.
return {
  banned = {
    -- Characters: full names and distinctive parts.
    -- "Example Hero",
    -- "Example",
    -- Franchise terms, styles and named techniques.
    -- "Example Saga",
    -- "Signature Technique",
  },
  -- Tokens that collide with common English words: exact case or ALL CAPS only.
  caseSensitive = {
    Todo = true,
    Guts = true,
  },
  -- IDs already inside player saves. Keep this list strictly at what shipped;
  -- never add a new id to dodge the gate.
  savedCompatIds = {
    -- ["legacy_pack_id"] = true,
  },
  -- Extra copy rules (#155 style bans, internal-name leaks).
  forbiddenWords = {
    "rune",
    "runes",
  },
  forbiddenSubstrings = {
    "open-ro",
    "openro",
  },
  -- Where shipped strings live.
  roots = {
    "src/shared/Config",
    "src/ui",
  },
  -- Also scan every src/ file (not only string literals) for forbiddenWords/Substrings.
  scanAllSrcForForbiddenWords = true,
}
