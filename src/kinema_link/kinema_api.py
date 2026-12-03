"""Discover Kinema's public API in whichever extension repository is enabled."""

from importlib import import_module

import bpy


def find():
    for name in bpy.context.preferences.addons.keys():
        if name.rpartition(".")[2] == "kinema":
            try:
                api = import_module(name + ".api")
            except ImportError as error:
                raise ValueError(f"Could not load the Kinema public API: {error}") from error
            if getattr(api, "VERSION", (0,))[0] == 1:
                return api
    raise ValueError("Enable Kinema with public API version 1 to use rig channels")
