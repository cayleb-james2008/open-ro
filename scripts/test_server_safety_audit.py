"""server_safety_audit.py: planted money and save faults are caught; validated code is not flagged."""
import subprocess
import sys
from pathlib import Path

import pytest

import server_safety_audit as audit

HANDLER = """
local remote = game.ReplicatedStorage.Remote
remote.OnServerEvent:Connect(function(player, payload)
    local data = profiles[player]
    %s
end)
"""


def codes(tmp_path: Path, **files) -> list:
    for name, text in files.items():
        path = tmp_path / "src" / "server" / f"{name}.server.luau"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return sorted(f["code"] for f in audit.audit(tmp_path)["findings"])


@pytest.mark.parametrize("body", [
    "data.coins += payload.amount",
    "if payload.amount > 0 then data.coins += payload.amount end",
    "data.coins = math.max(data.coins, payload.amount)",
])
def test_client_sent_amounts_are_caught(tmp_path, body):
    assert codes(tmp_path, main=HANDLER % body) == ["CLIENT_AMOUNT"]


def test_a_value_checked_against_server_state_may_be_recorded(tmp_path):
    body = """local world = payload.world
    if world < 1 or world > data.highestWorld then return end
    data.questCoins = math.max(data.questCoins, world)"""
    assert codes(tmp_path, main=HANDLER % body) == []


def test_bare_writes_are_caught_and_a_pcalling_wrapper_protects(tmp_path):
    bare = 'local store = game:GetService("DataStoreService"):GetDataStore("x")\nlocal function save(id, v)\n    store:SetAsync(id, v)\nend\nsave(1, 2)\n'
    assert codes(tmp_path, main=bare) == ["UNSAFE_WRITE"]
    wrapped = """local store = game:GetService("DataStoreService"):GetDataStore("x")
local function retry<T>(fn: () -> T): (boolean, T?)
    local good, result = pcall(fn)
    return good, result
end
local function save(id, v)
    retry(function()
        store:UpdateAsync(id, function() return v end)
        return true
    end)
end
save(1, 2)
"""
    assert codes(tmp_path, main=wrapped) == []


def test_a_receipt_granted_before_it_is_saved_is_caught(tmp_path):
    early = """local market = game:GetService("MarketplaceService")
market.ProcessReceipt = function(receipt)
    profiles[receipt.PlayerId].coins += 100
    return Enum.ProductPurchaseDecision.PurchaseGranted
end
"""
    assert codes(tmp_path, main=early) == ["EARLY_GRANT"]


def test_a_free_trial_saved_as_a_purchase_is_caught(tmp_path):
    trial = """local market = game:GetService("MarketplaceService")
market.PromptGamePassPurchaseFinished:Connect(function(player, id, bought)
    if bought then profiles[player].ownedGamePasses[id] = true end
end)
"""
    assert codes(tmp_path, main=trial) == ["PASS_OWNERSHIP"]
    checked = """local market = game:GetService("MarketplaceService")
market.PromptGamePassPurchaseFinished:Connect(function(player, id, bought)
    local info = market:GetPassOwnershipAsync(player, id)
    if bought and info.Owned then profiles[player].ownedGamePasses[id] = true end
end)
"""
    assert codes(tmp_path, main=checked) == []


def test_ownership_checked_through_a_helper_counts(tmp_path):
    helper = """local market = game:GetService("MarketplaceService")
local function status(player, id)
    local ok, info = pcall(function() return market:GetPassOwnershipAsync(player, id) end)
    return info
end
market.PromptGamePassPurchaseFinished:Connect(function(player, id, bought)
    local info = status(player, id)
    if bought and info.Owned then profiles[player].ownedGamePasses[id] = true end
end)
"""
    assert codes(tmp_path, main=helper) == []


@pytest.mark.parametrize("flag, expected", [("true", []), ("false", ["CLIENT_AMOUNT"]), ("data.isSet", ["CLIENT_AMOUNT"])])
def test_a_branch_a_literal_flag_rules_out_is_not_judged(tmp_path, flag, expected):
    server = """local function bump(data, amount, isSet)
    if isSet then
        data.coins = math.max(data.coins, amount)
    else
        data.coins += amount
    end
end
""" + HANDLER % ("local world = payload.world\n    if world < 1 or world > data.highestWorld then return end\n    "
                 "bump(data, world, %s)" % flag)
    assert codes(tmp_path, main=server) == expected


