"""Strangers in the code, things left unfinished, and code that works for you and not for the people who play."""

import unittest

from test_check_case import Case

HOOK = "https://discord.com/api/webhooks/" + "1" * 19 + "/" + "a" * 60
SHOW = "return {{ start = function(core) core.ui.text(nil, {{ {what} }}) end }}"


class Danger(Case):
    def test_code_from_outside(self):
        self.catches("loads code from somebody else", before="local Helper = require(5912345678)")
        self.catches("loads code from somebody else", before="local ID = 5912345678\nlocal Helper = require(ID)")
        self.quiet(before="local Rules = require(script.Rules)", files={"src/server/Game/Rules.luau": "return {}\n"})

    def test_code_that_hides(self):
        for text, what in (('loadstring("print(1)")()', "loadstring"), ("local all = getfenv(2)", "getfenv"),
                           ("local look = getfenv", "getfenv"), ('getfenv().require(1)', "getfenv"),
                           ("setfenv(1, {})", "setfenv")):
            with self.subTest(text=text):
                self.catches(what, before=text)
        self.quiet(before="local wait = (getfenv and getfenv().task or task).wait")  # the same as task.wait

    def test_talking_to_the_outside(self):
        send = 'local http = game:GetService("HttpService")\nlocal function send(data) http:PostAsync({to}, data) end'
        for to in ('"https://webhook.site/abc"', '"http://example.com/x"', '"https://10.0.0.1/x"'):
            with self.subTest(to=to):
                self.catches("anybody can be reading", before=send.format(to=to))
        self.catches("Discord blocks what Roblox games send", before=send.format(to='"https://discord.com/api/x"'))
        self.catches("cannot be read here", before=send.format(to="GameConfig.name"))
        self.hints("kept as a secret at Roblox", before=send.format(to='http:GetSecret("address")'))
        self.hints("kept as a secret at Roblox", before='local where = game:GetService("HttpService"):GetSecret("a")\n'
                   + send.format(to="where"))
        self.hints("which is not Roblox", before=send.format(to='"https://example.com/players"'))
        self.quiet(before=send.format(to='"https://apis.roblox.com/x"'))
        self.quiet(before="local function get(Data, id) return Data:GetAsync(id) end")  # not the internet

    def test_keys(self):
        for key, what in ((HOOK, "Discord webhook"), ("ghp_" + "a1" * 18, "GitHub key"),
                          ("sk-ant-" + "a1" * 20, "key of an AI service"), ("AIza" + "b" * 35, "key of an AI service"),
                          ("_|WARNING:-DO-NOT-SHARE-THIS.--x", "login cookie"), ("AKIA" + "A" * 16, "A secret key"),
                          ("M" + "a" * 23 + "." + "b" * 6 + "." + "c" * 27, "Discord bot"),
                          ("c" * 48 + "ZXlK" + "d" * 120, "A Roblox key")):
            for text in (f'local KEY = "{key}"', f"-- old one: {key}"):
                with self.subTest(what=what, text=text[:12]):
                    found = self.catches(what, before=text)
                    self.assertNotIn(key, found["say"] + found["fix"])
        self.catches("A secret key", before='local headers = { ["x-api-key"] = "' + "a1b2" * 8 + '" }')
        self.quiet(before="local KEY = game:GetService(\"HttpService\"):GetSecret(\"shop\")")


class Leftovers(Case):
    def test_names_nobody_filled_in(self):
        self.catches("__GAME_NAME__ was never filled in", before='local NAME = "__GAME_NAME__"')
        self.quiet(before='local EMPTY = "__EMPTY__"')

    def test_unfinished_texts(self):
        for text in ("TODO: say something nice", "Lorem ipsum dolor", "Placeholder", "Your text here"):
            with self.subTest(text=text):
                self.catches("unfinished text", client=SHOW.format(what=f'text = "{text}"'))
        for text in ("CARD-TODO-01", "The to-do list", "All done"):
            with self.subTest(text=text):
                self.quiet(client=SHOW.format(what=f'text = "{text}"'))
        self.quiet(client=SHOW.format(what='text = "Buy" -- TODO: a nicer word\n'))
        self.quiet(client="return { start = function(core) core.box.PlaceholderText = core.words.name end }")

    def test_sounds_and_pictures(self):
        play = 'return { start = function(core) core.sounds.play("pling") end }'
        found = self.catches('The sound "pling" has no number', sounds="pling = 0", client=play)
        self.assertIn("./ro find sound pling", found["fix"])
        self.quiet(sounds="pling = 9113849651", client=play)
        self.hints('The sound "pling" has no number', sounds="pling = 0")  # nothing plays it yet
        self.catches("Image has no number", client='return { start = function(core) core.box.Image = "rbxassetid://0" end }')
        self.quiet(client='return { start = function(core) core.box.Image = "" end }')  # to take a picture away


class Slips(Case):
    def test_the_old_way_to_wait(self):
        for name in ("wait", "spawn", "delay"):
            with self.subTest(name=name):
                self.hints("is the old way", before=f"local function go(what) {name}(what) end")
        self.quiet(before="local function go(what) task.wait(what) end local function wait() end wait()")

    def test_things_that_only_work_in_studio(self):
        warp = "workspace.Fire.Emitter.WarpEnabled = true"
        self.hints("Players see the effect without it", before=warp)
        self.catches("does not let a game with it go live", before='local spark = Instance.new("ParticleEmitter2D")')
        self.quiet(before=f"pcall(function() {warp} end)")
        self.hints("Studio does something else here", before='if game:GetService("RunService"):IsStudio() then print(1) end')

    def test_answered_twice(self):
        for way, must in (("OnServerEvent:Connect({})", False), ("OnServerInvoke = {}", True)):
            work = way.format("function(player) print(player) end")
            files = {"src/server/main.server.luau": f"local remote = game.ReplicatedStorage.Ping\nremote.{work}"}
            self.quiet_folder(self.folder(files))
            files["src/server/more.server.luau"] = f"""
                local Storage = game:GetService("ReplicatedStorage")
                Storage:WaitForChild("Ping").{work}"""
            self.finds("Ping is answered in two places", self.folder(files), must)

    def test_a_door_of_their_own(self):
        self.hints("makes its own way for players", before='local door = Instance.new("RemoteEvent")')


class Asks(Case):
    BUY = """buyHat = { args = { "string", "integer?" }, run = function(session, hat, count)
        return GameConfig.hats[hat] ~= nil
    end }"""

    def ask(self, line: str) -> dict:
        return {"requests": self.BUY, "client": f"return {{ start = function(core) {line} end }}"}

    def test_what_the_screens_ask(self):
        found = self.catches('has no request with that name', **self.ask('core.ask("buyhat", "red")'))
        self.assertIn('write "buyHat"', found["fix"])
        self.catches('has no request with that name', **self.ask('local ask = core.ask ask("buyHats", "red")'))
        for line in ('core.ask("buyHat")', 'core.ask("buyHat", 5)', 'core.ask("buyHat", "red", 1, 2)'):
            with self.subTest(line=line):
                self.catches("asked for with the wrong things", **self.ask(line))
        for line in ('core.ask("buyHat", "red")', 'core.ask("buyHat", "red", 2)', 'core.ask("buyHat", "red", 2, core.none())',
                     'local function ask(name) return function() core.ask("buyHat", name) end end ask("Hold")'):
            with self.subTest(line=line):
                self.quiet(**self.ask(line))


if __name__ == "__main__":
    unittest.main()
