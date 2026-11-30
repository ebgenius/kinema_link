"""3D Viewport > Sidebar (N) > Template tab: the actions, and every widget a panel can draw.

Panels:

* ``TEMPLATE_PT_sidebar``: the real work. Fit a plane with NumPy or mathutils, and
  compare the two.
* ``TEMPLATE_PT_widgets``, a child panel with one collapsible section per widget family:
  text, buttons, toggles, numbers, vectors and colour, enums, text input, datablocks,
  progress, layouts, and menus and popovers.
* ``TEMPLATE_PT_list``: a UIList with add and remove buttons.
* ``TEMPLATE_PT_extras``: a panel with a checkbox in its own header.
* ``TEMPLATE_PT_status``: live values from other examples.

A panel only draws. Every button calls an operator (``operators.py``); every field edits a
property (``properties.py``).
"""

from __future__ import annotations

import bpy
from bpy.types import Panel, UIList

CATEGORY = "Template"


def registered(idname: str) -> bool:
    """Whether another example's class is registered, so a commented-out one is skipped."""
    return hasattr(bpy.types, idname)


class SidebarPanel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = CATEGORY


class TEMPLATE_PT_sidebar(SidebarPanel, Panel):
    bl_label = "Extension Template"

    def draw(self, context):
        layout = self.layout
        obj = context.active_object

        layout.label(text=obj.name if obj else "No active object", icon="OBJECT_DATA")

        column = layout.column(align=True)
        column.scale_y = 1.3
        row = column.row(align=True)
        row.operator("template.fit_plane", text="Fit (NumPy)", icon="MESH_PLANE").method = "NUMPY"
        row.operator("template.fit_plane", text="Fit (mathutils)").method = "MATHUTILS"
        column.operator("template.compare_fits", icon="TEXT")

        layout.operator("template.hello", icon="INFO")


class TEMPLATE_PT_widgets(SidebarPanel, Panel):
    bl_label = "Every Widget"
    bl_parent_id = "TEMPLATE_PT_sidebar"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        settings = context.scene.template
        # layout.panel() makes a collapsible section inside a panel. Its open state is
        # remembered per idname, so each section gets its own.
        for idname, title, draw in (
            ("template_text", "Text", self.draw_text),
            ("template_buttons", "Buttons", self.draw_buttons),
            ("template_toggles", "Toggles", self.draw_toggles),
            ("template_numbers", "Numbers", self.draw_numbers),
            ("template_vectors", "Vectors and Colour", self.draw_vectors),
            ("template_enums", "Enums", self.draw_enums),
            ("template_strings", "Text Input", self.draw_strings),
            ("template_data", "Datablocks", self.draw_datablocks),
            ("template_progress", "Progress", self.draw_progress),
            ("template_layouts", "Layouts", self.draw_layouts),
            ("template_menus", "Menus and Popovers", self.draw_menus),
        ):
            header, body = self.layout.panel(idname, default_closed=True)
            header.label(text=title)
            if body is not None:
                draw(context, body, settings)

    @staticmethod
    def draw_text(context, layout, settings):
        layout.label(text="A plain label")
        layout.label(text="A label with an icon", icon="LIGHT_SUN")
        row = layout.row()
        row.alert = True
        row.label(text="alert = True turns it red", icon="ERROR")
        row = layout.row()
        row.active = False
        row.label(text="active = False greys it out")
        layout.separator()
        # A label is one line; several labels make a paragraph.
        for line in ("Labels do not wrap,", "so long text is split", "into one label per line."):
            layout.label(text=line)

    @staticmethod
    def draw_buttons(context, layout, settings):
        layout.operator("template.hello")
        layout.operator("template.hello", text="With an Icon", icon="INFO")
        row = layout.row(align=True)
        row.operator("template.hello", text="", icon="PLUS")
        row.operator("template.hello", text="", icon="REMOVE")
        row.operator("template.hello", text="Icon-only buttons, aligned")
        layout.operator("template.hello", text="No Emboss", emboss=False)
        layout.operator("template.hello", text="Pressed Look", depress=True)
        big = layout.row()
        big.scale_y = 2.0
        big.operator("template.hello", text="Twice as Tall")
        # Setting an operator's properties from the button.
        layout.operator("template.hello", text="Preset Message").message = "from a preset button"
        # One button per enum item of an operator property...
        layout.operator_enum("template.fit_plane", "method")
        # ...or a dropdown that runs the operator with the item picked.
        layout.operator_menu_enum("template.fit_plane", "method", text="Fit With…")
        layout.operator("wm.url_open", text="Open a URL", icon="URL").url = "https://www.blender.org"

    @staticmethod
    def draw_toggles(context, layout, settings):
        layout.prop(settings, "toggle", text="Checkbox")
        layout.prop(settings, "toggle", text="Toggle Button", toggle=True)
        row = layout.row()
        row.prop(settings, "toggle", text="", icon="HIDE_OFF" if settings.toggle else "HIDE_ON")
        row.label(text="Icon toggle")

    @staticmethod
    def draw_numbers(context, layout, settings):
        layout.prop(settings, "count")
        layout.prop(settings, "count", text="Count (slider)", slider=True)
        layout.prop(settings, "factor")
        layout.prop(settings, "percentage")
        layout.prop(settings, "angle")
        layout.prop(settings, "distance")

    @staticmethod
    def draw_vectors(context, layout, settings):
        layout.prop(settings, "vector")
        layout.row().prop(settings, "vector", text="")
        layout.prop(settings, "color")
        layout.template_color_picker(settings, "color", value_slider=True)

    @staticmethod
    def draw_enums(context, layout, settings):
        layout.prop(settings, "mode")
        layout.prop(settings, "mode", expand=True)
        layout.prop_tabs_enum(settings, "mode")
        layout.prop(settings, "mode", icon_only=True, expand=True)
        layout.prop_enum(settings, "mode", "TWO", text="Just 'Two'")
        layout.prop(settings, "scene_object")

    @staticmethod
    def draw_strings(context, layout, settings):
        layout.prop(settings, "text")
        layout.prop(settings, "filepath")
        layout.prop(settings, "directory")
        layout.prop(settings, "secret")
        layout.prop_search(settings, "search_name", context.scene, "objects")

    @staticmethod
    def draw_datablocks(context, layout, settings):
        layout.prop(settings, "target")
        layout.template_ID(context.scene, "world", new="world.new")

    @staticmethod
    def draw_progress(context, layout, settings):
        layout.progress(factor=settings.factor, type="BAR", text=f"{settings.factor:.0%} done")
        row = layout.row()
        row.progress(factor=settings.factor, type="RING")
        row.label(text="Drag Factor under Numbers")

    @staticmethod
    def draw_layouts(context, layout, settings):
        split = layout.split(factor=0.3)
        split.label(text="split")
        split.prop(settings, "count", text="")

        box = layout.box()
        box.label(text="A box", icon="SNAP_VOLUME")
        box.prop(settings, "toggle")

        grid = layout.grid_flow(columns=3, even_columns=True, align=True)
        for index in range(6):
            grid.operator("template.hello", text=f"Grid {index + 1}")

        # Property split: label on the left, widget on the right, keyframe dot beside it.
        column = layout.column()
        column.use_property_split = True
        column.use_property_decorate = True
        column.prop(settings, "factor")
        column.prop(settings, "distance")

        heading = layout.column(heading="Heading")
        heading.prop(settings, "toggle", text="Option")

    @staticmethod
    def draw_menus(context, layout, settings):
        layout.menu("VIEW3D_MT_add", text="A built-in menu", icon="ADD")
        if registered("TEMPLATE_MT_main"):
            layout.menu("TEMPLATE_MT_main", text="This extension's menu")
        if registered("TEMPLATE_PT_popover"):
            layout.popover("TEMPLATE_PT_popover", text="A popover")
        if registered("TEMPLATE_MT_pie"):
            layout.operator("wm.call_menu_pie", text="Open the Pie").name = "TEMPLATE_MT_pie"