@pytest.mark.parametrize("body", [
    # a word like "end" inside an interpolated string must not close the handler
    "print(`reached the end`)\n    data.coins += payload.amount",
    # adding a client value and subtracting a fee is still a client credit
    "if payload.amount < 0 then return end\n    data.coins = data.coins + payload.amount - 1",
    # a client number passed through a helper is still the client's number
    "data.coins += whole(payload.amount)",
])
def test_client_amounts_hidden_by_shape_are_still_caught(tmp_path, body):
    helper = "local function whole(n)\n    local m = math.floor(n)\n    return m\nend\n"
    assert codes(tmp_path, main=helper + HANDLER % body) == ["CLIENT_AMOUNT"]


@pytest.mark.parametrize("body", [
    "if payload.amount < 0 then return end\n    data.coins = math.max(0, data.coins - payload.amount)",
    "if payload.amount < 0 then return end\n    data.coins = data.coins - payload.amount",
    "data.coins += price(payload.id)",
    # the client picks how many rolls; what each roll is worth is decided here
    "local result = roll(payload.count)\n    data.coins += result.salvaged",
])
def test_spending_and_server_priced_lookups_are_not_flagged(tmp_path, body):
    helper = ("local PRICES = { sword = 5 }\nlocal function price(id)\n    return PRICES[id] or 0\nend\n"
              "local function roll(count)\n    local made = count * 1\n    return { entries = made, salvaged = made * 3 }\nend\n")
    assert codes(tmp_path, main=helper + HANDLER % body) == []


def test_a_write_also_reached_without_pcall_is_caught(tmp_path):
    text = ('local store = game:GetService("DataStoreService"):GetDataStore("x")\n'
            "local function save(p)\n    store:SetAsync(p.UserId, 1)\nend\n"
            "pcall(save, nil)\ngame.Players.PlayerRemoving:Connect(save)\n")
    assert codes(tmp_path, main=text) == ["UNSAFE_WRITE"]


RECEIPT = """local market = game:GetService("MarketplaceService")
local store = game:GetService("DataStoreService"):GetDataStore("x")
market.ProcessReceipt = function(info)
%s
    return Enum.ProductPurchaseDecision.PurchaseGranted
end
"""


@pytest.mark.parametrize("body", [
    "    local ok = pcall(function() store:SetAsync(info.PurchaseId, true) end)\n    profiles[info.PlayerId].coins += 100",
    "    profiles[info.PlayerId].coins += 100\n    if info.PlayerId > 0 then\n"
    "        local ok = pcall(function() store:SetAsync(info.PurchaseId, true) end)\n"
    "        if not ok then return Enum.ProductPurchaseDecision.NotProcessedYet end\n    end",
])
def test_a_save_that_is_ignored_or_only_on_one_branch_does_not_count(tmp_path, body):
    assert codes(tmp_path, main=RECEIPT % body) == ["EARLY_GRANT"]


def test_a_checked_save_counts(tmp_path):
    body = ("    profiles[info.PlayerId].coins += 100\n"
            "    local ok = pcall(function() store:SetAsync(info.PurchaseId, true) end)\n"
            "    if not ok then return Enum.ProductPurchaseDecision.NotProcessedYet end")
    assert codes(tmp_path, main=RECEIPT % body) == []


@pytest.mark.parametrize("shadow", ["local isSet: boolean = data.vip", "local isSet, why = data.vip, 1"])
def test_a_flag_that_is_redefined_is_not_trusted(tmp_path, shadow):
    server = """local function bump(data, amount, isSet)
    %s
    if isSet then
        data.coins = math.max(data.coins, amount)
    else
        data.coins += amount
    end
end
""" % shadow + HANDLER % ("local world = payload.world\n    if world < 1 or world > data.highestWorld then return end\n    "
                        "bump(data, world, true)")
    assert codes(tmp_path, main=server) == ["CLIENT_AMOUNT"]


CHECKED_GAIN = "if payload.gain < 0 or payload.gain > data.maxGain then return end\n    "


@pytest.mark.parametrize("body", [
    CHECKED_GAIN + "data.coins = data.coins + payload.gain - payload.cost",
    "if payload.amount < 0 then return end\n    data.coins = if data.vip then data.coins - 1 else payload.amount",
    "data.coins += typed(payload.amount)",
    "data.coins += added(payload.amount)",
    "local ok, got = second(payload.amount)\n    data.coins += got",
    "data.coins += twice(payload.amount)",
])
def test_the_second_review_shapes_are_caught(tmp_path, body):
    helpers = ("local function typed(n)\n    local m: number = math.floor(n)\n    return m\nend\n"
               "local function added(n)\n    local t = 0\n    t += n\n    return t\nend\n"
               "local function second(n)\n    return true, n\nend\n"
               "local function once(n)\n    return n\nend\n"
               "local function twice(n)\n    return once(n)\nend\n")
    assert "CLIENT_AMOUNT" in codes(tmp_path, main=helpers + HANDLER % body)


