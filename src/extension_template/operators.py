"""The actions every example calls. Always registered.

An operator is the only way a button, menu entry, shortcut or tool does something in
Blender: UI code never changes data itself, it calls an operator. That gives every action
undo, a redo panel, F3 search, Python access as ``bpy.ops.template.<name>()``, and a
tooltip from ``bl_description``.
"""

from __future__ import annotations

import math

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Operator

from . import geometry

#: The Text datablock the comparison report is written into.
REPORT_TEXT = "Template Report"


def preferences(context):
    """This extension's preferences, or None when that example is switched off."""
    addon = context.preferences.addons.get(__package__)
    return getattr(addon, "preferences", None)


class TEMPLATE_OT_hello(Operator):
    """Say hello. Opens a dialog when called from the UI"""

    bl_idname = "template.hello"
    bl_label = "Say Hello"
    bl_options = {"REGISTER", "UNDO"}

    message: StringProperty(name="Message", default="from the extension template")

    def invoke(self, context, event):
        # From a button or menu, ask first; from Python, execute() runs directly.
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        greeting = getattr(preferences(context), "greeting", "Hello")
        self.report({"INFO"}, f"{greeting} {self.message}")
        return {"FINISHED"}


class TEMPLATE_OT_fit_plane(Operator):
    """Fit a plane through the selected vertices (or all) and mark it with an arrow Empty"""

    bl_idname = "template.fit_plane"
    bl_label = "Fit Plane"
    bl_options = {"REGISTER", "UNDO"}

    method: EnumProperty(name="Method", items=geometry.METHOD_ITEMS, default="NUMPY")

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.type == "MESH"

    def execute(self, context):
        obj = context.active_object
        try:
            result = geometry.fit(obj, self.method)
        except ValueError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

        marker = bpy.data.objects.new(f"{obj.name} plane", None)
        marker.empty_display_type = "SINGLE_ARROW"
        marker.empty_display_size = max(obj.dimensions[:]) * 0.5 or 1.0
        marker.location = result.centroid
        marker.rotation_euler = result.normal.to_track_quat("Z", "Y").to_euler()
        collection = obj.users_collection[0] if obj.users_collection else context.scene.collection
        collection.objects.link(marker)

        n = result.normal
        self.report(
            {"INFO"},
            f"{result.method.title()}: normal ({n.x:.4f}, {n.y:.4f}, {n.z:.4f}), "
            f"RMS distance {result.rms:.4g} over {result.points} vertices",
        )
        return {"FINISHED"}


class TEMPLATE_OT_compare_fits(Operator):
    """Fit the plane both ways, time them, and write a table to the 'Template Report' text"""

    bl_idname = "template.compare_fits"
    bl_label = "Compare NumPy and mathutils"

    @classmethod
    def poll(cls, context):
        return TEMPLATE_OT_fit_plane.poll(context)

    def execute(self, context):
        try:
            # Imported here, not at the top: a missing wheel should break this one button,
            # not stop the whole extension from loading.
            from tabulate import tabulate
        except ImportError:
            self.report(
                {"ERROR"},
                "tabulate is missing. In a dev checkout run tools/fetch_wheels.py and "
                "launch through tools/dev.py; an installed zip carries it",
            )
            return {"CANCELLED"}

        obj = context.active_object
        try:
            fits = [geometry.fit(obj, method) for method, _, _ in geometry.METHOD_ITEMS]
        except ValueError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

        rows = [
            (f.method.lower(), f"({f.normal.x:+.6f}, {f.normal.y:+.6f}, {f.normal.z:+.6f})",
             f.rms, f.milliseconds)
            for f in fits
        ]
        agreement = math.degrees(fits[0].normal.angle(fits[1].normal, 0.0))
        table = tabulate(
            rows,
            headers=("method", "normal", "RMS distance", "time (ms)"),
            floatfmt=(".6g", "", ".6g", ".3f"),
        )

        text = bpy.data.texts.get(REPORT_TEXT) or bpy.data.texts.new(REPORT_TEXT)
        text.clear()
        text.write(
            f"Best-fit plane through {fits[0].points} vertices of '{obj.name}'\n\n"
            f"{table}\n\nThe normals agree to {agreement:.2e} degrees.\n"
        )
        self.report(
            {"INFO"}, f"The two fits agree to {agreement:.2e}°. Table in '{REPORT_TEXT}'"
        )
        return {"FINISHED"}


class TEMPLATE_OT_item_add(Operator):
    """Add a row to the example list"""

    bl_idname = "template.item_add"
    bl_label = "Add Item"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.template
        item = settings.items.add()
        item.name = f"Item {len(settings.items)}"
        settings.active_index = len(settings.items) - 1
        return {"FINISHED"}


class TEMPLATE_OT_item_remove(Operator):
    """Remove the highlighted row from the example list"""

    bl_idname = "template.item_remove"
    bl_label = "Remove Item"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return len(context.scene.template.items) > 0

    def execute(self, context):
        settings = context.scene.template
        settings.items.remove(settings.active_index)
        settings.active_index = max(0, min(settings.active_index, len(settings.items) - 1))
        return {"FINISHED"}


classes = (
    TEMPLATE_OT_hello,
    TEMPLATE_OT_fit_plane,
    TEMPLATE_OT_compare_fits,
    TEMPLATE_OT_item_add,
    TEMPLATE_OT_item_remove,
)
register, unregister = bpy.utils.register_classes_factory(classes)
