"""A gizmo: an arrow on the active object that you drag to change a value.

A gizmo group decides *whether* to show (``poll``), *what* to create once (``setup``), and
*where* to put it every redraw (``refresh``). ``target_set_prop`` binds the arrow straight
to a property, so dragging writes ``scene.template.gizmo_value`` with undo and no operator
of our own. Switch it on under Sidebar > Template > Viewport Extras.
"""

from __future__ import annotations

import bpy
from bpy.types import GizmoGroup


class TEMPLATE_GGT_value(GizmoGroup):
    bl_idname = "TEMPLATE_GGT_value"
    bl_label = "Template Value Gizmo"
    bl_space_type = "VIEW_3D"
    bl_region_type = "WINDOW"
    bl_options = {"3D", "PERSISTENT"}

    @classmethod
    def poll(cls, context):
        settings = getattr(context.scene, "template", None)
        return context.active_object is not None and settings is not None and settings.show_gizmo

    def setup(self, context):
        arrow = self.gizmos.new("GIZMO_GT_arrow_3d")
        arrow.target_set_prop("offset", context.scene.template, "gizmo_value")
        arrow.color = (0.9, 0.45, 0.1)
        arrow.color_highlight = (1.0, 0.7, 0.3)
        self.arrow = arrow

    def refresh(self, context):
        # Along the object's own Z. normalized() drops its scale, so the arrow keeps its size.
        self.arrow.matrix_basis = context.active_object.matrix_world.normalized()


classes = (TEMPLATE_GGT_value,)
register, unregister = bpy.utils.register_classes_factory(classes)
