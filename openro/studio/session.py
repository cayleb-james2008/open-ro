"""One open Studio window: run code in it, press Play, take pictures, read its messages."""

from __future__ import annotations

import base64
import json
import sys
import time
from pathlib import Path

from .. import store
from . import link, where

EDIT, SERVER, CLIENT = "Edit", "Server", "Client"
# A game started through Studio's agent tool ends with the conversation that started it. One started from inside goes on.
STAY = """
task.spawn(function()
	pcall(function()
		game:GetService("StudioTestService"):ExecutePlayModeAsync("openro")
	end)
end)
return "asked"
"""
OPENING = 180  # seconds; the first start after a Studio update is slow
REPORTING = 15  # seconds; a busy computer needs this long until an open window answers a new conversation
NOT_THERE = ("Studio did not show the game within three minutes. Look at the Studio window: it may be asking to sign in, "
             "updating, or its agent switch is off. Steps: ./ro clicks studio-link")


def _listed(connection: link.Link) -> list[dict]:
    try:
        found = json.loads(link.text_of(connection.call("list_roblox_studios", seconds=30)))
    except ValueError:
        return []
    return found.get("studios", []) if isinstance(found, dict) else found


def windows(connection: link.Link, wanted=lambda row: True) -> list[dict]:
    """The open Studio windows that are `wanted`. Remembers once that the person's switch for agents works.

    A window that is open needs a moment to report to a new conversation, so an empty answer is asked again.
    """
    end, short = time.monotonic() + (REPORTING if where.running() else 0), None
    while True:
        rows = _listed(connection)
        if rows and not store.person().get("studioLinked"):
            store.save_person({**store.person(), "studioLinked": True})
        found = [row for row in rows if wanted(row)]
        if rows and short is None:
            short = time.monotonic() + 2  # others have reported already, so this one is not far behind
        if found or time.monotonic() > (min(end, short) if short else end):
            return found
        time.sleep(0.3)


def _native(path: Path) -> str:
    """The path as Studio itself sees it. On Linux it runs under Wine, where / is drive Z."""
    return "Z:" + str(path).replace("/", "\\") if sys.platform.startswith("linux") else str(path)


class Studio:
    def __init__(self, connection: link.Link, row: dict):
        self.link, self.id, self.file = connection, row["id"], row.get("file") or row.get("name") or ""

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.link.close()

    # ------------------------------------------------ asking

    def tool(self, name: str, seconds: float = 120, **arguments) -> dict:
        answer = self.link.call(name, {"studio_id": self.id, **arguments}, seconds)
        if answer.get("isError"):
            if where.running() is False:
                raise link.Gone()
            raise store.Stop(f"Studio said no to {name}: {link.text_of(answer)[-900:]}")
        return answer

    def say(self, name: str, seconds: float = 120, **arguments) -> str:
        return link.text_of(self.tool(name, seconds, **arguments))

    def luau(self, code: str, place: str = EDIT, seconds: float = 120) -> str:
        return self.say("execute_luau", seconds + 10, code=code, datamodel_type=place, timeout=seconds)

    def data(self, code: str, place: str = EDIT, seconds: float = 120):
        """Code that returns a table or JSONEncode(...); a list may come back as {"1": .., "2": ..}."""
        said = self.luau(code, place, seconds)
        try:
            value = json.loads(said)
            return json.loads(value) if isinstance(value, str) else value
        except ValueError:
            raise store.Stop(f"Studio gave an answer that could not be read: {said[:300]}") from None

    def playing(self) -> bool:
        return "Mode: Play" in self.say("get_studio_state", 30)

    # ------------------------------------------------ doing

    def play(self, stay: bool = False) -> None:
        """Press Play and wait for the character. With `stay` the game goes on after this conversation, for the next command."""
        if not self.playing():
            if stay:
                self.luau(STAY)
            else:
                self.tool("start_stop_play", 120, is_start=True)
        end = time.monotonic() + 60
        ready = "local p = game:GetService('Players').LocalPlayer return (p and p.Character and p.Character:FindFirstChild('HumanoidRootPart')) and 'yes' or 'no'"
        while time.monotonic() < end:
            try:
                if "yes" in self.luau(ready, CLIENT, 10):
                    return
            except store.Stop:
                pass  # the player's side is still starting
            time.sleep(1)
        raise store.Stop("The game started but no character appeared within a minute. Read the messages with "
                         "./ro studio log, then fix the first error.")

    def stop(self) -> None:
        if self.playing():
            self.tool("start_stop_play", 60, is_start=False)

    def picture(self, target: Path, camera: list | None = None, look: list | None = None, clean: bool = False) -> Path:
        view = CLIENT if self.playing() else EDIT
        hide = clean and view == CLIENT
        if hide:
            self.luau(
                "local pg = game:GetService('Players').LocalPlayer:FindFirstChildOfClass('PlayerGui')\n"
                "local saved = {}\n"
                "if pg then for _, g in pg:GetChildren() do if g:IsA('ScreenGui') then "
                "saved[g] = g.Enabled; g.Enabled = false end end end\n"
                "for _, g in workspace:GetDescendants() do if g:IsA('BillboardGui') then "
                "saved[g] = g.Enabled; g.Enabled = false end end\n"
                "_G._openroCleanGuis = saved\nreturn 'hidden'",
                CLIENT,
            )
        try:
            extra = {"camera_position": camera, "look_at_position": look} if camera and look else {}
            answer = self.tool("screen_capture", 60, capture_id="ScreenCapture_1", datamodel_type=view, **extra)
        finally:
            if hide:
                try:
                    self.luau(
                        "for g, was in (_G._openroCleanGuis or {}) do if g.Parent then g.Enabled = was end end\n"
                        "_G._openroCleanGuis = nil\nreturn 'restored'",
                        CLIENT,
                    )
                except store.Stop:
                    pass
        image = next((part for part in answer.get("content", []) if part.get("type") == "image"), None)
        if not image:
            raise store.Stop("Studio took no picture. Its window must be open and not minimized.")
        target = target.with_suffix(".png" if "png" in str(image.get("mimeType")) else ".jpg")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(base64.b64decode(image["data"]))
        return target

    def messages(self) -> str:
        return self.say("get_console_output", 30)

    def save(self) -> str:
        return self.say("save_place", 120)

    def close_place(self) -> None:
        self.tool("close_place", 90)


