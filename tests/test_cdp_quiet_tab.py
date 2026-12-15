import importlib.util
from contextlib import contextmanager
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "cdp_quiet_tab.py"


def _load():
    spec = importlib.util.spec_from_file_location("cdp_quiet_tab", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class _FakePage:
    def __init__(self, url: str = "about:blank"):
        self.url = url
        self.gotos: list[str] = []
        self.brought_to_front = False

    def goto(self, url: str, **_kw):
        self.url = url
        self.gotos.append(url)

    def bring_to_front(self):
        self.brought_to_front = True


class _FakeCDPSession:
    def __init__(self, has_ext: bool = False):
        self.calls: list[tuple[str, dict]] = []
        self.has_ext = has_ext
        self.detached = False

    def send(self, method: str, params: dict | None = None):
        payload = params or {}
        self.calls.append((method, payload))
        if method == "Target.getTargets":
            if self.has_ext:
                return {"targetInfos": [{"url": "chrome-extension://cidkebieaphglbppeilpmbkjahmkkaph/background.js"}]}
            return {"targetInfos": []}
        if method == "Extensions.loadUnpacked":
            return {"id": "cidkebieaphglbppeilpmbkjahmkkaph"}
        if method == "Target.createTarget":
            self._last_created_url = payload.get("url", "about:blank")
            return {"targetId": "T-123"}
        return {}

    def detach(self):
        self.detached = True


class _FakeContext:
    def __init__(self, session: _FakeCDPSession):
        self.session = session
        self.new_page_called = False
        self.opened_page: _FakePage | None = None

    @contextmanager
    def expect_page(self, timeout=5000):
        class Holder:
            value = None

        holder = Holder()
        yield holder
        holder.value = _FakePage(getattr(self.session, "_last_created_url", "about:blank"))
        self.opened_page = holder.value

    def new_page(self):
        self.new_page_called = True
        return _FakePage()


class _FakeBrowser:
    def __init__(self, session: _FakeCDPSession, ctx: _FakeContext):
        self.session = session
        self.contexts = [ctx]

    def new_browser_cdp_session(self):
        return self.session


class CdpQuietTabTests(unittest.TestCase):
    def test_open_quiet_page_uses_background_create_target_and_group_marker(self):
        mod = _load()
        sess = _FakeCDPSession(has_ext=True)
        ctx = _FakeContext(sess)
        browser = _FakeBrowser(sess, ctx)

        page = mod.open_quiet_page(browser, ctx, url="https://flow.google.com/project/1", group="Flow Omni", token="flow-1")
        self.assertFalse(ctx.new_page_called)
        self.assertFalse(page.brought_to_front)
        self.assertEqual(page.gotos, ["https://flow.google.com/project/1"])

        create_calls = [p for m, p in sess.calls if m == "Target.createTarget"]
        self.assertEqual(len(create_calls), 1)
        self.assertTrue(create_calls[0]["background"])
        self.assertIn("#ag=flow-1&n=Flow+Omni", create_calls[0]["url"])

    def test_open_quiet_page_falls_back_cleanly_for_mock_context_without_cdp(self):
        mod = _load()

        class MockCtx:
            def __init__(self):
                self.pages = []

            def new_page(self):
                p = _FakePage()
                self.pages.append(p)
                return p

        ctx = MockCtx()
        page = mod.open_quiet_page(None, ctx, url="https://chatgpt.com/images/")
        self.assertEqual(page.gotos, ["https://chatgpt.com/images/"])

    def test_no_focus_stealing_calls_in_cdp_scripts(self):
        for rel in ("scripts/cdp_quiet_tab.py", "scripts/flow_omni_video.py", "scripts/tiktok_machine.py"):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn(".bring_to_front(", src, rel)
            self.assertNotIn('"Page.bringToFront"', src, rel)
            if rel != "scripts/cdp_quiet_tab.py":
                self.assertNotIn("ctx.new_page(", src, rel)
                self.assertIn("open_quiet_page(", src, rel)


if __name__ == "__main__":
    unittest.main()
