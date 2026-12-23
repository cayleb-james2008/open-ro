"""See the game the way a phone, a tablet, a computer and a TV show it, using Studio's own device simulator."""

from __future__ import annotations

from pathlib import Path

from .. import store
from .session import CLIENT, EDIT, Studio

VIEWS = {  # name: kind of device, then the screen size to look for
    "small-phone": ("Phone", 667, 375),
    "phone": ("Phone", 844, 390),
    "tablet": ("Tablet", 1180, 820),
    "computer": ("Desktop", 1920, 1080),
    "tv": ("Console", 1920, 1080),
}
CHECK = Path(__file__).with_name("screen_check.luau")

SWITCH = """
local sim = game:GetService("StudioDeviceSimulatorService")
local form, width, height = Enum.DeviceForm.%s, %d, %d
local before = sim:GetDeviceAsync()
local best, name, gap
for _, id in sim:GetDeviceListAsync() do
	local info = sim:GetDeviceInfoAsync(id)
	if info.DeviceForm == form and not info.IsCustom then
		local wide, high = math.max(info.Width, info.Height), math.min(info.Width, info.Height)
		local off = math.abs(wide - width) + math.abs(high - height)
		if not gap or off < gap then
			best, name, gap = id, info.Name, off
		end
	end
end
assert(best, "Studio has no device of this kind")
sim:SetDeviceAsync(best)
if form == Enum.DeviceForm.Phone or form == Enum.DeviceForm.Tablet then
	sim:SetOrientationAsync(Enum.ScreenOrientation.LandscapeRight)
end
return game:GetService("HttpService"):JSONEncode({ before = before, name = name })
"""

# "default" is Studio without another device. StopSimulationAsync does the same, but it crashed Studio about one time in
# five when it came right after Stop (tried in December 2026: 4 crashes in 19 rounds, and none in 13 rounds this way).
BACK = """
game:GetService("StudioDeviceSimulatorService"):SetDeviceAsync(%s)
return "ok"
"""


def switch(studio: Studio, view: str) -> dict:
    """Show the game as this device does. Returns what to give back to `restore`."""
    if view not in VIEWS:
        raise store.Stop(f"There is no view called {view}. Known: {', '.join(VIEWS)}.")
    return studio.data(SWITCH % VIEWS[view], CLIENT if studio.playing() else EDIT)


def restore(studio: Studio, before: str) -> None:
    """Leave Studio's screen the way the person had it."""
    quoted = '"' + "".join(ch for ch in before if ch.isalnum() or ch in "-_ .()") + '"'
    studio.luau(BACK % quoted, CLIENT if studio.playing() else EDIT)


def look_over(studio: Studio) -> dict:
    """What a player could not read, reach or press on this screen right now."""
    found = studio.data(CHECK.read_text(encoding="utf-8"), CLIENT)
    problems = found.get("problems") or []
    found["problems"] = list(problems.values()) if isinstance(problems, dict) else problems
    return found
