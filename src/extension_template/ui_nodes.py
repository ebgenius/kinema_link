"""Node editors: Geometry Nodes, Shader and Compositor.

Python cannot add new *built-in* nodes to these editors, but it can build **node groups**
from existing nodes, and that is what an add-on ships. This module shows the places a
node group can reach:

* **Add menu** of any node editor (Shift+A): ``template.add_node_group`` inserts a small
  group suited to the tree being edited.
* **A Geometry Nodes modifier**: ``template.add_geometry_nodes`` puts a group that lifts
  the mesh by the Offset setting on the active object.
* **A node tool**: ``template.create_node_tool`` marks a Geometry Nodes group as a tool.
  It then appears in the 3D Viewport's Object menu, under Unassigned, and runs on the
  selection like any operator.
* **The Node Editor sidebar**: a Template tab whose contents follow the tree type.

The groups are built with ``node_group.interface`` for the sockets and ``nodes.new`` for
the contents. That is the same API for all three tree types.
"""

from __future__ import annotations

import bpy
from bpy.types import Operator, Panel

#: Tree type -> the node that holds a group of that type.
GROUP_NODES = {
    "GeometryNodeTree": "GeometryNodeGroup",
    "ShaderNodeTree": "ShaderNodeGroup",
    "CompositorNodeTree": "CompositorNodeGroup",
}
GROUP_NAMES = {
    "GeometryNodeTree": "Template Offset",
    "ShaderNodeTree": "Template Double",
    "CompositorNodeTree": "Template Double",
}


def _offset_group(group) -> None:
    """Geometry in, lifted by Offset along Z, Geometry out."""
    interface = group.interface
    interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    offset = interface.new_socket("Offset", in_out="INPUT", socket_type="NodeSocketFloat")
    offset.default_value = 0.5
    interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")

    nodes, links = group.nodes, group.links
    group_in = nodes.new("NodeGroupInput")
    combine = nodes.new("ShaderNodeCombineXYZ")
    set_position = nodes.new("GeometryNodeSetPosition")
    group_out = nodes.new("NodeGroupOutput")
    for x, node in enumerate((group_in, combine, set_position, group_out)):
        node.location = (x * 220.0, 0.0)

    links.new(group_in.outputs["Geometry"], set_position.inputs["Geometry"])
    links.new(group_in.outputs["Offset"], combine.inputs["Z"])
    links.new(combine.outputs["Vector"], set_position.inputs["Offset"])
    links.new(set_position.outputs["Geometry"], group_out.inputs["Geometry"])


def _double_group(group) -> None:
    """Value in, times two, Value out: the smallest group every tree type can hold."""
    interface = group.interface
    interface.new_socket("Value", in_out="INPUT", socket_type="NodeSocketFloat")
    interface.new_socket("Value", in_out="OUTPUT", socket_type="NodeSocketFloat")

    nodes, links = group.nodes, group.links
    group_in = nodes.new("NodeGroupInput")
    math = nodes.new("ShaderNodeMath")
    math.operation = "MULTIPLY"
    math.inputs[1].default_value = 2.0
    group_out = nodes.new("NodeGroupOutput")
    for x, node in enumerate((group_in, math, group_out)):
        node.location = (x * 220.0, 0.0)

    links.new(group_in.outputs["Value"], math.inputs[0])
    links.new(math.outputs["Value"], group_out.inputs["Value"])


def example_group(tree_type: str):
    """This file's example group for ``tree_type``, built the first time it is asked for."""
    name = GROUP_NAMES[tree_type]
    group = bpy.data.node_groups.get(name)
    if group is None or group.bl_idname != tree_type:
        group = bpy.data.node_groups.new(name, tree_type)
        (_offset_group if tree_type == "GeometryNodeTree" else _double_group)(group)
    return group


