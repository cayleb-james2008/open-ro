"""Checks for the 2027 Roblox API deadlines (RejectCharacterDeletions, GetProductInfoAsync, PlayerOwnsBundleAsync)."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openro.check import problems  # noqa: E402


def _check_files(files: dict[str, str]) -> list[dict]:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for rel, body in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        return problems(root)


class DeadlineChecks(unittest.TestCase):
    def test_flags_client_character_destroy(self):
        rows = _check_files({
            "src/client/Main.client.luau": """
local Players = game:GetService("Players")
local player = Players.LocalPlayer
local char = player.Character
char:Destroy()
local head = char:WaitForChild("Head")
head:Destroy()
player.Character:Destroy()
""",
        })
        hits = [r for r in rows if "RejectCharacterDeletions" in r["say"]]
        self.assertTrue(hits, f"expected RejectCharacterDeletions hit, got: {rows}")
        self.assertTrue(all(r["must"] for r in hits))

    def test_allows_server_character_destroy(self):
        rows = _check_files({
            "src/server/Main.server.luau": """
local function reset(player)
    if player.Character then
        player.Character:Destroy()
    end
end
""",
        })
        hits = [r for r in rows if "RejectCharacterDeletions" in r["say"]]
        self.assertEqual(hits, [])

    def test_flags_get_product_info_async_product_id(self):
        rows = _check_files({
            "src/server/Main.server.luau": """
local MarketplaceService = game:GetService("MarketplaceService")
local info = MarketplaceService:GetProductInfoAsync(12345, Enum.InfoType.Asset)
print(info.ProductId)
local direct = MarketplaceService:GetProductInfoAsync(67890).ProductId
local ok, safe = pcall(function()
    return MarketplaceService:GetProductInfoAsync(11111)
end)
if ok then
    print(safe.ProductId)
end
""",
        })
        hits = [r for r in rows if "GetProductInfoAsync" in r["say"]]
        self.assertTrue(hits, f"expected GetProductInfoAsync hit, got: {rows}")
        self.assertIn("2027", hits[0]["say"])

    def test_allows_process_receipt_product_id(self):
        rows = _check_files({
            "src/server/Main.server.luau": """
local MarketplaceService = game:GetService("MarketplaceService")
MarketplaceService.ProcessReceipt = function(receiptInfo)
    local id = receiptInfo.ProductId
    return Enum.ProductPurchaseDecision.PurchaseGranted
end
""",
        })
        hits = [r for r in rows if "GetProductInfoAsync" in r["say"]]
        self.assertEqual(hits, [])

    def test_flags_client_player_owns_bundle_for_other_player(self):
        rows = _check_files({
            "src/client/Main.client.luau": """
local AvatarEditorService = game:GetService("AvatarEditorService")
local function checkOther(otherPlayer)
    return AvatarEditorService:PlayerOwnsBundleAsync(otherPlayer, 999)
end
""",
        })
        hits = [r for r in rows if "PlayerOwnsBundleAsync" in r["say"]]
        self.assertTrue(hits, f"expected PlayerOwnsBundleAsync hit, got: {rows}")
        self.assertIn("Jan 15, 2027", hits[0]["say"])

    def test_allows_client_player_owns_bundle_for_local_player(self):
        rows = _check_files({
            "src/client/Main.client.luau": """
local Players = game:GetService("Players")
local lp = Players.LocalPlayer
local AvatarEditorService = game:GetService("AvatarEditorService")
local a = AvatarEditorService:PlayerOwnsBundleAsync(Players.LocalPlayer, 999)
local b = AvatarEditorService:PlayerOwnsBundleAsync(lp, 999)
""",
        })
        hits = [r for r in rows if "PlayerOwnsBundleAsync" in r["say"]]
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
