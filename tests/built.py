"""A game that is built from its files, and somebody who works on it in Studio. For the tests of building and keeping."""

import json
import os
import subprocess
import unittest
from unittest import mock

from case import Case

from openro import build, by_hand, store, toolbox
from openro.studio import session

HANDS = r"""
local fs, process, roblox = require("@lune/fs"), require("@lune/process"), require("@lune/roblox")
local path = process.args[1]
local place: any = if fs.isFile(path) then roblox.deserializePlace(fs.readFile(path)) else roblox.Instance.new("DataModel")
local world, light = place:GetService("Workspace"), place:GetService("Lighting")
local function make(class, name, parent, values)
	local made: any = roblox.Instance.new(class)
	made.Name = name
	for key, value in values or {} do
		made[key] = value
	end
	made.Parent = parent
	return made
end
local function model(name, x, parent)
	local made = make("Model", name, parent)
	for number = 1, 2 do
		make("Part", "Part", made, { CFrame = roblox.CFrame.new(x + number, 0, 0) })
	end
	return made
end
local function save(file, thing)
	fs.writeFile(file, roblox.serializeModel({ thing }))
end
-- What the real Studio adds and changes by itself whenever it saves a place that was made from files (seen on 22 Dec 2026).
local function studio()
	if not world:FindFirstChildOfClass("Camera") then
		make("Camera", "Camera", world)
	end
	world.Camera.CFrame = roblox.CFrame.new(0, 20, 7)
	for _, home in { "Players", "Teams", "StarterPack", "MaterialService", "ReplicatedFirst", "InsertService" } do
		place:GetService(home)
	end
	if light.Brightness == 3 then
		light.Brightness, light.LightingStyle, light.PrioritizeLightingQuality = 3.135266065597534, roblox.Enum.LightingStyle.Soft, false
		light.ColorGrading.TonemapperPreset = roblox.Enum.TonemapperPreset.Retro
		make("BloomEffect", "Bloom", light, { Intensity = 0 })
		make("StarterCharacterScripts", "StarterCharacterScripts", place:GetService("StarterPlayer"))
		for _, class in { "ChatInputBarConfiguration", "BubbleChatConfiguration", "ChannelTabsConfiguration" } do
			make(class, class, place:GetService("TextChatService"))
		end
	end
end
%s
if path ~= "" then
	fs.writeFile(path, roblox.serializePlace(place))
end
"""


@unittest.skipUnless(toolbox.find("lune") and toolbox.find("rojo") or os.environ.get("CI"), "run ./ro start first")
class Built(Case):
    """A new game with a tree, a rock and a shop, built from its files. `hands` is somebody who works in Studio and saves."""

    def setUp(self):
        self.tools = {name: toolbox.need(name) for name in ("rojo", "lune")}  # before the private folder is another one
        super().setUp()
        self.patch(mock.patch.object(toolbox, "need", self.tools.__getitem__))
        self.patch(mock.patch.object(session, "find", lambda *_: None))
        self.ro("new", "Lemon Hill")
        self.project = store.game_dir("lemon-hill") / "project"
        self.assets, self.place = self.project / "assets", build.place_file("lemon-hill")
        world = str(self.assets / "Workspace")
        self.luau(f"""
save({json.dumps(world + "/Tree.rbxm")}, model("Tree", 10))
save({json.dumps(world + "/Rock.rbxm")}, model("Rock", 20))
local shop = model("Shop", 30)
local board = make("SurfaceGui", "Board", shop.Part)
make("TextLabel", "Sign", board, {{ Text = "LEMONS 5" }})
save({json.dumps(world + "/Shop.rbxm")}, shop)""")
        self.assertEqual(self.build(), "")

    def luau(self, code, path=""):
        script = self.home / "hands.luau"
        store.write_text(script, HANDS % code)
        done = subprocess.run([self.tools["lune"], "run", str(script), str(path)], capture_output=True, text=True, encoding="utf-8",
                              timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.splitlines()

    def hands(self, code):
        return self.luau("studio()\n" + code, self.place)

    def build(self):
        said = self.ro("build")
        self.assertEqual(self.code, 0, said)
        return "\n".join(line for line in said.splitlines() if not line.startswith("Built "))

    def keep(self, path):
        return self.ro("studio", "keep", path)

    def there(self, home="Workspace"):
        """What stands in the built game now."""
        return sorted(self.luau(f'for _, one in place:GetService("{home}"):GetChildren() do print(one.Name) end', self.place))

    def copies(self):
        return [path for path in by_hand.copies(self.place)]
