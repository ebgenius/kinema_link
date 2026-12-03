"""Developer commands. Run them through uv, from the repository root:

    uv run python tools/dev.py link       # link the source into Blender's extensions
    uv run python tools/dev.py run        # start Blender with the extension enabled
    uv run python tools/dev.py debug      # ...with a debugger any editor can attach to
    uv run python tools/dev.py test       # run the test suite inside Blender
    uv run python tools/dev.py validate   # check the manifest with Blender's own validator
    uv run python tools/dev.py build      # build the installable zip(s) into dist/

``link`` makes a directory junction (Windows) or symlink, so an edit to the source is live
after toggling the extension off and on. No rebuild, no reinstall.

Blender is found through ``BLENDER`` (the path to the executable), then PATH, then the
usual install folders. Set ``BLENDER_USER_EXTENSIONS`` to link and test in a separate,
throwaway extensions folder instead of your own Blender profile.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import sysconfig
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BOOTSTRAP = REPO_ROOT / "tools" / "dev_bootstrap.py"
DIST_DIR = REPO_ROOT / "dist"
REPOSITORY = "user_default"


def addon_dir() -> Path:
    found = sorted(REPO_ROOT.glob("src/*/blender_manifest.toml"))
    if len(found) != 1:
        raise SystemExit(f"expected one src/*/blender_manifest.toml, found {len(found)}")
    return found[0].parent


def manifest() -> dict:
    return tomllib.loads((addon_dir() / "blender_manifest.toml").read_text(encoding="utf-8"))


def extension_module() -> str:
    """The module name Blender gives the extension: bl_ext.<repository>.<id>."""
    return f"bl_ext.{REPOSITORY}.{manifest()['id']}"


def find_blender() -> Path:
    override = os.environ.get("BLENDER")
    if override:
        if Path(override).is_file():
            return Path(override)
        raise SystemExit(f"BLENDER does not point at a file: {override}")
    on_path = shutil.which("blender")
    if on_path:
        return Path(on_path)

    system = platform.system()
    if system == "Windows":
        executable, roots = "blender.exe", [
            Path.home() / "blender",  # Blender Launcher
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Blender Foundation",
        ]
    elif system == "Darwin":
        executable, roots = "Blender", [Path("/Applications/Blender.app/Contents/MacOS")]
    else:
        executable, roots = "blender", [Path("/usr/bin"), Path("/opt/blender")]
    candidates = sorted(p for root in roots if root.is_dir() for p in root.rglob(executable))
    if not candidates:
        raise SystemExit("Blender not found. Set BLENDER to the executable's path.")
    return candidates[-1]  # newest version, by path


def blender_version(blender: Path) -> str:
    output = subprocess.run([str(blender), "--version"], capture_output=True, text=True).stdout
    return output.split()[1] if output.split() else "5.2"


def extensions_dir(blender: Path) -> Path:
    """Where Blender looks for the user_default repository's extensions."""
    override = os.environ.get("BLENDER_USER_EXTENSIONS")
    if override:
        return Path(override) / REPOSITORY
    version = ".".join(blender_version(blender).split(".")[:2])
    system = platform.system()
    if system == "Windows":
        base = Path(os.environ["APPDATA"]) / "Blender Foundation" / "Blender"
    elif system == "Darwin":
        base = Path.home() / "Library/Application Support/Blender"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "blender"
    return base / version / "extensions" / REPOSITORY


def linked_dir(blender: Path) -> Path:
    """Where the linked extension appears to Blender, and so to a debugger."""
    return extensions_dir(blender) / manifest()["id"]


def launch_env() -> dict[str, str]:
    env = dict(os.environ)
    env["TEMPLATE_EXT_MODULE"] = extension_module()
    env["TEMPLATE_VENV_SITE"] = sysconfig.get_paths()["purelib"]
    return env


def cmd_link(_args) -> int:
    blender = find_blender()
    target = extensions_dir(blender) / manifest()["id"]
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        target.unlink()
    elif target.exists():
        # A Windows junction reads as a directory. rmdir (without /s) removes the link and
        # never what it points at, and refuses a real, non-empty folder -- which here is an
        # installed zip, left for you to remove.
        removed = platform.system() == "Windows" and not subprocess.run(
            ["cmd", "/c", "rmdir", str(target)], capture_output=True
        ).returncode
        if not removed:
            raise SystemExit(f"{target} is a real folder, probably an installed zip. Remove it.")
    if platform.system() == "Windows":
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(target), str(addon_dir())],
            capture_output=True, text=True,
        )
        if result.returncode:
            raise SystemExit(f"mklink failed: {result.stderr.strip()}")
    else:
        target.symlink_to(addon_dir(), target_is_directory=True)
    print(f"linked {target}\n    -> {addon_dir()}")
    return 0