class TEMPLATE_UL_items(UIList):
    """How each row of the list draws. filter_name search and sorting come for free."""

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.prop(item, "name", text="", emboss=False, icon="DOT")
        row.prop(item, "value", text="")


class TEMPLATE_PT_list(SidebarPanel, Panel):
    bl_label = "A List"
    bl_parent_id = "TEMPLATE_PT_sidebar"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        settings = context.scene.template
        row = self.layout.row()
        row.template_list(
            "TEMPLATE_UL_items", "", settings, "items", settings, "active_index", rows=4
        )
        buttons = row.column(align=True)
        buttons.operator("template.item_add", text="", icon="ADD")
        buttons.operator("template.item_remove", text="", icon="REMOVE")


class TEMPLATE_PT_extras(SidebarPanel, Panel):
    bl_label = "Viewport Extras"
    bl_parent_id = "TEMPLATE_PT_sidebar"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        # A property in the header: the checkbox beside the panel's title.
        self.layout.prop(context.scene.template, "show_overlay", text="")

    def draw(self, context):
        settings = context.scene.template
        layout = self.layout
        layout.active = settings.show_overlay
        layout.label(text="The header checkbox draws viewport text", icon="INFO")
        layout.prop(settings, "color", text="Text Colour")
        layout.separator()
        layout.prop(settings, "show_gizmo")
        layout.prop(settings, "gizmo_value")


class TEMPLATE_PT_status(SidebarPanel, Panel):
    bl_label = "Status"
    bl_parent_id = "TEMPLATE_PT_sidebar"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        from . import handlers
        from .operators import preferences

        layout = self.layout
        if handlers.is_registered():
            counts = handlers.counts()
            layout.label(text=f"Depsgraph updates: {counts['depsgraph']}", icon="TIME")
            layout.label(text=f"Files loaded: {counts['loads']}", icon="FILE_BLEND")
        prefs = preferences(context)
        if prefs is not None:
            layout.label(text=f"Greeting preference: {prefs.greeting!r}", icon="PREFERENCES")


classes = (
    TEMPLATE_PT_sidebar,
    TEMPLATE_PT_widgets,
    TEMPLATE_UL_items,
    TEMPLATE_PT_list,
    TEMPLATE_PT_extras,
    TEMPLATE_PT_status,
)
register, unregister = bpy.utils.register_classes_factory(classes)
