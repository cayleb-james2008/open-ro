"""`./ro play --players 2`: several players in the same game at once, the way Studio's own "Server and Clients" does it.

Studio opens one more window for the server and one for every player, and closes them again. There are no pictures of
those windows: this looks for what goes wrong between players.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from .. import store
from . import play, session

CODE = Path(__file__).with_name("players.luau")
MOST, SECONDS, LIMIT = 8, 15, 300

PUT = """
local many, seconds, code, check = %d, %d, %s, %s
for _, context in { "Server", "Client" } do
	local made = Instance.new("Script")
	made.Name, made.Source, made.RunContext = "OpenRoPlayers", code, Enum.RunContext[context]
	made:SetAttribute("Many", many)
	made:SetAttribute("Seconds", seconds)
	if check and context == "Server" then
		local module = Instance.new("ModuleScript")
		module.Name, module.Source, module.Parent = "Check", check, made
	end
	made.Parent = game:GetService(if context == "Server" then "ServerScriptService" else "ReplicatedFirst")
end
workspace:SetAttribute("OpenRoPlayers", "running")
task.spawn(function()
	local ok, answer = pcall(function()
		return game:GetService("StudioTestService"):ExecuteMultiplayerTestAsync(many, "OpenRoPlayers")
	end)
	workspace:SetAttribute("OpenRoPlayers", game:GetService("HttpService"):JSONEncode({ ok = ok, answer = tostring(answer) }))
end)
return "started"
"""

ASK = """return workspace:GetAttribute("OpenRoPlayers") or "gone" """

CLEAN = """
for _, home in { "ServerScriptService", "ReplicatedFirst" } do
	local left = game:GetService(home):FindFirstChild("OpenRoPlayers")
	if left then
		left:Destroy()
	end
end
workspace:SetAttribute("OpenRoPlayers", nil)
return "clean"
"""


def _text(value: str | None) -> str:
    """Any text as Luau, whatever quotes or brackets are in it."""
    return "nil" if value is None else '"' + "".join(f"\\{byte:03d}" for byte in value.encode("utf-8")) + '"'


def together(studio: session.Studio, many: int, check: str | None) -> dict:
    studio.luau(PUT % (many, SECONDS, _text(CODE.read_text(encoding="utf-8")), _text(check)))
    end = time.monotonic() + LIMIT
    try:
        while time.monotonic() < end:
            time.sleep(4)
            said = studio.luau(ASK, session.EDIT, 30)
            if "running" not in said:
                break
        else:
            raise store.Stop("The players did not finish within five minutes. Close the extra Studio windows, then try again.")
    finally:
        studio.luau(CLEAN)
    try:
        answer = json.loads(said)
        return json.loads(answer["answer"]) if answer["ok"] else {"failed": answer["answer"]}
    except (ValueError, KeyError, TypeError):
        return {"failed": said}


def report(found: dict, many: int) -> int:
    if "failed" in found:
        raise store.Stop(f"Studio could not start {many} players: {str(found['failed'])[:500]}")
    rows: dict[str, dict] = {}
    for row in found.get("rows") or []:
        if not any(noise in row["say"] for noise in play.NOISE):
            rows.setdefault(row["say"], {"sides": [], "times": 0})["times"] += 1
            if row["side"] not in rows[row["say"]]["sides"]:
                rows[row["say"]]["sides"].append(row["side"])
    print(f"{found['joined']} of {many} players came in, and they walked around each other for {SECONDS} seconds.")
    if found.get("left"):
        print(f"fix: {found['left']} of them were gone at the end. Was somebody thrown out?")
    for say, row in rows.items():
        print(f"  error on {' and '.join(row['sides'])}, {row['times']} times: {say}")
    check = found.get("check")
    if check:
        print(f"Your check {'answered' if check['ok'] else 'FAILED'}: {check['say'][:1500]}")
    bad = found["joined"] < many or found.get("left") or rows or (check and not check["ok"])
    print("NOT READY. Fix this, then run it again." if bad else "No script errors with several players.")
    return 1 if bad else 0


def run(slug: str, game: dict, many: int, check: str | None) -> int:
    if not 2 <= many <= MOST:
        raise store.Stop(f"Say how many players, from 2 to {MOST}.")
    code = Path(check).read_text(encoding="utf-8") if check else None
    print("Studio opens a few more windows and closes them again. This takes about two minutes.", flush=True)
    with play.open_fresh(slug, game) as studio:
        return report(together(studio, many, code), many)