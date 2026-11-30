"""Menus: the extension's own menu, and entries added to Blender's.

An add-on adds to a built-in menu by appending (or prepending) a draw function to that
menu's class. ``HOOKS`` lists every one used here; ``unregister`` removes them again, which
is what keeps a disabled add-on from leaving entries behind.

Also here, because only menus call them:

* ``template.add_pyramid``, under Add > Mesh. It uses ``AddObjectHelper``, so it gets
  Blender's Align / Location / Rotation options in its redo panel for free.
* ``template.export_names`` and ``template.import_names``, under File > Export and Import.
  They use ``ExportHelper`` and ``ImportHelper``: the file browser, the extension filter,
  and a ``draw()`` that fills the browser's sidebar.
"""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, FloatProperty, StringProperty
from bpy.types import Menu, Operator
from bpy_extras.io_utils import ExportHelper, ImportHelper
from bpy_extras.object_utils import AddObjectHelper, object_data_add

#: Where Help > Extension Template goes. Change it with the manifest's `website`.
WEBSITE = "https://github.com/ebgenius/blender-extension-template"


# --------------------------------------------------------------------------------------
# operators only menus call
# --------------------------------------------------------------------------------------
class TEMPLATE_OT_add_pyramid(Operator, AddObjectHelper):
    """Add a four-sided pyramid"""

    bl_idname = "template.add_pyramid"
    bl_label = "Template Pyramid"
    bl_options = {"REGISTER", "UNDO"}

    size: FloatProperty(name="Size", default=2.0, min=0.01, subtype="DISTANCE", unit="LENGTH")
    height: FloatProperty(name="Height", default=1.5, min=0.01, subtype="DISTANCE", unit="LENGTH")

    def execute(self, context):
        half = self.size / 2.0
        vertices = [(-half, -half, 0.0), (half, -half, 0.0), (half, half, 0.0),
                    (-half, half, 0.0), (0.0, 0.0, self.height)]
        faces = [(3, 2, 1, 0), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)]
        mesh = bpy.data.meshes.new("Pyramid")
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        object_data_add(context, mesh, operator=self)
        return {"FINISHED"}


class TEMPLATE_OT_export_names(Operator, ExportHelper):
    """Write the names of the selected objects to a text file, one per line"""

    bl_idname = "template.export_names"
    bl_label = "Export Object Names"

    filename_ext = ".txt"
    filter_glob: StringProperty(default="*.txt", options={"HIDDEN"})
    selected_only: BoolProperty(name="Selected Only", default=True)

    def draw(self, context):
        # Drawn in the file browser's sidebar.
        self.layout.prop(self, "selected_only")

    def execute(self, context):
        objects = context.selected_objects if self.selected_only else context.scene.objects
        names = [obj.name for obj in objects]
        with open(self.filepath, "w", encoding="utf-8") as handle:
            handle.write("".join(f"{name}\n" for name in names))
        self.report({"INFO"}, f"Wrote {len(names)} names to {self.filepath}")
        return {"FINISHED"}


class TEMPLATE_OT_import_names(Operator, ImportHelper):
    """Read a text file of names and add an Empty for each"""

    bl_idname = "template.import_names"
    bl_label = "Import Object Names"
    bl_options = {"REGISTER", "UNDO"}

    filename_ext = ".txt"
    filter_glob: StringProperty(default="*.txt", options={"HIDDEN"})
    spacing: FloatProperty(name="Spacing", default=1.0, min=0.0, subtype="DISTANCE")

    def draw(self, context):
        self.layout.prop(self, "spacing")

    def execute(self, context):
        with open(self.filepath, encoding="utf-8") as handle:
            names = [line.strip() for line in handle if line.strip()]
        for index, name in enumerate(names):
            empty = bpy.data.objects.new(name, None)
            empty.location.x = index * self.spacing
            context.collection.objects.link(empty)
        self.report({"INFO"}, f"Added {len(names)} Empties")
        return {"FINISHED"}


