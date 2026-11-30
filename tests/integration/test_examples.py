"""The examples do what they say, inside Blender."""

from __future__ import annotations

import pytest

from ..conftest import load, requires_bpy

pytestmark = requires_bpy


def _points_on_plane(normal, noise=0.0, count=12):
    """World-space points on a tilted plane, as plain tuples."""
    import random

    from mathutils import Vector

    normal = Vector(normal).normalized()
    u = normal.orthogonal().normalized()
    v = Vector(normal.cross(u))  # cross() is stubbed as possibly 2D, a float
    origin = (0.5, -1.0, 2.0)
    rng = random.Random(1)
    points = []
    for a in range(count):
        for b in range(count):
            off = rng.uniform(-noise, noise)
            point = (origin[i] + a * u[i] + b * v[i] + off * normal[i] for i in range(3))
            points.append(tuple(point))
    return points


def _mesh_object(name, points, selected=None):
    import bpy

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], [])
    mesh.update()
    for index, vertex in enumerate(mesh.vertices):
        vertex.select = bool(selected[index]) if selected is not None else False
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    for other in bpy.context.scene.objects:
        other.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    return obj


class TestPlaneFit:
    def test_numpy_and_mathutils_agree(self, clean_scene):
        geometry = load("geometry")
        obj = _mesh_object("Tilted", _points_on_plane((1.0, -2.0, 3.0), noise=0.02))
        numpy_fit = geometry.fit(obj, "NUMPY")
        mathutils_fit = geometry.fit(obj, "MATHUTILS")
        # mathutils is single precision, so ~1e-7 is as close as it can get.
        assert numpy_fit.normal.angle(mathutils_fit.normal) < 1e-5
        assert (numpy_fit.centroid - mathutils_fit.centroid).length < 1e-5
        assert numpy_fit.rms == pytest.approx(mathutils_fit.rms, rel=1e-4)

    def test_mathutils_finds_an_exact_plane(self, addon):
        """No noise makes the covariance singular, which inverse iteration must survive."""
        from mathutils import Vector

        plane_mathutils = load("core.plane_mathutils")
        normal = Vector((2.0, 1.0, -1.0)).normalized()
        _, fitted = plane_mathutils.fit_plane(_points_on_plane(normal))
        assert abs(fitted.dot(normal)) == pytest.approx(1.0, abs=1e-6)

    def test_mathutils_refuses_a_line(self, addon):
        plane_mathutils = load("core.plane_mathutils")
        with pytest.raises(ValueError, match="line"):
            plane_mathutils.fit_plane([(t, 2.0 * t, -t) for t in range(6)])

    def test_only_selected_vertices_count(self, clean_scene):
        """Two planes; the selection picks which one is fitted."""
        geometry = load("geometry")
        flat = [(x, y, 0.0) for x in range(4) for y in range(4)]
        wall = [(0.0, y, z + 1.0) for y in range(4) for z in range(4)]
        obj = _mesh_object("Two", flat + wall, selected=[1] * len(flat) + [0] * len(wall))
        for method in ("NUMPY", "MATHUTILS"):
            assert abs(geometry.fit(obj, method).normal.z) == pytest.approx(1.0, abs=1e-6)

    def test_the_operator_marks_the_plane(self, clean_scene):
        import bpy
        from mathutils import Vector

        normal = Vector((0.0, 1.0, 1.0)).normalized()
        obj = _mesh_object("Tilted", _points_on_plane(normal))
        assert bpy.ops.template.fit_plane(method="MATHUTILS") == {"FINISHED"}
        marker = bpy.data.objects[f"{obj.name} plane"]
        z_axis = marker.rotation_euler.to_matrix() @ Vector((0.0, 0.0, 1.0))
        assert abs(z_axis.dot(normal)) == pytest.approx(1.0, abs=1e-6)

    def test_the_comparison_is_a_table(self, clean_scene):
        """Also proves the bundled tabulate imports inside Blender."""
        import bpy

        _mesh_object("Tilted", _points_on_plane((1.0, 1.0, 1.0), noise=0.01))
        assert bpy.ops.template.compare_fits() == {"FINISHED"}
        report = bpy.data.texts["Template Report"].as_string()
        assert "numpy" in report and "mathutils" in report
        assert "RMS distance" in report and "agree to" in report


