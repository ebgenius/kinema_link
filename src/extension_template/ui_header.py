"""Headers and the status bar: small things added to Blender's own bars.

A header is extended like a menu, by appending a draw function to its class. Keep what goes
there small: an icon button or a short label. A header is shared by every add-on the user
has installed.
"""

from __future__ import annotations

import bpy


def draw_view3d_header(self, context):
    """3D Viewport header, at its right-hand end."""
    self.layout.operator("template.hello", text="", icon="EVENT_T")


def draw_node_header(self, context):
    """Node Editor header: Geometry Nodes, Shader and Compositor alike."""
    self.layout.operator("template.hello", text="", icon="EVENT_T")


def draw_status_bar(self, context):
    """Status bar, along the bottom of the window."""
    self.layout.label(text=f"Template: {len(context.selected_objects)} selected", icon="INFO")


#: (Blender's header class, draw function).
HOOKS = (
    ("VIEW3D_HT_header", draw_view3d_header),
    ("NODE_HT_header", draw_node_header),
    ("STATUSBAR_HT_header", draw_status_bar),
)


def register() -> None:
    for header, draw in HOOKS:
        getattr(bpy.types, header).append(draw)


def unregister() -> None:
    for header, draw in reversed(HOOKS):
        getattr(bpy.types, header).remove(draw)
