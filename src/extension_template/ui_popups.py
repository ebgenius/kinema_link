"""Popups: dialogs, confirmations, messages, reports, a progress bar, and a popover.

Each is an operator you can find with F3. The popover also has a button in the 3D
Viewport header.

====================================  ===================================================
Operator                              What it shows
====================================  ===================================================
``template.confirm``                  "Are you sure?" -- ``invoke_confirm``
``template.dialog``                   a form with OK/Cancel -- ``invoke_props_dialog``
``template.message``                  a small popup with text -- ``popup_menu``
``template.report``                   a message in the status bar and the Info editor
``template.progress``                 the progress indicator on the mouse cursor
====================================  ===================================================
"""

from __future__ import annotations

import bpy
from bpy.props import EnumProperty, FloatProperty, StringProperty
from bpy.types import Operator, Panel


class TEMPLATE_OT_confirm(Operator):
    """Ask before doing something"""

    bl_idname = "template.confirm"
    bl_label = "Confirm Something"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(
            self, event, title="Template", message="Nothing will change. Continue?",
            confirm_text="Continue",
        )

    def execute(self, context):
        self.report({"INFO"}, "Confirmed")
        return {"FINISHED"}


class TEMPLATE_OT_dialog(Operator):
    """Fill in a small form, then apply it"""

    bl_idname = "template.dialog"
    bl_label = "Template Dialog"
    bl_options = {"REGISTER", "UNDO"}

    label: StringProperty(name="Label", default="Named by a dialog")
    amount: FloatProperty(name="Amount", default=0.5, min=0.0, max=1.0, subtype="FACTOR")
    choice: EnumProperty(name="Choice", items=[("A", "A", ""), ("B", "B", ""), ("C", "C", "")])

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(
            self, width=320, title="Template Dialog", confirm_text="Apply"
        )

    def draw(self, context):
        # Optional: without it the dialog lists the properties itself.
        layout = self.layout
        layout.label(text="A dialog can have any layout", icon="INFO")
        layout.prop(self, "label")
        layout.prop(self, "amount", slider=True)
        layout.row().prop(self, "choice", expand=True)

    def execute(self, context):
        self.report({"INFO"}, f"{self.label}: amount {self.amount:.2f}, choice {self.choice}")
        return {"FINISHED"}


class TEMPLATE_OT_message(Operator):
    """Show a popup with a few lines of text"""

    bl_idname = "template.message"
    bl_label = "Show a Message"

    def execute(self, context):
        def draw(menu, context):
            menu.layout.label(text="A popup can hold labels, buttons and properties.")
            menu.layout.operator("template.hello", icon="INFO")

        context.window_manager.popup_menu(draw, title="Template", icon="INFO")
        return {"FINISHED"}


class TEMPLATE_OT_report(Operator):
    """Report a message at a level of your choosing"""

    bl_idname = "template.report"
    bl_label = "Report a Message"

    level: EnumProperty(
        name="Level",
        items=[
            ("INFO", "Info", "Shown briefly in the status bar"),
            ("WARNING", "Warning", "Shown in yellow"),
            ("ERROR", "Error", "Shown in red, as a popup"),
        ],
    )

    def execute(self, context):
        self.report({self.level}, f"A {self.level.lower()} from the extension template")
        return {"CANCELLED"} if self.level == "ERROR" else {"FINISHED"}


class TEMPLATE_OT_progress(Operator):
    """Step a progress indicator from 0 to 100"""

    bl_idname = "template.progress"
    bl_label = "Show Progress"

    def execute(self, context):
        window_manager = context.window_manager
        window_manager.progress_begin(0, 100)
        try:
            for step in range(101):
                window_manager.progress_update(step)
        finally:
            window_manager.progress_end()
        self.report({"INFO"}, "Done")
        return {"FINISHED"}


class TEMPLATE_PT_popover(Panel):
    """A panel that opens from a button, instead of living in a sidebar."""

    bl_idname = "TEMPLATE_PT_popover"
    bl_label = "Template Popover"
    bl_space_type = "VIEW_3D"
    bl_region_type = "HEADER"
    bl_ui_units_x = 12

    def draw(self, context):
        layout = self.layout
        layout.label(text="Popups", icon="WINDOW")
        column = layout.column(align=True)
        for idname in ("template.confirm", "template.dialog", "template.message",
                       "template.progress"):
            column.operator(idname)
        layout.operator_menu_enum("template.report", "level", text="Report…")
        layout.prop(context.scene.template, "factor")


def draw_header_popover(self, context):
    """3D Viewport header: a button that opens the popover."""
    self.layout.popover("TEMPLATE_PT_popover", text="", icon="WINDOW")


classes = (
    TEMPLATE_OT_confirm,
    TEMPLATE_OT_dialog,
    TEMPLATE_OT_message,
    TEMPLATE_OT_report,
    TEMPLATE_OT_progress,
    TEMPLATE_PT_popover,
)
_register_classes, _unregister_classes = bpy.utils.register_classes_factory(classes)


def register() -> None:
    _register_classes()
    bpy.types.VIEW3D_HT_header.append(draw_header_popover)


def unregister() -> None:
    bpy.types.VIEW3D_HT_header.remove(draw_header_popover)
    _unregister_classes()
