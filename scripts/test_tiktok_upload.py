"""tiktok_machine.py: an upload only succeeds when TikTok shows it did, and keyframes cannot hang."""
import contextlib
import importlib.util
import json
import subprocess
import sys
import types
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("tiktok_machine.py")


def load():
    spec = importlib.util.spec_from_file_location("tiktok_machine_upload_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class El:
    def __init__(self, page, label, state):
        self.page, self.label, self.state = page, label, state

    first = property(lambda self: self)
    last = first

    def count(self):
        return int(self.state != "missing")

    def is_enabled(self):
        return self.state == "ready"

    def is_visible(self):
        return self.state != "missing"

    def set_input_files(self, _):
        pass

    def click(self):
        self.page.clicked.append(self.label)


class Page:
    def __init__(self, button="ready", shows="", lands_on=None):
        self.button, self.shows, self.lands_on = button, shows, lands_on
        self.clicked, self.url = [], ""
        self.keyboard = types.SimpleNamespace(press=lambda _: None, type=lambda *a, **k: None)

    def goto(self, url, **_):
        self.url = url

    def wait_for_timeout(self, _):
        if self.lands_on and set(self.clicked) & {"Save draft", "Post"}:
            self.url = self.lands_on

    def evaluate(self, _):
        return ["/@harmony.games.rblx"]

    def locator(self, selector, has_text=None):
        if selector == "button":
            label = has_text if isinstance(has_text, str) else "Post"
            return El(self, label, self.button)
        return El(self, selector, "ready")

    def get_by_text(self, pattern):
        return El(self, "text", "ready" if self.shows and pattern.search(self.shows) else "missing")

    def close(self):
        pass


def upload(monkeypatch, tmp_path, page, mode):
    machine = load()
    api = types.SimpleNamespace(chromium=types.SimpleNamespace(
        connect_over_cdp=lambda *a: types.SimpleNamespace(contexts=[None])))
    module = types.ModuleType("playwright.sync_api")
    module.sync_playwright = lambda: contextlib.nullcontext(api)
    monkeypatch.setitem(sys.modules, "playwright", types.ModuleType("playwright"))
    monkeypatch.setitem(sys.modules, "playwright.sync_api", module)
    monkeypatch.setattr(machine, "open_quiet_page", lambda *a, **k: page)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"video")
    ledger = tmp_path / "ledger.jsonl"
    run = lambda: machine.upload_to_tiktok_studio(
        video_path=video, caption="c", expected_handle="@harmony.games.rblx", mode=mode, armed=mode == "publish",
        ledger_path=ledger)
    return run, ledger


@pytest.mark.parametrize("mode", ["draft", "publish"])
@pytest.mark.parametrize("button", ["missing", "disabled"])
def test_no_button_is_a_failure(monkeypatch, tmp_path, mode, button):
    run, ledger = upload(monkeypatch, tmp_path, Page(button=button), mode)
    with pytest.raises(RuntimeError, match="button"):
        run()
    assert not ledger.exists()


@pytest.mark.parametrize("mode,shows", [("draft", "Uploaded"), ("publish", "Uploaded"), ("publish", "Draft saved")])
def test_a_click_with_nothing_to_show_for_it_is_a_failure(monkeypatch, tmp_path, mode, shows):
    run, ledger = upload(monkeypatch, tmp_path, Page(shows=shows), mode)
    with pytest.raises(RuntimeError, match="did not confirm"):
        run()
    row = json.loads(ledger.read_text())
    assert row["ok"] is False and row["action"] == "unconfirmed"


@pytest.mark.parametrize("mode,page,action", [
    ("draft", Page(shows="Draft saved"), "saved_draft"),
    ("publish", Page(shows="Your video has been published"), "published"),
    ("draft", Page(lands_on="https://www.tiktok.com/tiktokstudio/content"), "saved_draft"),
])
def test_a_visible_success_is_recorded(monkeypatch, tmp_path, mode, page, action):
    run, ledger = upload(monkeypatch, tmp_path, page, mode)
    assert run()["action"] == action
    assert json.loads(ledger.read_text())["ok"] is True


def test_a_stuck_keyframe_render_times_out(monkeypatch, tmp_path):
    machine = load()
    monkeypatch.setattr(machine, "validate_game_grounding", lambda manifest: None)
    batch = tmp_path / "batch.json"
    batch.write_text(json.dumps({"hero_ref": "h.png", "enemy_ref": "e.png",
                                 "posts": [{"id": "p", "keyframes": [{"id": "k", "file": "k.png", "prompt": "x"}]}]}))
    seen = {}

    def stuck(cmd, **kw):
        seen.update(kw)
        raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))

    monkeypatch.setattr(machine.subprocess, "run", stuck)
    with pytest.raises(RuntimeError, match="k.png"):
        machine.render_keyframes(batch_path=batch, chatgpt_cli=tmp_path / "cli")
    assert seen["timeout"] > 420  # longer than the image tool's own wait


def test_upload_dismisses_discard_and_waits_for_enabled_draft(monkeypatch, tmp_path):
    class DelayedPage(Page):
        def __init__(self):
            super().__init__(button="disabled", shows="Draft saved")
            self.checks = 0
            self.discard_clicks = 0

        def get_by_role(self, role, name=None):
            page = self
            class DiscardBtn:
                def __init__(self):
                    self.first = self
                def count(self):
                    return 1
                def is_visible(self):
                    return page.discard_clicks == 0
                def click(self):
                    page.discard_clicks += 1
            return DiscardBtn()

        def locator(self, selector, has_text=None):
            if selector == "button" and has_text == "Save draft":
                page = self
                class DraftBtn(El):
                    def is_enabled(self):
                        page.checks += 1
                        if page.checks >= 3:
                            page.button = "ready"
                        return page.button == "ready"
                return DraftBtn(self, "Save draft", self.button)
            return super().locator(selector, has_text=has_text)

    pg = DelayedPage()
    run, ledger = upload(monkeypatch, tmp_path, pg, "draft")
    rec = run()
    assert rec["ok"] is True
    assert pg.discard_clicks == 1
    assert pg.checks >= 3
    assert ledger.is_file()
