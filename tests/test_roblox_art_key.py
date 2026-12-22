"""roblox_art_key.py against a stand-in key page and key check: what it asks for, and what it refuses to keep."""
import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import roblox_art_key as maker  # noqa: E402

SECRET = "k" * 48
EXACT = [{"name": "universe.analytics", "operations": ["read"], "universeIds": ["5"]},
         {"name": "universe.thumbnail", "operations": ["read"], "universeIds": ["5"]},
         {"name": "ad.campaign", "operations": ["read"]}]


class El:
    def __init__(self, page, what):
        self.page, self.what = page, what

    first = property(lambda self: self)

    def wait_for(self, **_):
        pass

    def fill(self, text):
        self.page.typed = text

    def click(self, **_):
        self.page.clicked.append(self.what)

    def count(self):
        return 0


class Page:
    def __init__(self):
        self.url, self.typed, self.clicked = "", "", []

    def goto(self, url, **_):
        self.url = url

    def locator(self, what):
        return El(self, what)

    def get_by_role(self, _, name=None):
        return El(self, name.pattern)

    def get_by_text(self, what):
        return El(self, what.pattern)

    def wait_for_timeout(self, _):
        pass


@pytest.fixture
def page(monkeypatch):
    monkeypatch.setattr(maker.hub, "detect_blocker", lambda page: None)
    monkeypatch.setattr(maker.hub, "extract_generated_api_key", lambda page: SECRET)
    return Page()


def test_it_asks_for_read_only_on_this_one_game(page, tmp_path, monkeypatch):
    monkeypatch.setattr(maker, "granted", lambda secret: EXACT)
    maker.make(page, tmp_path / "analytics_key_g", 5, maker.READ)
    query = page.url.split("?", 1)[1]
    assert "universe.analytics%3A5%3Aread" in query and "universe.thumbnail%3A5%3Aread" in query
    assert "ad.campaign%3A%3Aread" in query and "write" not in query
    saved = tmp_path / "analytics_key_g"
    assert saved.read_text() == SECRET and stat.S_IMODE(saved.stat().st_mode) == 0o600


def test_the_launch_key_writes_thumbnails_and_nothing_else(page, tmp_path, monkeypatch):
    scopes = [{"name": "universe.thumbnail", "operations": ["read", "write"], "universeIds": ["5"]}]
    monkeypatch.setattr(maker, "granted", lambda secret: scopes)
    maker.make(page, tmp_path / "thumbnail_key_g", 5, maker.WRITE)
    assert "universe.thumbnail%3A5%3Aread%2Cwrite" in page.url and "analytics" not in page.url


@pytest.mark.parametrize("wrong", [
    EXACT + [{"name": "universe", "operations": ["write"], "universeIds": ["5"]}],
    [dict(EXACT[0], universeIds=["*"]), *EXACT[1:]],
    EXACT[:2],
])
def test_a_key_that_is_not_exactly_that_is_not_kept(page, tmp_path, monkeypatch, wrong):
    monkeypatch.setattr(maker, "granted", lambda secret: wrong)
    with pytest.raises(RuntimeError, match="delete it"):
        maker.make(page, tmp_path / "k", 5, maker.READ)
    assert not (tmp_path / "k").exists()


def test_a_key_that_cannot_be_checked_is_not_kept_and_is_named(page, tmp_path, monkeypatch):
    def unreachable(secret):
        raise OSError("network down")

    monkeypatch.setattr(maker, "granted", unreachable)
    with pytest.raises(RuntimeError, match="delete it: openro-k"):
        maker.make(page, tmp_path / "k", 5, maker.READ)
    assert not (tmp_path / "k").exists()


def test_an_existing_key_file_is_left_alone(page, tmp_path):
    (tmp_path / "k").write_text("old")
    with pytest.raises(RuntimeError, match="already exists"):
        maker.make(page, tmp_path / "k", 5, maker.READ)
    assert (tmp_path / "k").read_text() == "old" and not page.url


def test_nothing_is_saved_when_roblox_wants_a_person(page, tmp_path, monkeypatch):
    monkeypatch.setattr(maker.hub, "detect_blocker", lambda page: {"message": "sign in"})
    with pytest.raises(RuntimeError, match="sign in"):
        maker.make(page, tmp_path / "k", 5, maker.READ)
    assert not (tmp_path / "k").exists() and not page.clicked
