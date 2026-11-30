"""Text drawn straight into the 3D Viewport, with a draw handler.

A draw handler is a function Blender calls every time the viewport redraws. ``POST_PIXEL``
means after the scene, in screen pixels, which is where text and 2D overlays go. It draws
with ``blf`` (text) or ``gpu`` (lines and shapes), and changes no data.

Switch it on with the checkbox in the header of Sidebar > Template > Viewport Extras.

Blender does not reset drawing state between handlers, so anything switched on here is
switched off again before returning.
"""

from __future__ import annotations

import blf
import bpy

_handle = None


def _draw() -> None:
    context = bpy.context
    settings = getattr(context.scene, "template", None)
    if settings is None or not settings.show_overlay:
        return
    scale = context.preferences.system.ui_scale
    font = 0
    blf.size(font, 14 * scale)
    blf.color(font, *settings.color)
    blf.enable(font, blf.SHADOW)
    blf.shadow(font, 3, 0.0, 0.0, 0.0, 0.8)
    blf.position(font, 20 * scale, 60 * scale, 0)
    blf.draw(font, f"Extension Template: {len(context.selected_objects)} selected")
    blf.disable(font, blf.SHADOW)


def register() -> None:
    global _handle
    _handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (), "WINDOW", "POST_PIXEL")


def unregister() -> None:
    global _handle
    if _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, "WINDOW")
        _handle = None
