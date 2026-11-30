"""Run pytest inside Blender. Called by ``tools/dev.py test``.

Blender always exits with status 0, so pytest's result is passed on through sys.exit().
Everything after a bare ``--`` on Blender's command line goes to pytest.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

extra = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
sys.exit(pytest.main(["-q", "-p", "no:cacheprovider", *(extra or [str(REPO_ROOT / "tests")])]))
