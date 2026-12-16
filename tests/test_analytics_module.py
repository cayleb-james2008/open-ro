"""The shared Luau analytics module passes its own checks."""
import shutil
import subprocess
from pathlib import Path

import pytest

MODULE = Path(__file__).resolve().parents[1] / "playbook/modules/analytics"


def test_analytics_module():
    if not shutil.which("lune"):
        pytest.skip("lune is not installed")
    out = subprocess.run(["lune", "run", "test_analytics.luau"], cwd=MODULE, capture_output=True, text=True,
                         timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "PASS analytics" in out.stdout
