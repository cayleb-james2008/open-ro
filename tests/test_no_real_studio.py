"""The suite runs beside live playtests, so it may never reach the real Studio screen or close its windows."""
import pytest


def test_tests_cannot_open_the_real_studio_screen():
    display = pytest.importorskip("Xlib.display")
    with pytest.raises(OSError, match="tests may not open a real X display"):
        display.Display(":99")
