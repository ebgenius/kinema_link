"""Properties editor: a panel in each tab an add-on can reach.

A Properties editor panel is picked by ``bl_context``, the tab's identifier. The panels are
generated from the table below, because they differ only in where they appear. Delete rows
to trim it. Tabs that need something selected (Material, Object Data) only show the panel
when that something exists.
"""

from __future__ import annotations

import bpy
from bpy.types import Panel

#: (bl_context, the tab's name in the UI)
TABS = (
    ("object", "Object"),
    ("data", "Object Data"),
    ("material", "Material"),
    ("modifier", "Modifiers"),
    ("constraint", "Object Constraints"),
    ("physics", "Physics"),
    ("scene", "Scene"),
    ("render", "Render"),
    ("output", "Output"),
    ("view_layer", "View Layer"),
    ("world", "World"),
)


def _make_panel(tab: str, title: str) -> type:
    def draw(self, context):
        layout = self.layout
        layout.label(text=f"Drawn in the {title} tab", icon="PROPERTIES")
        layout.prop(context.scene.template, "toggle")
        layout.operator("template.hello", icon="INFO")

    return type(
        f"TEMPLATE_PT_properties_{tab}",
        (Panel,),
        {
            "bl_idname": f"TEMPLATE_PT_properties_{tab}",
            "bl_label": "Extension Template",
            "bl_space_type": "PROPERTIES",
            "bl_region_type": "WINDOW",
            "bl_context": tab,
            "bl_options": {"DEFAULT_CLOSED"},
            "draw": draw,
        },
    )


classes = tuple(_make_panel(tab, title) for tab, title in TABS)
register, unregister = bpy.utils.register_classes_factory(classes)
