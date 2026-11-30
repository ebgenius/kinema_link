"""App handlers: functions Blender calls when something happens, not when a user clicks.

Two here, counting events that the Sidebar > Template > Status panel shows:

* ``depsgraph_update_post``: after any change to the scene is evaluated.
* ``load_post``: after a .blend is opened.

``@persistent`` keeps a handler registered when a file is loaded; without it Blender drops
it with the old file. Handlers run often and must be quick. Changing scene data from one
can trigger the same handler again, so change data here only with a guard.
"""

from __future__ import annotations

import bpy
from bpy.app.handlers import persistent

_counts = {"depsgraph": 0, "loads": 0}


@persistent
def on_depsgraph_update(scene, depsgraph) -> None:
    _counts["depsgraph"] += 1


@persistent
def on_load_post(*_args) -> None:
    _counts["loads"] += 1
    _counts["depsgraph"] = 0


HANDLERS = (
    (bpy.app.handlers.depsgraph_update_post, on_depsgraph_update),
    (bpy.app.handlers.load_post, on_load_post),
)


def counts() -> dict[str, int]:
    return dict(_counts)


def is_registered() -> bool:
    return on_depsgraph_update in bpy.app.handlers.depsgraph_update_post


def register() -> None:
    for handlers, function in HANDLERS:
        if function not in handlers:
            handlers.append(function)


def unregister() -> None:
    for handlers, function in HANDLERS:
        if function in handlers:
            handlers.remove(function)
