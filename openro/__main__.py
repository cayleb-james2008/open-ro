"""Started by ro (Mac, Linux) and ro.cmd (Windows)."""

import sys
from pathlib import Path

if sys.version_info < (3, 9):
    sys.exit("Open-Ro needs Python 3.9 or newer. This is %d.%d. Get it from https://www.python.org/downloads/"
             % sys.version_info[:2])

# Python puts this folder first when it runs one. Its parent belongs there, so "openro" is the package.
sys.path[0] = str(Path(__file__).resolve().parents[1])

from openro.cli import main  # noqa: E402

sys.exit(main())
