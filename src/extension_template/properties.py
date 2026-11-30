"""The extension's settings: one property of every kind Blender can draw.

Stored on the scene as ``context.scene.template``, so they are saved with the .blend and
undoable. Each type below turns into a different widget in the sidebar showcase
(``ui_sidebar.py``):

==========================  ======================================================
Property                    Widget
==========================  ======================================================
BoolProperty                checkbox, toggle button, icon toggle
IntProperty                 number field, slider
FloatProperty (subtypes)    factor slider, percentage, angle, distance with units
FloatVectorProperty         XYZ fields, colour swatch and picker
EnumProperty                dropdown, expanded buttons, tabs, dynamic items
StringProperty (subtypes)   text field, file path, folder path, password
PointerProperty             datablock picker, filtered by a poll function
CollectionProperty          a list, drawn with a UIList
==========================  ======================================================
"""

from __future__ import annotations

import math

import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import PropertyGroup

from .geometry import METHOD_ITEMS


class TEMPLATE_PG_item(PropertyGroup):
    """One row of the example list. ``name`` is what the UIList filters on."""

    name: StringProperty(name="Name", default="Item")
    value: FloatProperty(name="Value", default=0.0)


def _is_mesh(self, obj) -> bool:
    """Poll for the pointer property: only meshes can be picked."""
    return obj.type == "MESH"


#: Dynamic enum items must stay referenced from Python, or Blender reads freed strings.
_object_items_cache: list[tuple[str, str, str]] = []


def _object_items(self, context):
    """Items computed every time the dropdown opens: the scene's objects."""
    _object_items_cache[:] = [
        (obj.name, obj.name, f"The {obj.type.lower()} called {obj.name}")
        for obj in (context.scene.objects if context and context.scene else ())
    ] or [("NONE", "No objects", "The scene is empty")]
    return _object_items_cache


class TEMPLATE_PG_settings(PropertyGroup):
    # --- booleans -------------------------------------------------------------------
    toggle: BoolProperty(name="Toggle", description="A plain boolean", default=True)
    show_overlay: BoolProperty(
        name="Viewport Text",
        description="Draw a line of text in the 3D viewport (ui_overlay.py)",
        default=False,
    )
    show_gizmo: BoolProperty(
        name="Gizmo",
        description="Show an arrow on the active object that drags Gizmo Value (ui_gizmo.py)",
        default=False,
    )

    # --- numbers --------------------------------------------------------------------
    count: IntProperty(name="Count", default=3, min=0, max=10)
    factor: FloatProperty(name="Factor", default=0.5, min=0.0, max=1.0, subtype="FACTOR")
    percentage: FloatProperty(
        name="Percentage", default=50.0, min=0.0, max=100.0, subtype="PERCENTAGE"
    )
    angle: FloatProperty(name="Angle", default=math.radians(45.0), subtype="ANGLE")
    distance: FloatProperty(name="Distance", default=1.0, subtype="DISTANCE", unit="LENGTH")
    gizmo_value: FloatProperty(name="Gizmo Value", description="Dragged by the gizmo", default=1.0)
    offset: FloatProperty(
        name="Offset",
        description="How far the Geometry Nodes example lifts the mesh",
        default=0.5,
        subtype="DISTANCE",
        unit="LENGTH",
    )

    # --- vectors and colour ---------------------------------------------------------
    vector: FloatVectorProperty(name="Vector", size=3, subtype="XYZ")
    color: FloatVectorProperty(
        name="Colour", size=4, subtype="COLOR", min=0.0, max=1.0, default=(0.9, 0.45, 0.1, 1.0)
    )

    # --- enums ----------------------------------------------------------------------
    method: EnumProperty(name="Method", items=METHOD_ITEMS, default="NUMPY")
    mode: EnumProperty(
        name="Mode",
        items=[
            ("ONE", "One", "The first choice", "KEYTYPE_KEYFRAME_VEC", 0),
            ("TWO", "Two", "The second choice", "KEYTYPE_BREAKDOWN_VEC", 1),
            ("THREE", "Three", "The third choice", "KEYTYPE_EXTREME_VEC", 2),
        ],
        default="ONE",
    )
    scene_object: EnumProperty(
        name="Object", description="Items built when the menu opens", items=_object_items
    )

    # --- text -----------------------------------------------------------------------
    text: StringProperty(name="Text", default="Hello")
    filepath: StringProperty(name="File", subtype="FILE_PATH")
    directory: StringProperty(name="Folder", subtype="DIR_PATH")
    secret: StringProperty(name="Secret", subtype="PASSWORD")
    search_name: StringProperty(name="Search", description="Pick an object by name")

    # --- datablocks and lists -------------------------------------------------------
    target: PointerProperty(
        name="Mesh", description="Only meshes can be picked", type=bpy.types.Object, poll=_is_mesh
    )
    items: CollectionProperty(type=TEMPLATE_PG_item)
    active_index: IntProperty(name="Active Item", default=0)


classes = (TEMPLATE_PG_item, TEMPLATE_PG_settings)
_register_classes, _unregister_classes = bpy.utils.register_classes_factory(classes)


def register() -> None:
    _register_classes()
    bpy.types.Scene.template = PointerProperty(type=TEMPLATE_PG_settings)


def unregister() -> None:
    del bpy.types.Scene.template
    _unregister_classes()
