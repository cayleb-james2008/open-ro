"""What a player's device may not decide. Every rule is shown a game that breaks it and one that does it well."""

import unittest

from test_check_case import Case

PAY = """
local function pay(save, price)
	for name, amount in price do
		if (save[name] or 0) < amount then return false end
	end
	for name, amount in price do save[name] -= amount end
	return true
end"""
LOOK = """
	local item = GameConfig.hats[hat]
	if not item or session.save.hats[hat] then return false end"""


class Amounts(Case):
    def test_how_much_they_get(self):
        for amount in ("amount", "math.clamp(amount, 0, 50)", "math.floor(amount) * 2"):
            with self.subTest(amount=amount):
                self.catches("added to coins", requests=f"""add = {{ args = {{ "number" }}, run = function(session, amount)
                    session.save.coins += {amount}
                    return true
                end }}""")
        give = "local function give(session, n) session.save.coins = session.save.coins + n end"
        self.catches("added to coins", before=give, requests="""add = { args = { "number" }, run = function(session, amount)
            give(session, amount)
            return true
        end }""")
        self.quiet(before=give, requests="""finish = { every = 1, run = function(session)
            give(session, GameConfig.reward)
            return true
        end }""")

    def test_the_price(self):
        self.catches("says what it costs", requests=f"""buy = {{ args = {{ "string", "number" }},
            run = function(session, hat, price)
                {LOOK}
                if price < 0 or session.save.coins < price then return false end
                session.save.coins -= price
                session.save.hats[hat] = true
                return true
            end }}""")
        self.quiet(requests=f"""buy = {{ args = {{ "string" }}, run = function(session, hat)
            {LOOK}
            if session.save.coins < item.price then return false, "notEnough" end
            session.save.coins -= item.price
            session.save.hats[hat] = true
            return true
        end }}""")

    def test_a_number_below_zero(self):
        buy = """buy = {{ args = {{ "integer" }}, run = function(session, count)
            {check}
            local cost = count * GameConfig.potion.price
            if session.save.coins < cost then return false end
            session.save.coins -= cost
            session.save.potions += count
            return true
        end }}"""
        self.catches("can be a negative number", requests=buy.format(check=""))
        for check in ("if count < 1 or count > 99 then return false end", "count = math.clamp(count, 1, 99)",
                      "if count > 99 then count = 99 end if count < 1 then count = 1 end"):
            with self.subTest(check=check):
                self.quiet(requests=buy.format(check=check))

    def test_paying_with_nothing(self):
        buy = """buy = {{ args = {{ "string" }}, run = function(session, hat)
            %s
            {check}
            session.save.hats[hat] = true
            return true
        end }}""" % LOOK
        for check in ("session.save.coins -= item.price",
                      'if session.save.coins < item.price then print("poor") end session.save.coins -= item.price'):
            with self.subTest(check=check):
                self.catches("without checking first", requests=buy.format(check=check))
        self.catches("takes potions without checking", requests="""drink = { run = function(session)
            session.save.potions -= 1
            session.temp.boost = 2
            return true
        end }""")
        self.quiet(before=PAY, requests=buy.format(
            check="if not pay(session.save, { coins = item.price }) then return false end"))
        self.quiet(requests="""sellAll = { run = function(session)
            local earned = session.save.potions * 5
            session.save.potions = 0
            session.save.coins += earned
            return true
        end },
        rebirth = { run = function(session)
            if session.save.coins < 1000 then return false end
            session.save.coins = 0
            session.save.rebirths = (session.save.rebirths or 0) + 1
            return true
        end }""")

    def test_pads_and_prompts(self):
        pad = """workspace.Pad.Touched:Connect(function(hit)
            local player = game:GetService("Players"):GetPlayerFromCharacter(hit.Parent)
            local session = player and core.get(player)
            if not session {check} then return end
            session.save.coins -= 100
            {gives}
        end)"""
        hat = "session.save.hats.red = true"
        self.catches("without checking first", before=pad.format(check="", gives=hat))
        self.quiet(before=pad.format(check="or session.save.coins < 100", gives=hat))
        self.quiet(before=pad.format(check="", gives=""))  # lava that costs coins is a punishment

    def test_a_name_they_made_up(self):
        self.catches("picks what changes", requests="""take = { args = { "string" }, run = function(session, hat)
            session.save.hats[hat] = true
            return true
        end }""")
        self.catches("picks what changes", requests="""train = { args = { "string" }, run = function(session, stat)
            session.save[stat] += 1
            return true
        end }""")
        wear = """wear = {{ args = {{ "string" }}, run = function(session, hat)
            {check}
            session.save.wearing = hat
            return true
        end }}"""
        self.catches("saved exactly as", requests=wear.format(check=""))
        self.quiet(requests=wear.format(check="if not session.save.hats[hat] then return false end"))

    def test_free_coins(self):
        self.catches("ten times a second", requests="""claim = { run = function(session)
            session.save.coins += GameConfig.reward
            return true
        end }""")
        code = """code = {{ args = {{ "string" }}, run = function(session, text)
            local code = string.upper(text)
            local reward = GameConfig.codes[code]
            if not reward {check} then return false end
            session.save[`code{{code}}`] = true
            session.save.coins += reward
            return true
        end }}"""
        self.catches("ten times a second", requests=code.format(check=""))
        self.quiet(requests=code.format(check="or session.save[`code{code}`]"))
        self.quiet(requests="""daily = { run = function(session)
            if core.time() - (session.save.lastDaily or 0) < 86400 then return false end
            session.save.lastDaily = core.time()
            session.save.coins += GameConfig.reward
            return true
        end }""")

    def test_again_and_again(self):
        brew = """brew = {{ args = {{ "integer" }}, run = function(session, count)
            {check}
            for i = 1, count do
                if session.save.coins >= 5 then
                    session.save.coins -= 5
                    session.save.potions += 1
                end
            end
            return true
        end }}"""
        self.catches("repeats as often", requests=brew.format(check=""))
        self.quiet(requests=brew.format(check="if count > 100 then return false end"))

    def test_hitting(self):
        hit = """hit = {{ args = {{ "Instance", "number" }}, every = 0.3, run = function(session, enemy, damage)
            {check}
            local humanoid = enemy:FindFirstChildOfClass("Humanoid")
            if not humanoid then return false end
            humanoid:TakeDamage({damage})
            return damage > 0
        end }}"""
        near = "if not core.near(session, enemy, 12) then return false end"
        self.catches("on the whole map", requests=hit.format(check="", damage=10))
        self.catches("how much damage", requests=hit.format(check=near, damage="damage"))
        self.quiet(requests=hit.format(check=near, damage=10))

    def test_their_own_record(self):
        self.catches("added to best", requests="""score = { args = { "number" }, run = function(session, score)
            if score > session.save.best then session.save.best = score end
            return true
        end }""")
        self.quiet(requests="""level = { args = { "integer" }, run = function(session, level)
            if level < 1 or level > session.save.best then return false end
            session.save.level = level
            return true
        end }""")

    def test_values_the_core_throws_away(self):
        self.catches("is always nil", requests="""buy = { args = { "string" }, run = function(session, hat, count)
            return GameConfig.hats[hat] ~= nil and count ~= nil
        end }""")
        self.quiet(requests="""buy = { args = { "string", "integer?" }, run = function(session, hat, count)
            return GameConfig.hats[hat] ~= nil and count ~= nil
        end }""")

    def test_what_players_write(self):
        name = """name = {{ args = {{ "string" }}, run = function(session, name)
            {filter}
            core.tellAll("pet", {{ name = name }})
            return true
        end }}"""
        self.catches("without Roblox's filter", requests=name.format(filter="if #name > 20 then return false end"))
        self.quiet(requests=name.format(filter="""local ran, clean = pcall(function()
                local result = game:GetService("TextService"):FilterStringAsync(name, session.id)
                return result:GetNonChatStringForBroadcastAsync()
            end)
            if not ran then return false end
            name = clean"""))

    def test_things_players_may_decide(self):
        self.quiet(requests="""set = { args = { "boolean", "number" }, run = function(session, on, volume)
            session.save.music = on
            session.save.volume = math.clamp(volume, 0, 1)
            return true
        end },
        place = { args = { "string", "number" }, run = function(session, item, x)
            if not session.save.hats[item] then return false end
            table.insert(session.save.pets, { item = item, x = math.clamp(x, -50, 50) })
            return true
        end },
        gift = { args = { "integer", "integer" }, run = function(session, id, count)
            if count < 1 or session.save.coins < count then return false end
            local friend = core.get(game:GetService("Players"):GetPlayerByUserId(id))
            if not friend or friend == session then return false end
            session.save.coins -= count
            friend.save.coins += count
            return true
        end }""")


if __name__ == "__main__":
    unittest.main()
