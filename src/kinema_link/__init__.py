"""Publish and subscribe to ROS messages in Blender with Zenoh."""

import bpy

from . import properties, runtime, ui


def register():
    for cls in (*properties.CLASSES, *ui.CLASSES):
        bpy.utils.register_class(cls)
    bpy.types.Scene.kinema_link = bpy.props.PointerProperty(type=properties.KinemaLinkSettings)
    runtime.register()


def unregister():
    try:
        runtime.unregister()
    finally:
        del bpy.types.Scene.kinema_link
        for cls in reversed((*properties.CLASSES, *ui.CLASSES)):
            bpy.utils.unregister_class(cls)
