"""A sidebar panel in every editor that has a sidebar (N), under a Template tab.

The 3D Viewport's showcase is in ``ui_sidebar.py`` and the Node Editor's in ``ui_nodes.py``.
This covers the rest: the same one-line panel, generated for each editor from the table.
"""

from __future__ import annotations

import bpy
from bpy.types import Panel

#: (bl_space_type, the editor's name in the UI)
EDITORS = (
    ("IMAGE_EDITOR", "Image Editor"),
    ("SEQUENCE_EDITOR", "Video Sequencer"),
    ("CLIP_EDITOR", "Movie Clip Editor"),
    ("TEXT_EDITOR", "Text Editor"),
    ("GRAPH_EDITOR", "Graph Editor"),
    ("DOPESHEET_EDITOR", "Dope Sheet"),
    ("NLA_EDITOR", "Nonlinear Animation"),
    ("SPREADSHEET", "Spreadsheet"),
)


def _make_panel(space: str, title: str) -> type:
    def draw(self, context):
        layout = self.layout
        layout.label(text=f"The {title} sidebar", icon="WINDOW")
        layout.prop(context.scene.template, "count")
        layout.operator("template.hello", icon="INFO")

    return type(
        f"TEMPLATE_PT_sidebar_{space.lower()}",
        (Panel,),
        {
            "bl_idname": f"TEMPLATE_PT_sidebar_{space.lower()}",
            "bl_label": "Extension Template",
            "bl_space_type": space,
            "bl_region_type": "UI",
            "bl_category": "Template",
            "draw": draw,
        },
    )


classes = tuple(_make_panel(space, title) for space, title in EDITORS)
register, unregister = bpy.utils.register_classes_factory(classes)