def insert_group(tree, location=(0.0, 0.0)):
    """Add a node holding the example group to ``tree``, selected and nothing else."""
    for node in tree.nodes:
        node.select = False
    node = tree.nodes.new(GROUP_NODES[tree.bl_idname])
    node.node_tree = example_group(tree.bl_idname)
    node.location = location
    node.select = True
    tree.nodes.active = node
    return node


def _editing(context):
    """The tree the node editor is showing, if it is one of ours."""
    space = context.space_data
    if space is None or space.type != "NODE_EDITOR" or space.edit_tree is None:
        return None
    return space.edit_tree if space.edit_tree.bl_idname in GROUP_NODES else None


class TEMPLATE_OT_add_node_group(Operator):
    """Insert the template's example node group into the tree being edited"""

    bl_idname = "template.add_node_group"
    bl_label = "Template Group"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return _editing(context) is not None

    def execute(self, context):
        node = insert_group(_editing(context), context.space_data.cursor_location)
        self.report({"INFO"}, f"Added '{node.node_tree.name}'")
        return {"FINISHED"}


class TEMPLATE_OT_add_geometry_nodes(Operator):
    """Add a Geometry Nodes modifier that lifts the mesh by the Offset setting"""

    bl_idname = "template.add_geometry_nodes"
    bl_label = "Add Offset Modifier"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.type == "MESH"

    def execute(self, context):
        group = example_group("GeometryNodeTree")
        modifier = context.active_object.modifiers.new("Template Offset", "NODES")
        modifier.node_group = group
        # The modifier's inputs are keyed by the socket's identifier ("Socket_1"), not its
        # name. Since Blender 5.0 they live under properties.inputs, each with a .value;
        # before that they were ID properties, set as modifier["Socket_1"].
        socket = group.interface.items_tree["Offset"]
        getattr(modifier.properties.inputs, socket.identifier).value = context.scene.template.offset
        self.report({"INFO"}, f"Added a '{group.name}' modifier")
        return {"FINISHED"}


class TEMPLATE_OT_create_node_tool(Operator):
    """Make a Geometry Nodes group that appears as a tool in the 3D Viewport's Object menu"""

    bl_idname = "template.create_node_tool"
    bl_label = "Create Node Tool"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        group = bpy.data.node_groups.new("Template Lift Tool", "GeometryNodeTree")
        _offset_group(group)
        group.is_tool = True
        group.is_modifier = False
        # Which modes and object types the tool is offered for.
        group.is_mode_object = True
        group.is_type_mesh = True
        self.report({"INFO"}, f"'{group.name}' is in Object > Unassigned")
        return {"FINISHED"}


class TEMPLATE_PT_node_editor(Panel):
    bl_label = "Template Nodes"
    bl_space_type = "NODE_EDITOR"
    bl_region_type = "UI"
    bl_category = "Template"

    @classmethod
    def poll(cls, context):
        return _editing(context) is not None

    def draw(self, context):
        layout = self.layout
        tree = _editing(context)
        layout.label(text=f"Editing a {tree.bl_label}", icon="NODETREE")
        layout.operator("template.add_node_group", icon="ADD")
        if tree.bl_idname == "GeometryNodeTree":
            layout.separator()
            layout.prop(context.scene.template, "offset")
            layout.operator("template.add_geometry_nodes", icon="MODIFIER")
            layout.operator("template.create_node_tool", icon="TOOL_SETTINGS")


def draw_add_menu(self, context):
    """Every node editor's Add menu (Shift+A)."""
    self.layout.separator()
    self.layout.operator("template.add_node_group", icon="NODETREE")


classes = (
    TEMPLATE_OT_add_node_group,
    TEMPLATE_OT_add_geometry_nodes,
    TEMPLATE_OT_create_node_tool,
    TEMPLATE_PT_node_editor,
)
_register_classes, _unregister_classes = bpy.utils.register_classes_factory(classes)


def register() -> None:
    _register_classes()
    bpy.types.NODE_MT_add.append(draw_add_menu)


def unregister() -> None:
    bpy.types.NODE_MT_add.remove(draw_add_menu)
    _unregister_classes()
