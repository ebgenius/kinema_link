"""Read a mesh's vertices and fit a plane to them, both ways.

The two paths read vertices the way each library wants them:

* **NumPy** with ``foreach_get``: one call copies every coordinate into a flat array, with
  no Python loop. This is the idiom to reach for whenever NumPy meets Blender data.
* **mathutils** one vertex at a time, as ``Vector`` objects.

Both use the selected vertices, or every vertex when none is selected, in world space.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
from mathutils import Vector

from .core import plane_mathutils, plane_numpy

METHOD_ITEMS = [
    ("NUMPY", "NumPy", "Least squares with numpy.linalg.svd"),
    ("MATHUTILS", "mathutils", "The same fit with Blender's built-in maths only"),
]


@dataclass
class PlaneFit:
    method: str
    centroid: Vector
    normal: Vector
    rms: float
    points: int
    milliseconds: float


def positions_numpy(obj) -> np.ndarray:
    """World-space positions (N x 3) of the selected vertices, or all of them."""
    vertices = obj.data.vertices
    count = len(vertices)
    # float32, because that is how Blender stores coordinates; foreach_get wants the
    # buffer's type to match the property's.
    co = np.empty(count * 3, dtype=np.float32)
    vertices.foreach_get("co", co)
    co = co.reshape(count, 3).astype(np.float64)

    selected = np.empty(count, dtype=bool)
    vertices.foreach_get("select", selected)
    if selected.any():
        co = co[selected]

    matrix = np.array(obj.matrix_world)
    return co @ matrix[:3, :3].T + matrix[:3, 3]


def positions_mathutils(obj) -> list[Vector]:
    """The same points, as a list of ``mathutils.Vector``."""
    vertices = [v for v in obj.data.vertices if v.select] or list(obj.data.vertices)
    matrix = obj.matrix_world
    return [matrix @ v.co for v in vertices]


def fit(obj, method: str) -> PlaneFit:
    """Fit a plane to ``obj``'s vertices with NumPy or mathutils. Raises ValueError."""
    if obj.mode == "EDIT":
        # Edit mode keeps its own copy of the mesh; this writes it back so the selection
        # and positions read below are current.
        obj.update_from_editmode()

    started = time.perf_counter()
    if method == "NUMPY":
        points = positions_numpy(obj)
        centroid, normal = plane_numpy.fit_plane(points)
        rms = plane_numpy.rms_distance(points, centroid, normal)
        centroid, normal = Vector(centroid.tolist()), Vector(normal.tolist())
    else:
        points = positions_mathutils(obj)
        centroid, normal = plane_mathutils.fit_plane(points)
        rms = plane_mathutils.rms_distance(points, centroid, normal)
    elapsed = (time.perf_counter() - started) * 1000.0

    # A plane has two normals. Pick the one facing up, so both methods agree on the sign.
    if normal.z < 0.0 or (normal.z == 0.0 and normal.y < 0.0):
        normal = -normal
    return PlaneFit(method, centroid, normal.normalized(), rms, len(points), elapsed)
