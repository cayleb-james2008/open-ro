--!strict
-- Copy to tests/copy_hygiene_config.luau and fill only with owner-approved project terms.
return {
  banned = {
    -- "Example project term",
  },
  -- Tokens colliding with ordinary words: exact case or ALL CAPS only.
  caseSensitive = {
    Example = true,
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
