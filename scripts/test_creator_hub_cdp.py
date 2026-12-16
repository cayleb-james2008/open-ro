"""creator_hub_cdp.py against a fake Creator Hub: quiet tabs, and keys limited to one experience."""
import contextlib
import importlib.util
import shutil
import sys
import types
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "src" / "creator_hub_cdp.py"
SECRET = "k" * 48


def load(path=SCRIPT):
    spec = importlib.util.spec_from_file_location("creator_hub_cdp_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class El:
    def __init__(self, page, what, found=True):
        self.page, self.what, self.found = page, what, found

    first = property(lambda self: self)

    def nth(self, _):
        return self

    def count(self):
        return int(self.found)

    def is_visible(self):
        return self.found

    is_enabled = is_visible

    def is_checked(self):
        return self.what == "restrict" and self.page.restricted

    def wait_for(self, **_):
        if not self.found:
            raise TimeoutError(f"no {self.what}")

    def scroll_into_view_if_needed(self, **_):
        pass

    def inner_text(self):
        return self.page.query

    def fill(self, text):
        self.page.query = text

    def type(self, text, **_):
        self.page.query = text

    def evaluate(self, _):
        self.click()

    def filter(self, **_):
        return El(self.page, "dialog", self.page.warning)

    def locator(self, _):
        return El(self.page, "acknowledge")

    def get_by_text(self, _):
        return El(self.page, "acknowledge")

    def get_by_role(self, role, name=None, **_):
        return self.page.get_by_role(role, name=name)

    def check(self, **_):
        self.click()

    def click(self, **_):
        page = self.page
        page.clicks.append(self.what)
        if self.what == "Add API System":
            page.systems.append(page.query)
        elif self.what == "Continue":
            page.restricted = True
        elif self.what == "experience":
            page.chosen.append(page.query)
        elif self.what == "Save & Generate Key":
            if page.always_warn or not (page.restricted and page.chosen):
                page.warning = True
            else:
                page.generated = True
        elif self.what == "acknowledge":
            page.acknowledged = True
        elif self.what == "Save & Generate Key in dialog":
            page.generated = True


class Hub:
    """Creator Hub's key form, and the warning it shows before making an unrestricted key."""

    def __init__(self, experiences=("My Game",), offers_restriction=True, always_warn=False):
        self.experiences, self.offers_restriction, self.always_warn = experiences, offers_restriction, always_warn
        self.url, self.query = "https://create.roblox.com/dashboard/credentials", ""
        self.systems, self.chosen, self.clicks = [], [], []
        self.restricted = self.warning = self.generated = self.acknowledged = self.closed = False
        self.keyboard = types.SimpleNamespace(press=lambda _: None)

    def goto(self, url, **_):
        self.url = url

    def wait_for_timeout(self, _):
        pass

    def close(self):
        self.closed = True

    def evaluate(self, script, *args):
        if "bodyText" in script:
            return {"bodyText": "", "iframes": [], "hasLoginInput": False, "hasOtpInput": False}
        if "Select Operations to Add" in script:
            return [f"ops{i}" for i in range(len(self.systems))]
        if "wantedGroups" in script:
            return 0
        if "vals" in script:
            return [SECRET] if self.generated else []
        return []

    def locator(self, selector):
        if "restrict-to-specific-universes" in selector:
            return El(self, "restrict", self.offers_restriction and bool(self.systems))
        if "Search for an experience" in selector:
            return El(self, "experience search", self.restricted)
        if "restrict-ips" in selector or "ip-address" in selector:
            return El(self, "ip", False)
        return El(self, selector)

    def get_by_role(self, role, name=None, exact=False):
        if role == "option":
            self.query = name
            return El(self, "experience", name in self.experiences)
        label = name if isinstance(name, str) else next(
            (b for b in ("Create API Key", "Add API System", "Save & Generate Key", "Add IP") if name.search(b)), "")
        return El(self, label)

    def get_by_text(self, pattern):
        return El(self, "warning text", self.warning and bool(pattern.search("Unrestricted Experience Access")))


def provision(hub_page, tmp_path, experience="My Game", scopes=("asset:write", "universe-places:write")):
    out = tmp_path / "key"
    out.write_text("")
    result = load().provision_api_key(hub_page, str(out), "OpenRO", "d", "0.0.0.0/0", list(scopes), experience)
    return result, out.read_text()


def test_the_key_is_limited_to_the_named_experience(tmp_path):
    page = Hub()
    result, key = provision(page, tmp_path)
    assert result["ok"] and key == SECRET
    assert page.restricted and page.chosen == ["My Game"] and not page.acknowledged


@pytest.mark.parametrize("page,experience", [
    (Hub(), None),
    (Hub(), "  "),
    (Hub(experiences=("Another Game",)), "My Game"),
    (Hub(offers_restriction=False), "My Game"),
    (Hub(always_warn=True), "My Game"),
])
def test_no_key_without_the_restriction(tmp_path, page, experience):
    result, key = provision(page, tmp_path, experience)
    assert not result["ok"] and result["status"] == "error" and result["error"]
    assert key == "" and not page.generated and not page.acknowledged
    if not page.always_warn:
        assert "Save & Generate Key" not in page.clicks


class Browser:
    """A CDP browser whose only way to a new tab is a background target."""

    version = "test"

    def __init__(self, page):
        self.page, self.sent = page, []
        self.contexts = [self]

    def new_page(self):
        raise AssertionError("new_page takes the owner's focus")

    @contextlib.contextmanager
    def expect_page(self, **_):
        yield types.SimpleNamespace(value=self.page)

    def new_browser_cdp_session(self):
        def send(method, params=None):
            self.sent.append((method, params))
            return {"targetInfos": []}
        return types.SimpleNamespace(send=send, detach=lambda: None)

    def created(self):
        return [p for m, p in self.sent if m == "Target.createTarget"]


def fake_playwright(monkeypatch, browser):
    api = types.SimpleNamespace(chromium=types.SimpleNamespace(connect_over_cdp=lambda *a, **k: browser))
    module = types.ModuleType("playwright.sync_api")
    module.sync_playwright = lambda: contextlib.nullcontext(api)
    monkeypatch.setitem(sys.modules, "playwright", types.ModuleType("playwright"))
    monkeypatch.setitem(sys.modules, "playwright.sync_api", module)


def signed_in(hub, monkeypatch, experiences):
    monkeypatch.setattr(hub, "detect_blocker", lambda page: None)
    monkeypatch.setattr(hub, "fetch_authenticated_user", lambda page: {"id": "1", "name": "n", "displayName": "n"})
    monkeypatch.setattr(hub, "fetch_experiences", lambda page, user: experiences)
    monkeypatch.setattr(hub, "resolve_root_place_id", lambda page, uid: "2")


@pytest.mark.parametrize("action", ["status", "setup", "configure"])
def test_every_action_uses_a_quiet_tab_and_closes_it(monkeypatch, action):
    hub, page = load(), Hub()
    browser = Browser(page)
    fake_playwright(monkeypatch, browser)
    signed_in(hub, monkeypatch, [])
    url = "http://127.0.0.1:9222"
    if action == "status":
        hub.run_status(url, check_login=True)
    elif action == "setup":
        hub.run_setup(url, None, {"need_key": False})
    else:
        hub.run_configure(url, {"universeId": "5", "check_questionnaire": False})
    assert [c["background"] for c in browser.created()] == [True]
    assert "Open-Ro" in browser.created()[0]["url"] and page.closed


def test_copied_alone_it_still_opens_a_background_target(tmp_path):
    """The Rust app writes only this one file into its data folder."""
    copied = tmp_path / "creator_hub_cdp.py"
    shutil.copy(SCRIPT, copied)
    hub, page = load(copied), Hub()
    browser = Browser(page)
    assert hub.open_agent_page(browser, browser) is page
    assert [c["background"] for c in browser.created()] == [True]


@pytest.mark.parametrize("spec,experiences,expected", [
    ({"experience_name": "My Game"}, [{"universeId": "7", "name": "My Game"}], "My Game"),
    ({"experience_name": "My Game"}, [{"universeId": "7", "name": "Untitled Experience"}], "Untitled Experience"),
    ({"experience_name": "My Game"}, [{"universeId": "7", "name": "Someone's Other Game"}], None),
    ({}, [{"universeId": "7", "name": "Some Game"}], None),
    ({"existing_universe_id": "7", "experience_name": "folder name"}, [{"universeId": "7", "name": "Real Name"}],
     "Real Name"),
    ({"existing_universe_id": "8", "experience_name": "folder name"}, [], None),
])
def test_setup_makes_a_key_only_for_the_experience_that_was_named(monkeypatch, tmp_path, spec, experiences, expected):
    hub = load()
    fake_playwright(monkeypatch, Browser(Hub()))
    signed_in(hub, monkeypatch, experiences)
    monkeypatch.setattr(hub, "fetch_json_in_page", lambda page, url: None)
    asked = []
    monkeypatch.setattr(hub, "provision_api_key",
                        lambda page, **kw: asked.append(kw["exp_name"]) or {"ok": True, "key_written": True})
    result = hub.run_setup("http://127.0.0.1:9222", str(tmp_path / "key"), dict(spec))
    if expected:
        assert result["ok"] and asked == [expected]
    else:
        assert not result["ok"] and result["error"] and asked == []
