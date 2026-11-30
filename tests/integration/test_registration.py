"""Registration: everything registers, each example alone, and unregistering is clean."""

from __future__ import annotations

import ast

import pytest

from ..conftest import ADDON_DIR, EXTENSION_MODULE, requires_bpy

pytestmark = requires_bpy


def _menu_hooks(addon):
    """Every (Blender class, draw function) an example appends."""
    hooks = []
    for module in addon.EXAMPLES:
        hooks += list(getattr(module, "HOOKS", ()))
    hooks.append(("VIEW3D_HT_header", addon.ui_popups.draw_header_popover))
    hooks.append(("NODE_MT_add", addon.ui_nodes.draw_add_menu))
    return hooks


def _appended(class_name: str) -> list:
    import bpy

    return list(getattr(bpy.types, class_name)._dyn_ui_initialize())


def _pie_keymap_items():
    import bpy

    keyconfig = bpy.context.window_manager.keyconfigs.addon
    keymap = keyconfig.keymaps.get("3D View") if keyconfig else None
    return [
        item for item in (keymap.keymap_items if keymap else ())
        if item.idname == "wm.call_menu_pie" and item.properties.name == "TEMPLATE_MT_pie"
    ]


def _registered(cls) -> bool:
    """Blender sets bl_rna on a class when it registers it, and removes it again after.
    Works for every kind; a gizmo group has neither an is_registered nor a bpy.types entry."""
    return "bl_rna" in cls.__dict__


def _classes(addon):
    """Every class the extension registers."""
    modules = addon.CORE + addon.EXAMPLES
    return [cls for module in modules for cls in getattr(module, "classes", ())]


def test_every_example_is_registered(addon):
    import bpy

    classes = _classes(addon)
    assert len(classes) > 40, "precondition: the modules list their classes"
    assert [cls.__name__ for cls in classes if not _registered(cls)] == []
    assert "template" in bpy.types.Scene.bl_rna.properties
    for class_name, draw in _menu_hooks(addon):
        assert draw in _appended(class_name), (class_name, draw.__name__)
    assert len(_pie_keymap_items()) == 1


@pytest.fixture
def disabled(addon):
    """The extension switched off for the test, and back on after it."""
    import addon_utils

    addon_utils.disable(EXTENSION_MODULE)
    yield addon
    addon_utils.enable(EXTENSION_MODULE, default_set=True, persistent=True)


def test_disabling_leaves_nothing_behind(disabled):
    import bpy

    assert [cls.__name__ for cls in _classes(disabled) if _registered(cls)] == []
    assert "template" not in bpy.types.Scene.bl_rna.properties
    for class_name, draw in _menu_hooks(disabled):
        assert draw not in _appended(class_name), (class_name, draw.__name__)
    assert _pie_keymap_items() == []
    assert not disabled.handlers.is_registered()


def _example_names() -> list[str]:
    """The names in EXAMPLES, read from the source, so commenting one out needs no edit here."""
    tree = ast.parse((ADDON_DIR / "__init__.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.AnnAssign | ast.Assign):
            targets = [node.target] if isinstance(node, ast.AnnAssign) else node.targets
            if any(getattr(t, "id", None) == "EXAMPLES" for t in targets):
                return [element.id for element in node.value.elts]
    raise AssertionError("no EXAMPLES tuple in __init__.py")


@pytest.mark.parametrize("name", _example_names())
def test_each_example_works_alone(disabled, name):
    """Commenting out any other line of EXAMPLES leaves this one working."""
    module = getattr(disabled, name)
    assert module in disabled.EXAMPLES, "precondition: the source and the module agree"
    for core in disabled.CORE:
        core.register()
    try:
        module.register()
        module.unregister()
    finally:
        for core in reversed(disabled.CORE):
            core.unregister()
