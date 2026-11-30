"""Shared test setup.

Two kinds of test:

* ``tests/unit``: plain Python, no Blender. ``uv run pytest``.
* ``tests/integration``: need the real ``bpy``, so they run inside Blender through
  ``uv run python tools/dev.py test``. Outside Blender they are skipped.

Inside Blender the extension is imported by the name Blender gives it,
``bl_ext.user_default.<id>``, because that is the only way it ever runs.
"""

from __future__ import annotations

import importlib
import sys
import tomllib
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
ADDON_DIR = next(REPO_ROOT.glob("src/*/blender_manifest.toml")).parent
MANIFEST = tomllib.loads((ADDON_DIR / "blender_manifest.toml").read_text(encoding="utf-8"))
EXTENSION_MODULE = f"bl_ext.user_default.{MANIFEST['id']}"

try:
    import bpy  # noqa: F401

    HAVE_BPY = True
except ImportError:
    HAVE_BPY = False

requires_bpy = pytest.mark.skipif(not HAVE_BPY, reason="needs Blender's bpy")

#: Outside Blender, the package's ``__init__`` cannot run (it imports bpy). A stand-in
#: package pointing at the same folder lets bpy-free submodules import normally.
OFFLINE_PACKAGE = "extension_offline"
if not HAVE_BPY and OFFLINE_PACKAGE not in sys.modules:
    package = types.ModuleType(OFFLINE_PACKAGE)
    package.__path__ = [str(ADDON_DIR)]
    sys.modules[OFFLINE_PACKAGE] = package


def load(submodule: str):
    """Import a submodule of the extension, inside Blender or out."""
    root = EXTENSION_MODULE if HAVE_BPY else OFFLINE_PACKAGE
    return importlib.import_module(f"{root}.{submodule}")


@pytest.fixture(scope="session")
def addon():
    """The enabled extension, as Blender loaded it."""
    if not HAVE_BPY:
        pytest.skip("needs Blender")
    import addon_utils

    addon_utils.enable(EXTENSION_MODULE, default_set=True, persistent=True)
    if not addon_utils.check(EXTENSION_MODULE)[1]:
        pytest.fail(f"could not enable {EXTENSION_MODULE}; run `tools/dev.py link` first")
    return importlib.import_module(EXTENSION_MODULE)


@pytest.fixture
def clean_scene(addon):
    """An empty scene before and after the test."""
    import bpy

    def purge() -> None:
        for collection in (bpy.data.objects, bpy.data.meshes, bpy.data.node_groups, bpy.data.texts):
            for block in list(collection):
                collection.remove(block)

    purge()
    yield bpy.context.scene
    purge()
