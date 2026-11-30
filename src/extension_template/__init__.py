"""Extension Template: a starting point for Blender extensions.

Blender reads the extension's metadata from ``blender_manifest.toml``; there is no
``bl_info`` here. Blender calls ``register()`` when the extension is enabled and
``unregister()`` when it is disabled.

The code is two layers:

* **Core**, always registered: the settings every example reads (``properties``) and the
  actions they call (``operators``).
* **Examples**, one module each, showing one place an extension can appear in Blender.
  Each owns its operators, UI and hooks, and depends on nothing but the core. So removing
  one is removing its line from ``EXAMPLES`` below, and then deleting the file. The tests
  register every example on its own to keep that true.
"""

from __future__ import annotations

from . import (
    handlers,
    operators,
    preferences,
    properties,
    ui_editor_sidebars,
    ui_gizmo,
    ui_header,
    ui_menus,
    ui_nodes,
    ui_overlay,
    ui_pie,
    ui_popups,
    ui_properties_editor,
    ui_sidebar,
    ui_tool,
)

#: Registered first, unregistered last. Every example needs these.
CORE = (
    properties,  # scene.template: one property of every kind the UI can draw
    operators,  # fit plane (NumPy / mathutils), compare them, say hello, list rows
)

#: One line per example. Comment a line out and that example is gone.
EXAMPLES = (
    preferences,  # Edit > Preferences > Add-ons > Extension Template
    handlers,  # app handlers: depsgraph updates and file loads, counted
    ui_sidebar,  # 3D Viewport > Sidebar (N) > Template: every widget type
    ui_properties_editor,  # Properties editor: a panel in each tab
    ui_editor_sidebars,  # a sidebar tab in the other editors
    ui_menus,  # Template menu, Object / Add / right-click / File / Help menus
    ui_header,  # 3D Viewport and Node Editor headers, and the status bar
    ui_popups,  # dialogs, confirmations, messages, reports, progress, a popover
    ui_pie,  # a pie menu on Ctrl+Shift+Alt+T
    ui_nodes,  # Geometry Nodes, Shader and Compositor: groups, a modifier, a node tool
    ui_tool,  # a tool in the 3D Viewport toolbar
    ui_gizmo,  # an arrow gizmo on the active object
    ui_overlay,  # text drawn into the 3D Viewport
)


def register() -> None:
    for module in CORE + EXAMPLES:
        module.register()


def unregister() -> None:
    for module in reversed(CORE + EXAMPLES):
        module.unregister()
