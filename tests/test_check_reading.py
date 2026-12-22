"""Reading Luau: everything the language has, which file belongs to the game, and which one a require() means."""

import json
import os
import subprocess
import unittest
from pathlib import Path

from test_check_case import PROJECT, ROOT, Case

from openro import check, store, toolbox

LOOK = Path(check.__file__).with_name("look.luau")
GOOD = r"""
local a, b: number? = 1, nil
local n = 0xFF + 0b1010 + 1_000 + 1e5 + .5 + 5 // 2 % 3 ^ 2 ^ 1
local s = "a\"b\z
	c" .. 'd' .. [[long
]] .. [==[ ]] ]==] .. `one {a} two {`three {b}`} \{ {({ x = 1 }).x}`
--[[ a comment
over two lines ]] --[==[ ]] ]==] local after = 1
type Pair<T, U = string> = { first: T, second: U, [string]: number, read x: number }
export type Way = (a: number, ...string) -> (boolean, ...any)
type Either = "a" | "b" | nil | ({ kind: "c" } & typeof(game))
local function make<T>(first: T, ...: number): (T, number) return first, ... end
local both: Pair<number, Pair<string>> = { first = 1, second = { first = "x", second = "y" }; [1 + 1] = 2, "last" }
a += 1 a -= 1 b = a b ..= "x" both.first *= 2 both["second"] //= 2
local pick = if a then 1 elseif b then 2 else 3
local call = (function() return 5 end)()
print "text" print [[text]] print { 1 } ("x"):rep(3):upper()
local cast = (a :: any) :: number
@native local function fast() end
@[deprecated] function both.go(self: any, x: number?): () end
function both.first.deep:method(...) local all = { ... } return select("#", ...) end
for i = 1, 10, 2 do if i == 5 then continue end break end
for key, value: number in both do print(key, value) end
for _, x in next, both, nil do end
while true do local continue = 1 continue = 2 break end
repeat local done = not a until done or #s > 1 and a ~= b
do local type, export = 1, 2 type = 3 print(type, export) end
goto = 1;(print)(goto)
return both, make, pick, call, n, cast, after
"""
BAD = ("local x = ", "if a then", "print(1", "for i = 1 do end", "local t = { 1, 2", "x = = 2", 'local s = "open', "end",
       "return 1 print(2)", "a b", "local function() end", "5 + 5", "x.y", "function a.b.c:d.e() end", "--[[ open")


class Reading(Case):
    def test_all_of_the_language(self):
        self.quiet(files={"src/shared/All.luau": GOOD.replace("wait", "task.wait")})

    def test_code_that_is_not_luau(self):
        for code in BAD:
            with self.subTest(code=code):
                self.catches("Roblox cannot read this code", files={"src/shared/Broken.luau": code})
        found = self.catches("`end` is missing", files={"src/shared/Broken.luau": "local function a()\n\tif x then\n\nend\n"})
        self.assertEqual(("src/shared/Broken.luau", 5), (found["file"], found["line"]))

    @unittest.skipUnless(toolbox.find("lune") or os.environ.get("CI"), "run ./ro start first")
    def test_roblox_agrees(self):
        folder = self.folder({f"{number}.luau": code for number, code in enumerate((GOOD, *BAD))})
        store.write_json(folder / "list.json", {"code": [str(path) for path in folder.glob("*.luau")], "models": []})
        done = subprocess.run([toolbox.need("lune"), "run", str(LOOK), str(folder / "list.json")], capture_output=True,
                              encoding="utf-8", timeout=60, check=True)
        wrong = {Path(row["file"]).name for row in json.loads(done.stdout)["wrong"]}
        self.assertEqual({f"{number}.luau" for number in range(1, len(BAD) + 1)}, wrong)


class Files(Case):
    def test_only_what_goes_into_the_game(self):
        bad = {"tools/make.luau": "wait(1)", "tests/one.spec.luau": "wait(1)", "src/server/Game/two.spec.luau": "wait(1)"}
        self.quiet(files=bad)
        self.hints("is the old way", files={**bad, "src/server/Game/More.luau": "wait(1)"})

    def test_a_folder_that_is_not_there(self):
        project = PROJECT.replace("src/client", "src/screens")
        self.catches('"src/screens" is not there', files={"default.project.json": project})
        self.quiet(files={"default.project.json": project.replace('"src/screens"', '{ "optional": "src/screens" }')})

    def test_what_a_require_means(self):
        for asked in ("script.Prices", 'script:WaitForChild("Prices")', '"./Game/Prices"', '"@self/Prices"'):
            with self.subTest(asked=asked):
                self.catches("added to coins", files={
                    "src/server/Game/Prices.luau": "return { give = function(save, n) save.coins += n end }"},
                    before=f"local Prices = require({asked})", requests="""add = { args = { "number" },
                    run = function(session, amount) Prices.give(session.save, amount) return true end }""")

    def test_long_lists_of_numbers_are_not_read(self):
        rows = "\n".join(f"\t{{ {number}, {number}, {number} }}," for number in range(9000))
        self.quiet(files={"src/shared/Model.luau": f"return {{\n{rows}\n}}\n"}, before="""
            local Model = require(game:GetService("ReplicatedStorage").Shared.Model)
            for _, row in Model do print(row[1]) end""")
        self.catches("loads code from somebody else", files={
            "src/shared/Model.luau": f"local rows = {{\n{rows}\n}}\nrequire(5912345678)\nreturn rows\n"})

    def test_everything_we_ship_passes(self):
        starter = check.problems(ROOT / "starter")  # `./ro new` fills these in
        self.assertEqual(["__GAME_SLUG__ was never filled in.", "__GAME_NAME__ was never filled in."],
                         [row["say"] for row in starter])
        self.assertEqual([], check.problems(ROOT / "showroom"))


if __name__ == "__main__":
    unittest.main()
