"""server_safety_audit.py: planted money and save faults are caught; validated code is not flagged."""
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


def test_nothing_scanned_is_not_a_pass(tmp_path):
    assert audit.audit(tmp_path)["ok"] is False