class TestOperators:
    def test_hello(self, addon):
        import bpy

        assert bpy.ops.template.hello("EXEC_DEFAULT", message="from a test") == {"FINISHED"}

    def test_the_preference_is_read(self, addon):
        import bpy

        operators = load("operators")
        assert operators.preferences(bpy.context).greeting == "Hello"

    def test_list_rows(self, addon):
        import bpy

        settings = bpy.context.scene.template
        settings.items.clear()
        bpy.ops.template.item_add()
        bpy.ops.template.item_add()
        assert [item.name for item in settings.items] == ["Item 1", "Item 2"]
        bpy.ops.template.item_remove()
        assert len(settings.items) == 1

    def test_add_pyramid(self, clean_scene):
        import bpy

        assert bpy.ops.template.add_pyramid(size=2.0, height=3.0) == {"FINISHED"}
        mesh = bpy.context.active_object.data
        assert (len(mesh.vertices), len(mesh.polygons)) == (5, 5)
        assert max(v.co.z for v in mesh.vertices) == pytest.approx(3.0)

    def test_export_then_import_names(self, clean_scene, tmp_path):
        import bpy

        for name in ("Alpha", "Beta"):
            empty = bpy.data.objects.new(name, None)
            bpy.context.scene.collection.objects.link(empty)
            empty.select_set(True)
        path = tmp_path / "names.txt"
        assert bpy.ops.template.export_names(filepath=str(path)) == {"FINISHED"}
        assert sorted(path.read_text(encoding="utf-8").split()) == ["Alpha", "Beta"]

        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj)
        assert bpy.ops.template.import_names(filepath=str(path)) == {"FINISHED"}
        assert sorted(obj.name for obj in bpy.data.objects) == ["Alpha", "Beta"]

    def test_popup_operators_run(self, addon):
        import bpy

        assert bpy.ops.template.progress() == {"FINISHED"}
        assert bpy.ops.template.confirm("EXEC_DEFAULT") == {"FINISHED"}
        assert bpy.ops.template.dialog("EXEC_DEFAULT", amount=0.25) == {"FINISHED"}
        assert bpy.ops.template.report(level="WARNING") == {"FINISHED"}
        with pytest.raises(RuntimeError, match="error from the extension template"):
            bpy.ops.template.report(level="ERROR")

    def test_drop_marker(self, clean_scene):
        import bpy

        bpy.ops.template.drop_marker("EXEC_DEFAULT", location=(1.0, 2.0, 3.0))
        assert tuple(bpy.data.objects["Marker"].location) == pytest.approx((1.0, 2.0, 3.0))

    def test_handlers_count_updates(self, clean_scene):
        import bpy

        handlers = load("handlers")
        before = handlers.counts()["depsgraph"]
        obj = _mesh_object("Moved", [(0, 0, 0), (1, 0, 0), (0, 1, 0)])
        obj.location.x = 5.0
        bpy.context.view_layer.update()
        assert handlers.counts()["depsgraph"] > before


class TestNodes:
    @pytest.mark.parametrize(
        "tree_type", ["GeometryNodeTree", "ShaderNodeTree", "CompositorNodeTree"]
    )
    def test_a_group_goes_into_every_tree_type(self, clean_scene, tree_type):
        import bpy

        ui_nodes = load("ui_nodes")
        tree = bpy.data.node_groups.new("Host", tree_type)
        node = ui_nodes.insert_group(tree, (100.0, 50.0))
        assert node.bl_idname == ui_nodes.GROUP_NODES[tree_type]
        assert node.node_tree.bl_idname == tree_type
        assert tuple(node.location) == pytest.approx((100.0, 50.0))
        assert tree.nodes.active == node

    def test_the_modifier_lifts_the_mesh(self, clean_scene):
        import bpy

        bpy.context.scene.template.offset = 0.75
        obj = _mesh_object("Lifted", [(0, 0, 0), (1, 0, 0), (0, 1, 0)])
        assert bpy.ops.template.add_geometry_nodes() == {"FINISHED"}
        evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        heights = {round(v.co.z, 6) for v in evaluated.to_mesh().vertices}
        evaluated.to_mesh_clear()
        assert heights == {0.75}

    def test_the_node_tool_is_a_tool(self, clean_scene):
        import bpy

        assert bpy.ops.template.create_node_tool() == {"FINISHED"}
        group = bpy.data.node_groups["Template Lift Tool"]
        assert group.is_tool and not group.is_modifier