def test_a_validator_helper_that_checks_the_range_is_clean(tmp_path):
    helper = ("local function whole(v)\n    if type(v) ~= 'number' or v < 1 then return nil end\n"
              "    return math.floor(v)\nend\n")
    body = "local amount = whole(payload.amount)\n    if not amount or data.gems < amount then return end\n    data.gems -= amount"
    assert codes(tmp_path, main=helper + HANDLER % body) == []


@pytest.mark.parametrize("body, expected", [
    ("    local ok = pcall(function() store:SetAsync(info.PurchaseId, true) end)\n"
     "    if not ok then warn('save failed') end", ["EARLY_GRANT"]),
    ("    local ok = pcall(function() store:SetAsync(info.PurchaseId, true) end)\n    assert(ok, 'save failed')", []),
    ("    local ok = retry(function() return store:UpdateAsync(info.PurchaseId, function() return true end) end)\n"
     "    if not ok then return Enum.ProductPurchaseDecision.NotProcessedYet end", []),
    ("    local ok: boolean = pcall(function() store:SetAsync(info.PurchaseId, true) end)\n"
     "    if not ok then return Enum.ProductPurchaseDecision.NotProcessedYet end", []),
])
def test_the_save_result_has_to_stop_a_failed_grant(tmp_path, body, expected):
    helper = "local function retry(fn)\n    local ok = pcall(fn)\n    return ok\nend\n"
    assert codes(tmp_path, main=helper + RECEIPT % body) == expected


def test_a_write_passed_to_pcall_is_a_save(tmp_path):
    text = """local market = game:GetService("MarketplaceService")
local store = game:GetService("DataStoreService"):GetDataStore("x")
local function record(id)
    local ok = pcall(store.UpdateAsync, store, id, function() return true end)
    return ok
end
market.ProcessReceipt = function(info)
    if info.ProductId == 1 and record(info.PurchaseId) then
        return Enum.ProductPurchaseDecision.PurchaseGranted
    end
    return Enum.ProductPurchaseDecision.NotProcessedYet
end
"""
    assert codes(tmp_path, main=text) == []


def test_a_module_that_returns_one_function_is_followed(tmp_path):
    check = """return function(marketplace, player, passId)
    local ok, info = pcall(function() return marketplace:GetPassOwnershipAsync(player, passId) end)
    return info.Active, info.Owned
end
"""
    main = """local market = game:GetService("MarketplaceService")
local PassCheck = require(script.Parent.PassCheck)
market.PromptGamePassPurchaseFinished:Connect(function(player, id, bought)
    local active, owned = PassCheck(market, player, id)
    if owned then profiles[player].ownedGamePasses[id] = true end
end)
"""
    assert codes(tmp_path, main=main, PassCheck=check) == []


def test_a_grant_inside_the_success_arm_counts(tmp_path):
    main = RECEIPT.replace("    return Enum.ProductPurchaseDecision.PurchaseGranted\n", "") % (
        "    local ok = pcall(function() store:SetAsync(info.PurchaseId, true) end)\n    if ok then\n"
        "        return Enum.ProductPurchaseDecision.PurchaseGranted\n    end\n"
        "    return Enum.ProductPurchaseDecision.NotProcessedYet")
    assert codes(tmp_path, main=main) == []


def test_reading_a_flag_elsewhere_does_not_unprune_its_dead_branch(tmp_path):
    server = """local function bump(data, amount, isSet)
    if isSet then
        data.coins = math.max(data.coins, amount)
    else
        data.coins += amount
    end
    print(isSet)
end
""" + HANDLER % ("local world = payload.world\n    if world < 1 or world > data.highestWorld then return end\n    "
                 "bump(data, world, true)")
    assert codes(tmp_path, main=server) == []


def test_nothing_scanned_is_not_a_pass(tmp_path):
    assert audit.audit(tmp_path)["ok"] is False


def test_the_new_game_template_passes(tmp_path):
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, str(root / "scripts" / "factory.py"), "scaffold", "--name", "Gate Probe",
                           "--no-git", "--no-gate", str(tmp_path / "game")], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    assert audit.audit(tmp_path / "game")["ok"] is True
