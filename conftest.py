"""Rules for every test run.

Tests run on the same machine as live Studio playtests. On 2026-12-15 a test of persona_playtest's "stop"
sent a real window close to the Studio on :99 and killed a running player panel, so no test may open a real
X display or reach the real flatpak (tests of the Studio seat bring their own stand-ins).
"""
import os
import sys
import tempfile

import pytest

# Releases made on this machine must not change what a test sees. Set before any module reads it, and inherited by
# every command a test starts.
os.environ["GAME_RUN_HOME"] = tempfile.mkdtemp(prefix="openro-test-runs-")


@pytest.fixture(autouse=True)
def _no_real_studio_screen(monkeypatch):
    try:
        from Xlib import display
    except ImportError:
        return

    def refuse(*args, **kwargs):
        raise OSError("tests may not open a real X display")

    monkeypatch.setattr(display, "Display", refuse)


@pytest.fixture(autouse=True)
def _no_real_sober_processes(monkeypatch, tmp_path_factory):
    """The rig looks for the owner's Roblox in /proc and its logs: a test must not see what he is really running."""
    owner = sys.modules.get("sober_owner")
    if owner:
        monkeypatch.setattr(owner, "PROC", tmp_path_factory.mktemp("no-proc"))
        monkeypatch.setattr(owner, "LOGS", tmp_path_factory.mktemp("no-sober-logs"))


@pytest.fixture(autouse=True, scope="session")
def _no_real_flatpak(tmp_path_factory):
    stand_in = tmp_path_factory.mktemp("no-flatpak")
    (stand_in / "flatpak").write_text("#!/bin/sh\nexit 0\n")
    (stand_in / "flatpak").chmod(0o755)
    before = os.environ["PATH"]
    os.environ["PATH"] = f"{stand_in}{os.pathsep}{before}"
    yield
    os.environ["PATH"] = before
