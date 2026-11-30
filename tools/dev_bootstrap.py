"""Run inside Blender by tools/dev.py, before anything else. Development only.

Three jobs:

1. **Make the bundled wheels importable during development.** A linked extension is never
   *installed*, so Blender never unpacks its wheels. This appends the dev venv's
   ``site-packages`` to ``sys.path`` instead, and the venv holds the same versions,
   because both come from uv.lock. Appended, not prepended, so Blender's own NumPy keeps
   priority. The shipped extension does none of this: extensions may not touch
   ``sys.path``, and an installed zip has no need to.
2. **Start a debugger**, when asked: a debugpy server any DAP client can attach to.
3. **Enable the extension**, so a launch lands ready to use.

Configured through environment variables, which survive Blender's own argument parsing:

``TEMPLATE_VENV_SITE``   the dev venv's site-packages
``TEMPLATE_EXT_MODULE``  the extension's module name, bl_ext.<repository>.<id>
``TEMPLATE_DEBUG_PORT``  port for the debugpy server; unset means no debugger
``TEMPLATE_DEBUG_WAIT``  "1" to block until a debugger attaches
"""

from __future__ import annotations

import os
import sys


def _add_venv() -> None:
    site = os.environ.get("TEMPLATE_VENV_SITE")
    if site and os.path.isdir(site) and site not in sys.path:
        sys.path.append(site)


def _start_debugger() -> None:
    port = os.environ.get("TEMPLATE_DEBUG_PORT")
    if not port:
        return
    try:
        import debugpy
    except ImportError:
        print("[dev] debugpy is not in the dev venv; run `uv sync`")
        return
    # Blender's own Python is the one to debug. Without this, debugpy may try to start a
    # separate interpreter for its adapter.
    debugpy.configure(python=sys.executable)
    debugpy.listen(("127.0.0.1", int(port)))
    print(f"[dev] debugpy listening on 127.0.0.1:{port}", flush=True)
    if os.environ.get("TEMPLATE_DEBUG_WAIT") == "1":
        print("[dev] waiting for a debugger to attach...", flush=True)
        debugpy.wait_for_client()
        print("[dev] debugger attached", flush=True)


def _enable_extension() -> None:
    module = os.environ.get("TEMPLATE_EXT_MODULE")
    if not module:
        return
    import addon_utils
    import bpy

    bpy.ops.preferences.addon_refresh()
    addon_utils.enable(module, default_set=True, persistent=True)
    enabled = addon_utils.check(module)[1]
    print(f"[dev] {module}: {'enabled' if enabled else 'FAILED TO ENABLE -- run dev.py link'}")


def main() -> None:
    _add_venv()
    # Before enabling, so a breakpoint in register() is hit when --wait is used.
    _start_debugger()
    _enable_extension()


main()