# --------------------------------------------------------------------------------------
# the extension's own menus
# --------------------------------------------------------------------------------------
class TEMPLATE_MT_main(Menu):
    bl_idname = "TEMPLATE_MT_main"
    bl_label = "Template"

    def draw(self, context):
        layout = self.layout
        layout.operator("template.hello", icon="INFO")
        layout.separator()
        # One entry per item of the operator's enum property.
        layout.operator_enum("template.fit_plane", "method")
        layout.operator("template.compare_fits", icon="TEXT")
        layout.separator()
        layout.menu("TEMPLATE_MT_more")


class TEMPLATE_MT_more(Menu):
    bl_idname = "TEMPLATE_MT_more"
    bl_label = "More"

    def draw(self, context):
        layout = self.layout
        layout.label(text="A submenu", icon="INFO")
        layout.operator("template.add_pyramid", icon="MESH_CONE")
        layout.operator("wm.url_open", text="Website", icon="URL").url = WEBSITE


# --------------------------------------------------------------------------------------
# entries added to Blender's menus
# --------------------------------------------------------------------------------------
def draw_topbar(self, context):
    """Top bar, beside File Edit Render Window Help."""
    self.layout.menu("TEMPLATE_MT_main")


def draw_object_menu(self, context):
    """3D Viewport > Object."""
    self.layout.separator()
    self.layout.menu("TEMPLATE_MT_main")


def draw_add_mesh(self, context):
    """3D Viewport > Add > Mesh, and Shift+A."""
    self.layout.operator("template.add_pyramid", icon="MESH_CONE")


def draw_fit_plane(self, context):
    """Right-click menus, in Object mode and in mesh Edit mode."""
    self.layout.separator()
    self.layout.operator_enum("template.fit_plane", "method")


def draw_outliner(self, context):
    """Outliner > right-click an object."""
    self.layout.operator("template.hello", icon="INFO")


def draw_import(self, context):
    self.layout.operator("template.import_names", text="Object Names (.txt)")


def draw_export(self, context):
    self.layout.operator("template.export_names", text="Object Names (.txt)")


def draw_help(self, context):
    self.layout.operator("wm.url_open", text="Extension Template", icon="URL").url = WEBSITE


def draw_anywhere(self, context):
    """The same one entry, added to a menu in several other editors."""
    self.layout.separator()
    self.layout.operator("template.hello", text="Template: Say Hello", icon="INFO")


#: (Blender's menu class, draw function). Each is appended at register time.
HOOKS = (
    ("TOPBAR_MT_editor_menus", draw_topbar),
    ("VIEW3D_MT_object", draw_object_menu),
    ("VIEW3D_MT_mesh_add", draw_add_mesh),
    ("VIEW3D_MT_object_context_menu", draw_fit_plane),
    ("VIEW3D_MT_edit_mesh_context_menu", draw_fit_plane),
    ("OUTLINER_MT_object", draw_outliner),
    ("TOPBAR_MT_file_import", draw_import),
    ("TOPBAR_MT_file_export", draw_export),
    ("TOPBAR_MT_help", draw_help),
    # Other editors' menus: Image > Image, Text > Text, Sequencer > Add, Graph Editor >
    # Key, Dope Sheet > Key.
    ("IMAGE_MT_image", draw_anywhere),
    ("TEXT_MT_text", draw_anywhere),
    ("SEQUENCER_MT_add", draw_anywhere),
    ("GRAPH_MT_key", draw_anywhere),
    ("DOPESHEET_MT_key", draw_anywhere),
)

classes = (
    TEMPLATE_OT_add_pyramid,
    TEMPLATE_OT_export_names,
    TEMPLATE_OT_import_names,
    TEMPLATE_MT_main,
    TEMPLATE_MT_more,
)
_register_classes, _unregister_classes = bpy.utils.register_classes_factory(classes)


def register() -> None:
    _register_classes()
    for menu, draw in HOOKS:
        getattr(bpy.types, menu).append(draw)


def unregister() -> None:
    for menu, draw in reversed(HOOKS):
        getattr(bpy.types, menu).remove(draw)
    _unregister_classes()