def find(file_name: str | None = None, place: int | None = None) -> Studio | None:
    """The open Studio window with this file, or this place on Roblox. Any open game when nothing is given."""
    try:
        connection = link.open_link()
    except store.Stop:
        return None
    def this_game(row: dict) -> bool:
        if row.get("mode") == "Unavailable":
            return False
        if place:
            return str(row.get("placeId")) == str(place)
        return not file_name or (row.get("file") or row.get("name")) == file_name
    try:
        rows = windows(connection, this_game)
        if rows:
            return Studio(connection, rows[0])
    except BaseException:
        connection.close()
        raise
    connection.close()
    return None


def need(file_name: str | None = None, place: int | None = None) -> Studio:
    studio = find(file_name, place)
    if not studio:
        raise store.Stop("The game is not open in Studio. Open it with: ./ro studio open")
    return studio


def open_file(place: Path) -> Studio:
    """Show a place file in Studio: in an empty window when there is one, else in a new window.

    A window with another game in it is never touched: it may hold the person's own unsaved work.
    """
    place, opened = place.resolve(), None
    empty = _empty_window()
    if empty:
        with empty:
            opened = _window_id(empty.say("open_place", OPENING, file_path=_native(place)))
    else:
        where.launch(place)
    return _wait_for(opened, file_name=place.name)


def open_cloud(place: int, universe: int) -> Studio:
    """Show a game that lives on Roblox. Only games this account may change can be opened."""
    studio = find(place=place)
    if studio:
        return studio
    empty, end = _empty_window(), time.monotonic() + OPENING
    if not empty:
        where.launch()
    while not empty and time.monotonic() < end:
        time.sleep(2)
        empty = _empty_window()
    if not empty:
        raise store.Stop(NOT_THERE)
    with empty:
        opened = _window_id(empty.say("open_place", OPENING, place_id=int(place), universe_id=int(universe)))
    return _wait_for(opened, place=place)


def _wait_for(opened: str | None, **which) -> Studio:
    start = time.monotonic()
    while time.monotonic() < start + OPENING:
        # Studio's list shows the window's old number for a while after opening, so its own answer is used first.
        studio = _by_id(opened, which.get("file_name") or "") if opened and time.monotonic() < start + 45 else find(**which)
        if studio and _answers(studio):
            return studio
        time.sleep(1.5)
    raise store.Stop(NOT_THERE)


def _window_id(said: str) -> str | None:
    try:
        return json.loads(said).get("studio_id")
    except (ValueError, AttributeError):
        return None


def _by_id(window: str, file_name: str) -> Studio | None:
    try:
        return Studio(link.open_link(), {"id": window, "file": file_name})
    except store.Stop:
        return None


def _answers(studio: Studio) -> bool:
    """Closes the conversation again when the window is not ready to work in yet."""
    try:
        studio.luau("return 1", EDIT, 10)
        return True
    except store.Stop:
        studio.link.close()
        return False


def _empty_window() -> Studio | None:
    try:
        connection = link.open_link()
    except store.Stop:
        return None
    try:
        rows = windows(connection, lambda row: row.get("mode") == "Unavailable")
        if rows:
            return Studio(connection, rows[0])
    except BaseException:
        connection.close()
        raise
    connection.close()
    return None

