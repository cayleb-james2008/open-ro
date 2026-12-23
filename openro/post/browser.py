"""A browser window of its own for posting. The person signs in there once, and the sign-in stays on this computer.

While they type a password nothing is connected to the window. Only for posting it is started with a line for this tool.
OPENRO_BROWSER=http://127.0.0.1:PORT uses a browser that is already open with such a line.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from .. import store
from .wire import Wire

PLACES = {
    "win32": [rf"{root}\{path}" for path in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe")
              for root in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                           os.environ.get("LOCALAPPDATA", ""))],
    "darwin": ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
               "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser", "/Applications/Chromium.app/Contents/MacOS/Chromium"],
}
NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave", "brave-browser")
# Looks through everything on the page, also inside the closed-off parts that YouTube is made of.
FIND = """(css, words, last) => {
  const all = [];
  const walk = (root) => { for (const one of root.querySelectorAll('*')) { if (one.matches(css)) all.push(one); if (one.shadowRoot) walk(one.shadowRoot); } };
  walk(document);
  const seen = all.filter((one) => {
    if (one.type === 'file') return true;
    const box = one.getBoundingClientRect();
    return box.width > 0 && box.height > 0 && getComputedStyle(one).visibility !== 'hidden';
  });
  const said = (one) => (one.innerText || one.getAttribute('aria-label') || '').trim().toLowerCase();
  const right = words.length ? seen.filter((one) => words.includes(said(one))) : seen;
  return right[last ? right.length - 1 : 0] || null;
}"""


def program() -> str:
    for place in PLACES.get(sys.platform, []):
        if Path(place).is_file():
            return place
    for name in NAMES:
        if shutil.which(name):
            return shutil.which(name)
    raise store.Stop("This needs Google Chrome. The person gets it at https://www.google.com/chrome and then you run this again.")


def home() -> Path:
    return store.private_home() / "browser"


def start(*addresses: str, port: int = 0) -> None:
    home().mkdir(parents=True, exist_ok=True)
    line = [f"--remote-debugging-port={port}"] if port else []
    alone = {"creationflags": 0x00000008 | 0x00000200} if os.name == "nt" else {"start_new_session": True}
    subprocess.Popen([program(), f"--user-data-dir={home()}", "--no-first-run", "--no-default-browser-check", *line, *addresses],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **alone)


def _get(address: str):
    with urllib.request.urlopen(address, timeout=5) as reply:
        return json.loads(reply.read())


def reach() -> str:
    """The address of a window that listens. It stays open between two commands, so it may be there already."""
    given = os.environ.get("OPENRO_BROWSER")
    note = home() / "port.txt"
    for address in [given] if given else [f"http://127.0.0.1:{note.read_text().strip()}"] if note.is_file() else []:
        try:
            _get(f"{address}/json/version")
            return address
        except (OSError, ValueError):
            if given:
                raise store.Stop(f"There is no browser at {given}.") from None
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    start("about:blank", port=port)
    note.write_text(str(port))
    for _ in range(60):
        try:
            _get(f"http://127.0.0.1:{port}/json/version")
            return f"http://127.0.0.1:{port}"
        except (OSError, ValueError):
            time.sleep(0.5)
    note.unlink(missing_ok=True)
    raise store.Stop("The browser window that is open cannot be used. The person closes it, then run this again.")


class Tab:
    def __init__(self, browser: str, page: str = "", known: str = ""):
        """A new tab with that page, or one that was left open, by its name."""
        if not known:
            whole = Wire(_get(f"{browser}/json/version")["webSocketDebuggerUrl"])
            known = whole.ask("Target.createTarget", url="about:blank", background=bool(os.environ.get("OPENRO_BROWSER")))["targetId"]
            whole.close()
        self.name, self.browser, self.notes = known, browser, []
        self.wire = Wire(f"{browser.replace('http', 'ws', 1)}/devtools/page/{known}")
        self.wire.ask("Emulation.setFocusEmulationEnabled", enabled=True)  # it also works while the person looks at something else
        if page:
            self.wire.ask("Page.enable")
            self.wire.ask("Page.navigate", url=page)
            time.sleep(1.5)

    def js(self, code: str, *args):
        """The answer of a function that runs in the page."""
        said = self.wire.ask("Runtime.evaluate", expression=f"({code})({', '.join(json.dumps(arg) for arg in args)})", returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in said:
            return None  # the page was changing just then
        return said["result"].get("value")

    def has(self, css: str, *words: str, last: bool = False) -> bool:
        return bool(self.js(f"(...all) => Boolean(({FIND})(...all))", css, [word.lower() for word in words], last))

    def wait(self, what: str, css: str, *words: str, seconds: float = 30, last: bool = False) -> None:
        end = time.monotonic() + seconds
        while not self.has(css, *words, last=last):
            if time.monotonic() > end:
                raise Lost(what)
            time.sleep(0.4)

    def press(self, what: str, css: str, *words: str, seconds: float = 30, last: bool = False) -> None:
        """A real press in the middle of it. When something lies on top, the page is told directly."""
        self.wait(what, css, *words, seconds=seconds, last=last)
        at = self.js(f"""async (...all) => {{ const one = ({FIND})(...all); if (!one) return null; one.scrollIntoView({{ block: 'center' }});
            await new Promise((go) => setTimeout(go, 250)); const box = one.getBoundingClientRect(); const x = box.x + box.width / 2, y = box.y + box.height / 2;
            let top = document.elementFromPoint(x, y); while (top && top.shadowRoot && top.shadowRoot.elementFromPoint(x, y) && top.shadowRoot.elementFromPoint(x, y) !== top)
              top = top.shadowRoot.elementFromPoint(x, y);
            for (let up = top; up; up = up.parentNode || up.host) if (up === one) return [x, y];
            one.click ? one.click() : one.parentElement.click(); return []; }}""", css, [word.lower() for word in words], last)
        if at is None:
            raise Lost(what)
        for kind in ("mousePressed", "mouseReleased") if at else ():
            self.wire.ask("Input.dispatchMouseEvent", type=kind, x=at[0], y=at[1], button="left", clickCount=1)
        time.sleep(0.6)

    def maybe(self, css: str, *words: str, seconds: float = 1.2, last: bool = False) -> bool:
        """Something that only comes up now and then, such as a hint in the way."""
        try:
            self.press("", css, *words, seconds=seconds, last=last)
            return True
        except Lost:
            return False

    def tick(self, words: str) -> bool:
        """Switch on what stands beside these words. False when there is no such switch."""
        look = """(words, press) => {
          const there = [...document.querySelectorAll('*')].filter((one) => (one.innerText || '').trim().toLowerCase().startsWith(words));
          for (let up = there.pop(), n = 0; up && n < 7; up = up.parentElement, n++) {
            const one = up.querySelector('[role=switch], input[type=checkbox], [role=checkbox]');
            if (!one) continue;
            const on = () => one.checked === true || one.getAttribute('aria-checked') === 'true';
            if (press && !on()) one.click();
            return on() ? 'on' : 'off';
          }
          return ''; }"""
        if self.js(look, words, True) == "":
            return False
        time.sleep(0.8)
        return self.js(look, words, False) == "on"

    def write(self, what: str, css: str, text: str, seconds: float = 30) -> None:
        """Instead of what stood there. A word at a time, so that a #tag is noticed as one."""
        self.press(what, css, seconds=seconds)
        self.js(f"""(...all) => {{ const one = ({FIND})(...all); one.focus(); if (one.select) one.select(); else getSelection().selectAllChildren(one); }}""", css, [], False)
        self.wire.ask("Input.dispatchKeyEvent", type="keyDown", key="Backspace", code="Backspace", windowsVirtualKeyCode=8)
        self.wire.ask("Input.dispatchKeyEvent", type="keyUp", key="Backspace", code="Backspace", windowsVirtualKeyCode=8)
        for count, row in enumerate(text.split("\n")):
            if count:
                for kind in ("keyDown", "keyUp"):
                    self.wire.ask("Input.dispatchKeyEvent", type=kind, key="Enter", code="Enter", windowsVirtualKeyCode=13, **({"text": "\r"} if kind == "keyDown" else {}))
            for word in row.split(" "):
                self.wire.ask("Input.insertText", text=word + " ")
                time.sleep(0.25 if word.startswith("#") else 0.02)
        there = self.js(f"(...all) => {{ const one = ({FIND})(...all); return one.value || one.innerText || ''; }}", css, [], False) or ""
        if "".join(text.split())[:40] not in "".join(there.split()):
            raise Lost(what)

    def give(self, what: str, css: str, file: Path, seconds: float = 30) -> None:
        self.wait(what, css, seconds=seconds)
        said = self.wire.ask("Runtime.evaluate", expression=f"({FIND})({json.dumps(css)}, [], false)")
        self.wire.ask("DOM.setFileInputFiles", files=[str(file)], objectId=said["result"]["objectId"])

    def address(self) -> str:
        return self.js("() => location.href") or ""

    def picture(self, out: Path) -> Path:
        out.parent.mkdir(parents=True, exist_ok=True)
        self.wire.ask("Page.bringToFront")  # Chrome may never draw a tab that another one covers
        out.write_bytes(base64.b64decode(self.wire.ask("Page.captureScreenshot", format="png")["data"]))
        return out

    def close(self) -> None:
        self.wire.close()
        try:
            urllib.request.urlopen(f"{self.browser}/json/close/{self.name}", timeout=5).close()
        except (OSError, urllib.error.URLError):
            pass


class Lost(Exception):
    """Something the page always had is not there: the site was changed."""