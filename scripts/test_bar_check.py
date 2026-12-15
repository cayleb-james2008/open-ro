import importlib.util
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "_tests_bar_check_impl",
    Path(__file__).resolve().parents[1] / "tests" / "test_bar_check.py",
)
_MOD = importlib.util.module_from_spec(_SPEC)
assert _SPEC and _SPEC.loader
_SPEC.loader.exec_module(_MOD)
BarCheckV2Tests = _MOD.BarCheckV2Tests
