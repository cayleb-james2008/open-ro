"""Flow frame slots: a key image must land in the Start/End slot itself, or nothing is generated."""
from contextlib import contextmanager
from pathlib import Path
import importlib.util
import sys

import pytest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("flow_omni_video", HERE / "flow_omni_video.py")
flow = importlib.util.module_from_spec(spec)
sys.modules["flow_omni_video"] = flow
spec.loader.exec_module(flow)


class _Loc:
    def __init__(self, page, text):
        self.page, self.text = page, text

    def count(self):
        return self.page.counts.get(self.text, 0)

    @property
    def first(self):
        return self

    @property
    def last(self):
        return self

    def click(self):
        self.page.clicks.append(self.text)
        if self.text == "slot":
            self.page.counts["Upload media"] = 1  # the slot opens its picker
        elif self.text == "card":
            self.page.counts["Upload media"] = 0  # picking a card closes it

    def or_(self, other):
        return self

    def locator(self, sel, **kw):
        return _Loc(self.page, "card" if "asset-item" in sel else sel)

    def is_visible(self):
        return True

    def is_enabled(self):
        return True


class _Chooser:
    def __init__(self, page):
        self.page = page

    def set_files(self, path):
        self.page.uploads.append(path)


class _Page:
    def __init__(self, fills_slot: bool, card_exists: bool = False, rect_none_first: int = 0, thumb_after: int = 0):
        self.fills_slot, self.clicks, self.uploads = fills_slot, [], []
        self.thumb_after, self.thumb_looks, self.waited = thumb_after, 0, 0
        self.rect_none_first, self._rect_calls = rect_none_first, 0
        self.counts = {"card": 1 if card_exists else 0}
        self.keyboard = self
        self.screens = []

    def press(self, key):
        self.clicks.append(f"press:{key}")

    def wait_for_timeout(self, ms):
        self.waited += ms

    def evaluate(self, js, arg=None):
        if js == flow._SLOT_RECT_JS:
            self._rect_calls += 1
            return None if self._rect_calls <= self.rect_none_first else {"x": 10, "y": 10, "w": 80, "h": 45}
        if js == flow._IMG_IN_RECT_JS:
            self.thumb_looks += 1  # a slow page draws the thumbnail only after a few looks
            return self.fills_slot and self.thumb_looks > self.thumb_after
        return ""

    def locator(self, sel, has_text=None, **kw):
        if has_text is not None:
            return _Loc(self, has_text if isinstance(has_text, str) else "slot")
        return _Loc(self, "card" if "asset-item" in sel else sel)

    @contextmanager
    def expect_file_chooser(self, timeout=0):
        class V:
            pass
        v = V()
        v.value = _Chooser(self)
        yield v

    def screenshot(self, path, clip):
        self.screens.append(path)


@pytest.fixture
def key(tmp_path):
    p = tmp_path / "rest.png"
    p.write_bytes(b"png")
    return p


def test_slot_that_never_fills_stops_after_two_tries(monkeypatch, key):
    monkeypatch.setattr(flow, "_wait_upload_idle", lambda page, timeout_s=60: None)
    monkeypatch.setattr(flow, "_dismiss_overlays", lambda page: None)
    page = _Page(fills_slot=False)
    with pytest.raises(flow.SlotNotFilled):
        flow._attach_frame_slot(page, "Start", key)
    assert page.clicks.count("slot") == 2  # two tries, then stop
    assert "Add to prompt" not in page.clicks  # that path adds an ingredient, not the frame


def test_filled_slot_passes_and_reuses_an_uploaded_card(monkeypatch, key, tmp_path):
    monkeypatch.setattr(flow, "_wait_upload_idle", lambda page, timeout_s=60: None)
    monkeypatch.setattr(flow, "_dismiss_overlays", lambda page: None)
    page = _Page(fills_slot=True, card_exists=True)
    flow._attach_frame_slot(page, "Start", key, evidence=tmp_path / "clip_start_slot.png")
    assert page.uploads == []  # already in the library: picked, not uploaded again
    assert page.screens == [str(tmp_path / "clip_start_slot.png")]


def test_cli_reports_unfilled_slot_with_exit_4(monkeypatch, key, tmp_path, capsys):
    def boom(**kw):
        raise flow.SlotNotFilled("did not land")
    monkeypatch.setattr(flow, "generate_flow_clip", boom)
    rc = flow.main(["walk", "-o", str(tmp_path / "c.mp4"), "--start-image", str(key)])
    assert rc == 4
    assert '"generated": false' in capsys.readouterr().out


def test_dismiss_overlays_leaves_the_frame_picker_open():
    page = _Page(fills_slot=False)
    page.counts["Select a frame image"] = 1
    page.counts[".cdk-overlay-backdrop-showing"] = 1
    flow._dismiss_overlays(page)
    assert page.clicks == []  # picker is a cdk overlay too: closing it here strand the upload click


def test_slot_that_appears_after_a_delay_still_fills(monkeypatch, key):
    monkeypatch.setattr(flow, "_wait_upload_idle", lambda page, timeout_s=60: None)
    monkeypatch.setattr(flow, "_dismiss_overlays", lambda page: None)
    page = _Page(fills_slot=True, card_exists=True, rect_none_first=3)
    flow._attach_frame_slot(page, "Start", key)  # composer rebuilds Start/End after a mode switch


def test_slot_that_never_appears_stops_without_clicking(monkeypatch, key):
    monkeypatch.setattr(flow, "_wait_upload_idle", lambda page, timeout_s=60: None)
    monkeypatch.setattr(flow, "_dismiss_overlays", lambda page: None)
    page = _Page(fills_slot=False, rect_none_first=9999)
    with pytest.raises(flow.SlotNotFilled):
        flow._attach_frame_slot(page, "Start", key)
    assert page.clicks.count("slot") == 0


def test_slow_thumbnail_is_waited_for_not_uploaded_again(monkeypatch, key):
    """Flow can take a few seconds to draw the slot thumbnail. That is one try that passes,
    not a failed try that uploads the key a second time."""
    monkeypatch.setattr(flow, "_wait_upload_idle", lambda page, timeout_s=60: None)
    monkeypatch.setattr(flow, "_dismiss_overlays", lambda page: None)
    page = _Page(fills_slot=True, card_exists=True, thumb_after=20)  # about 3 s of polling
    flow._attach_frame_slot(page, "Start", key)
    assert page.clicks.count("slot") == 1
    assert page.uploads == []


def test_fast_page_does_not_sit_through_fixed_pauses(monkeypatch, key):
    monkeypatch.setattr(flow, "_wait_upload_idle", lambda page, timeout_s=60: None)
    monkeypatch.setattr(flow, "_dismiss_overlays", lambda page: None)
    page = _Page(fills_slot=True, card_exists=True)
    flow._attach_frame_slot(page, "Start", key)
    assert page.waited == 0  # everything was ready on the first look


def test_poll_expired_uses_wall_clock():
    assert not flow._poll_expired(100.0, 600, now=699.0)
    assert flow._poll_expired(100.0, 600, now=700.0)


def test_ensure_all_media_view_clicks_sidebar_when_no_grid_tiles():
    page = _Page(fills_slot=False)
    page.counts["All media"] = 1
    assert flow._ensure_all_media_view(page) is True
    assert "All media" in page.clicks
