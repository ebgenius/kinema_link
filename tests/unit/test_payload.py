"""The manifest, pyproject.toml and uv.lock agree. Checked without Blender or a network.

The bundled wheels are gitignored and a dev checkout never imports them, so nothing else
notices when the zip's payload parts from what the tests ran against.
"""

from __future__ import annotations

import importlib.util
import tomllib
from pathlib import Path

import pytest

from ..conftest import MANIFEST, REPO_ROOT


def _fetch_wheels():
    path = REPO_ROOT / "tools" / "fetch_wheels.py"
    spec = importlib.util.spec_from_file_location("fetch_wheels", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _wheels():
    return [Path(entry).name for entry in MANIFEST.get("wheels", [])]


def test_the_two_versions_agree():
    """The manifest's version ships; pyproject's is the dev one. Bump both."""
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert MANIFEST["version"] == pyproject["project"]["version"]


def test_bundled_versions_match_the_lock():
    fetch = _fetch_wheels()
    locked = fetch.locked_versions()
    apart = {}
    for name in _wheels():
        dist, version = name.split("-")[:2]
        if locked.get(fetch.normalise(dist)) != version:
            apart[dist] = (version, locked.get(fetch.normalise(dist)))
    assert not apart, f"(manifest, lock) versions disagree: {apart}"


def test_every_package_is_in_the_manifest():
    fetch = _fetch_wheels()
    bundled = {fetch.normalise(name.split("-")[0]) for name in _wheels()}
    missing = sorted({fetch.normalise(p) for p in fetch.PACKAGES} - bundled)
    assert not missing, f"in PACKAGES but not in the manifest: {missing}"


def test_every_package_is_locked():
    try:
        _fetch_wheels().pinned_requirements()
    except SystemExit as exc:
        pytest.fail(str(exc))


def test_downloads_are_pinned_to_the_lock():
    """Unpinned, `pip download` takes PyPI's newest and the zip drifts from the tests."""
    fetch = _fetch_wheels()
    locked = fetch.locked_versions()
    expected = [f"{name}=={locked[fetch.normalise(name)]}" for name in fetch.PACKAGES]
    assert fetch.pinned_requirements() == expected


def test_numpy_is_refused(monkeypatch):
    """Blender ships NumPy; a bundled copy would shadow it and fail review."""
    fetch = _fetch_wheels()
    monkeypatch.setattr(fetch, "PACKAGES", ("tabulate", "numpy"))
    with pytest.raises(SystemExit, match="already ships numpy"):
        fetch.pinned_requirements()


def test_a_package_locked_at_two_versions_is_refused(tmp_path, monkeypatch):
    fetch = _fetch_wheels()
    lock = tmp_path / "uv.lock"
    lock.write_text(
        '[[package]]\nname = "tabulate"\nversion = "0.9.0"\n\n'
        '[[package]]\nname = "tabulate"\nversion = "0.10.0"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(fetch, "LOCKFILE", lock)
    with pytest.raises(SystemExit, match="both 0.9.0 and 0.10.0"):
        fetch.locked_versions()
