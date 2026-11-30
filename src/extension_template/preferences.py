"""Add-on preferences: Edit > Preferences > Add-ons > Extension Template.

Stored in Blender's user preferences, not in the .blend, so they follow the user from file
to file. ``bl_idname`` must be the add-on's package name, which is what ``__package__`` is
here. The hello operator reads ``greeting``.
"""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import AddonPreferences


class TEMPLATE_AP_preferences(AddonPreferences):
    # The extension's module name, bl_ext.<repository>.<id>. Always set in a package;
    # the `or` is only for the type checker.
    bl_idname = __package__ or ""

    greeting: StringProperty(
        name="Greeting", description="How Say Hello starts its message", default="Hello"
    )
    show_tips: BoolProperty(name="Show Tips", default=True)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "greeting")
        layout.prop(self, "show_tips")
        if self.show_tips:
            layout.label(text="Saved with Blender, not with the .blend", icon="INFO")


classes = (TEMPLATE_AP_preferences,)
register, unregister = bpy.utils.register_classes_factory(classes)
