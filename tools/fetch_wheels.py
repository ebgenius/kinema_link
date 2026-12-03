"""Download the bundled wheels, at the versions uv.lock pins, and list them in the manifest.

Blender extensions may not install anything at runtime: no pip, no downloads. A Python
dependency ships inside the extension zip as an unmodified wheel from PyPI, listed under
``wheels`` in ``blender_manifest.toml``, and Blender unpacks it into the extension's own
``site-packages`` at install time. This script produces that payload.

    uv run python tools/fetch_wheels.py           # all platforms
    uv run python tools/fetch_wheels.py --clean   # start from an empty wheels/ folder

Rules it follows, each learned the hard way:

1. **Versions come from uv.lock.** Every package is downloaded as ``name==<locked
   version>``, so the zip holds exactly what the dev venv and the tests ran against.
   Unpinned, ``pip download`` takes PyPI's newest, and the payload drifts from the lock
   with nothing to say so. To move a package: ``uv lock --upgrade-package <name>``, then
   fetch again.
2. **An explicit list, with ``--no-deps``.** Every package, including dependencies of
   dependencies, is named in ``PACKAGES``. Resolving automatically drags in optional extras
   the extension never imports.
3. **Never bundle what Blender ships.** NumPy, requests and a few others are in Blender's
   own Python. A second copy can shadow Blender's, and extensions.blender.org rejects it.
4. **Wheels for Python 3.13, per platform.** A pure-Python wheel (``py3-none-any``) serves every
   platform. A compiled one needs a wheel per platform, a ``platforms`` list in the
   manifest, and a split build (``tools/dev.py build`` does that automatically).
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
LOCKFILE = REPO_ROOT / "uv.lock"


def _addon_dir() -> Path:
    """The extension package: the one folder under src/ with a manifest."""
    found = sorted(REPO_ROOT.glob("src/*/blender_manifest.toml"))
    if len(found) != 1:
        raise SystemExit(f"expected one src/*/blender_manifest.toml, found {len(found)}")
    return found[0].parent


ADDON_DIR = _addon_dir()
WHEEL_DIR = ADDON_DIR / "wheels"
MANIFEST = ADDON_DIR / "blender_manifest.toml"

#: Every bundled package, by PyPI name. Add a dependency here *and* to pyproject.toml.
PACKAGES: tuple[str, ...] = (
    "eclipse-zenoh",
)

#: In Blender's own Python already. Never bundle these.
HOST_PROVIDED = (
    "numpy", "requests", "certifi", "idna", "charset-normalizer", "urllib3",
    "packaging", "setuptools", "docutils",
)

PYTHON_VERSION = "3.13"
ABIS = ("cp313", "abi3")

#: Blender platform -> pip --platform tags, most specific first. Linux manylinux tags match
#: literally, so every glibc minor up to Blender's baseline (2.28) is named.
PLATFORM_TAGS: dict[str, tuple[str, ...]] = {
    "windows-x64": ("win_amd64",),
    "linux-x64": (
        *(f"manylinux_2_{minor}_x86_64" for minor in range(28, 16, -1)),
        "manylinux2014_x86_64",
    ),
    "macos-arm64": tuple(f"macosx_{major}_0_arm64" for major in range(15, 10, -1)),
}


def normalise(name: str) -> str:
    """A distribution name the way PEP 503 compares them: typing_extensions == typing-extensions."""
    return re.sub(r"[-_.]+", "-", name).lower()


def locked_versions() -> dict[str, str]:
    """Normalised package name -> the version uv.lock pins.

    A lock can hold one package at several versions, split by environment markers. The
    payload allows one version per package, so that is refused for anything bundled.
    """
    lock = tomllib.loads(LOCKFILE.read_text(encoding="utf-8"))
    bundled = {normalise(name) for name in PACKAGES}
    locked: dict[str, str] = {}
    for package in lock.get("package", []):
        if "version" not in package:
            continue
        name, version = normalise(package["name"]), package["version"]
        if name in bundled and locked.get(name, version) != version:
            raise SystemExit(
                f"fetch_wheels: uv.lock holds {package['name']} at both {locked[name]} "
                f"and {version}; a bundled package needs one version"
            )
        locked[name] = version
    return locked


def pinned_requirements() -> list[str]:
    """``PACKAGES`` as ``name==version`` at the locked versions. Refuses the unbundleable."""
    host = {normalise(name) for name in HOST_PROVIDED}
    clash = [name for name in PACKAGES if normalise(name) in host]
    if clash:
        raise SystemExit(f"fetch_wheels: Blender already ships {', '.join(clash)}; don't bundle it")
    locked = locked_versions()
    missing = [name for name in PACKAGES if normalise(name) not in locked]
    if missing:
        raise SystemExit(
            f"fetch_wheels: not in uv.lock, so never tested: {', '.join(missing)}. "
            "Add them to pyproject.toml's dependencies and run `uv lock`."
        )
    return [f"{name}=={locked[normalise(name)]}" for name in PACKAGES]


def download(platform: str, requirements: list[str]) -> None:
    command = [
        sys.executable, "-m", "pip", "download", "--quiet",
        "--only-binary=:all:", "--no-deps",
        "--python-version", PYTHON_VERSION, "--implementation", "cp",
        *(arg for abi in ABIS for arg in ("--abi", abi)),
        "-d", str(WHEEL_DIR),
    ]
    for tag in PLATFORM_TAGS[platform]:
        command += ["--platform", tag]
    print(f"  {platform}: {', '.join(requirements)}")
    result = subprocess.run(command + requirements, capture_output=True, text=True)
    if result.returncode != 0:
        if "No module named pip" in result.stderr:
            raise SystemExit("fetch_wheels: no pip in this venv; run `uv sync` first")
        raise SystemExit(f"fetch_wheels: pip download failed:\n{result.stderr.strip()}")


def check_one_version_each(names: list[str]) -> None:
    """Fail if the wheels folder holds one package at two versions."""
    versions: dict[str, set[str]] = {}
    for name in names:
        dist, version = name.split("-")[:2]
        versions.setdefault(normalise(dist), set()).add(version)
    skewed = {dist: sorted(found) for dist, found in versions.items() if len(found) > 1}
    if skewed:
        raise SystemExit(f"fetch_wheels: several versions of one package: {skewed}. Use --clean.")


def write_manifest(names: list[str]) -> None:
    entries = "".join(f'  "./wheels/{name}",\n' for name in sorted(names))
    text = MANIFEST.read_text(encoding="utf-8")
    new, count = re.subn(r"wheels = \[[^\]]*\]", f"wheels = [\n{entries}]", text, count=1)
    if count != 1:
        raise SystemExit("fetch_wheels: no `wheels = [...]` list in the manifest")
    MANIFEST.write_text(new, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--clean", action="store_true", help="empty wheels/ first")
    args = parser.parse_args()

    requirements = pinned_requirements()
    if args.clean:
        shutil.rmtree(WHEEL_DIR, ignore_errors=True)
    WHEEL_DIR.mkdir(parents=True, exist_ok=True)
    for platform in PLATFORM_TAGS:
        download(platform, requirements)

    names = sorted(wheel.name for wheel in WHEEL_DIR.glob("*.whl"))
    check_one_version_each(names)
    write_manifest(names)
    size = sum(wheel.stat().st_size for wheel in WHEEL_DIR.glob("*.whl")) / 1e6
    print(f"{len(names)} wheel(s), {size:.1f} MB, listed in {MANIFEST.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
