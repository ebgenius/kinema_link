"""A tool in the 3D Viewport's toolbar (T), in Object mode: click to drop an Empty.

A ``WorkSpaceTool`` is not an operator. It is a mode of clicking: its ``bl_keymap`` says
which operator runs on which mouse event while the tool is active, and ``draw_settings``
fills the tool settings bar along the top of the viewport.
"""

from __future__ import annotations

import bpy
from bpy.props import FloatVectorProperty
from bpy.types import Operator, WorkSpaceTool


class TEMPLATE_OT_drop_marker(Operator):
    """Drop an Empty where you click, at the depth of the 3D cursor"""

    bl_idname = "template.drop_marker"
    bl_label = "Drop Marker"
    bl_options = {"REGISTER", "UNDO"}

    location: FloatVectorProperty(name="Location", subtype="TRANSLATION")

    def invoke(self, context, event):
        from bpy_extras.view3d_utils import region_2d_to_location_3d

        if context.region_data is None:
            return {"CANCELLED"}
        self.location = region_2d_to_location_3d(
            context.region, context.region_data,
            (event.mouse_region_x, event.mouse_region_y), context.scene.cursor.location,
        )
        return self.execute(context)

    def execute(self, context):
        marker = bpy.data.objects.new("Marker", None)
        marker.empty_display_type = "SPHERE"
        marker.empty_display_size = 0.25
        marker.location = self.location
        context.collection.objects.link(marker)
        return {"FINISHED"}


class TEMPLATE_TL_marker(WorkSpaceTool):
    bl_space_type = "VIEW_3D"
    bl_context_mode = "OBJECT"
    bl_idname = "template.marker_tool"
    bl_label = "Template Marker"
    bl_description = "Click to drop an Empty"
    bl_icon = "ops.generic.cursor"
    bl_keymap = (
        ("template.drop_marker", {"type": "LEFTMOUSE", "value": "PRESS"}, None),
    )

    @staticmethod
    def draw_settings(context, layout, tool):
        layout.label(text="Click in the viewport to drop an Empty")


#: Registered as usual. The tool itself goes through register_tool instead.
classes = (TEMPLATE_OT_drop_marker,)


def register() -> None:
    bpy.utils.register_class(TEMPLATE_OT_drop_marker)
    bpy.utils.register_tool(TEMPLATE_TL_marker, after={"builtin.scale_cage"}, separator=True)


def unregister() -> None:
    bpy.utils.unregister_tool(TEMPLATE_TL_marker)
    bpy.utils.unregister_class(TEMPLATE_OT_drop_marker)
