"""A pie menu, opened with Ctrl+Shift+Alt+T in the 3D Viewport.

Two parts: the menu, which draws into ``layout.menu_pie()``, and a keymap entry that calls
``wm.call_menu_pie`` with the menu's name. The keymap goes in the *add-on* keyconfig, which
the user can rebind in Preferences > Keymap, and is removed again on unregister.
"""

from __future__ import annotations

import bpy
from bpy.types import Menu


class TEMPLATE_MT_pie(Menu):
    bl_idname = "TEMPLATE_MT_pie"
    bl_label = "Template Pie"

    def draw(self, context):
        pie = self.layout.menu_pie()
        # Pie slots fill in this order: left, right, bottom, top, then the four corners.
        pie.operator("template.fit_plane", text="Fit (NumPy)", icon="MESH_PLANE").method = "NUMPY"
        pie.operator("template.fit_plane", text="Fit (mathutils)", icon="MESH_PLANE").method = (
            "MATHUTILS"
        )
        pie.operator("template.compare_fits", icon="TEXT")
        pie.operator("template.hello", icon="INFO")


classes = (TEMPLATE_MT_pie,)

#: (keymap, item) pairs added at register time, so unregister removes exactly those.
_keymap_items: list = []


def register() -> None:
    for cls in classes:
        bpy.utils.register_class(cls)
    # None when Blender runs without a UI, e.g. rendering from the command line.
    keyconfig = bpy.context.window_manager.keyconfigs.addon
    if keyconfig is None:
        return
    keymap = keyconfig.keymaps.new(name="3D View", space_type="VIEW_3D")
    item = keymap.keymap_items.new(
        "wm.call_menu_pie", type="T", value="PRESS", ctrl=True, shift=True, alt=True
    )
    item.properties.name = TEMPLATE_MT_pie.bl_idname
    _keymap_items.append((keymap, item))


def unregister() -> None:
    for keymap, item in _keymap_items:
        keymap.keymap_items.remove(item)
    _keymap_items.clear()
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