def cmd_run(args) -> int:
    command = [str(find_blender())]
    if args.factory_startup:
        command.append("--factory-startup")
    return subprocess.call(command + ["--python", str(BOOTSTRAP)], env=launch_env())


def cmd_debug(args) -> int:
    """Start Blender with a debugpy server on 127.0.0.1:<port>, for any DAP client.

    Give the client a path mapping. Blender imports the extension through the link, so the
    code it runs carries the link's paths. On Windows a breakpoint set on the source still
    hits, because debugpy resolves the junction, but without the mapping every stop is
    reported at the linked path and the editor opens a second copy of the file. With it,
    stepping stays in src/.
    """
    blender = find_blender()
    print(f"Attach a DAP client (debugpy) to 127.0.0.1:{args.port}, with this path mapping:")
    print(f"    localRoot  {addon_dir()}")
    print(f"    remoteRoot {linked_dir(blender)}")
    print("Use this mapping in your debugger.", flush=True)
    env = launch_env()
    env["TEMPLATE_DEBUG_PORT"] = str(args.port)
    env["TEMPLATE_DEBUG_WAIT"] = "1" if args.wait else "0"
    command = [str(blender)]
    if args.factory_startup:
        command.append("--factory-startup")
    return subprocess.call(command + ["--python", str(BOOTSTRAP)], env=env)


def cmd_test(args) -> int:
    command = [str(find_blender()), "--background", "--factory-startup", "--online-mode",
               "--python-exit-code", "1",
               "--python", str(BOOTSTRAP),
               "--python", str(REPO_ROOT / "tests" / "run_in_blender.py")]
    if args.pytest_args:
        command += ["--", *args.pytest_args]
    return subprocess.call(command, env=launch_env())


def cmd_validate(_args) -> int:
    return subprocess.call(
        [str(find_blender()), "--command", "extension", "validate", str(addon_dir())]
    )


def cmd_build(_args) -> int:
    """Package the extension: Blender's own `extension build`, which validates the
    manifest, applies [build] paths_exclude_pattern and zips what is left."""
    info = manifest()
    wheels = info.get("wheels", [])
    missing = [w for w in wheels if not (addon_dir() / w).is_file()]
    if missing:
        raise SystemExit(f"missing wheels: {missing}. Run tools/fetch_wheels.py first.")

    # Blender writes into whatever is there, so an old zip of the same version would sit
    # beside the new one looking identical. Only this extension's zips are removed.
    DIST_DIR.mkdir(exist_ok=True)
    for stale in DIST_DIR.glob(f"{info['id']}-*.zip"):
        stale.unlink()

    command = [str(find_blender()), "--command", "extension", "build",
               "--source-dir", str(addon_dir()), "--output-dir", str(DIST_DIR)]
    if info.get("platforms"):
        # One zip per platform, each carrying only its own compiled wheels.
        command.append("--split-platforms")
    code = subprocess.call(command)
    for built in sorted(DIST_DIR.glob(f"{info['id']}-*.zip")):
        digest = hashlib.sha256(built.read_bytes()).hexdigest()
        print(f"  {built.name}  {built.stat().st_size / 1e6:.2f} MB  sha256 {digest}")
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("link").set_defaults(func=cmd_link)
    run = commands.add_parser("run")
    run.add_argument("--factory-startup", action="store_true")
    run.set_defaults(func=cmd_run)
    debug = commands.add_parser("debug")
    debug.add_argument("--port", type=int, default=5678)
    debug.add_argument("--wait", action="store_true", help="block until a debugger attaches")
    debug.add_argument("--factory-startup", action="store_true")
    debug.set_defaults(func=cmd_debug)
    test = commands.add_parser("test")
    test.add_argument("pytest_args", nargs="*", help="passed to pytest, after --")
    test.set_defaults(func=cmd_test)
    commands.add_parser("validate").set_defaults(func=cmd_validate)
    commands.add_parser("build").set_defaults(func=cmd_build)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
