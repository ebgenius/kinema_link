"""Best-fit plane through a point cloud, with NumPy.

The kind of calculation people reach for NumPy for: a least-squares fit, solved with a
singular value decomposition. Centre the points; the plane's normal is then the direction
they vary *least* in, which is the last right-singular vector.

NumPy is not bundled with this extension and must never be: Blender ships its own copy,
and ``import numpy`` inside Blender gets that one. This module imports nothing from
Blender, so it also runs in the dev venv, where the unit tests call it directly.
"""

from __future__ import annotations

import numpy as np


def fit_plane(points) -> tuple[np.ndarray, np.ndarray]:
    """``(centroid, unit normal)`` of the least-squares plane through ``points`` (N x 3).

    Raises ValueError for fewer than three points, or for points that all lie on one line,
    where no plane is defined.
    """
    points = np.asarray(points, dtype=np.float64)
    if points.ndim != 2 or points.shape[1] != 3:
        raise ValueError(f"expected an N x 3 array, got shape {points.shape}")
    if len(points) < 3:
        raise ValueError(f"a plane needs at least 3 points, got {len(points)}")

    centroid = points.mean(axis=0)
    _, singular_values, vt = np.linalg.svd(points - centroid, full_matrices=False)
    # Collinear points vary in one direction only, so the second singular value vanishes.
    if singular_values[1] <= 1e-12 * max(singular_values[0], 1e-300):
        raise ValueError("the points lie on a line, so no plane fits them")
    normal = vt[-1]
    return centroid, normal / np.linalg.norm(normal)


def rms_distance(points, centroid, normal) -> float:
    """Root-mean-square distance of ``points`` from the plane: how flat they are."""
    offsets = (np.asarray(points, dtype=np.float64) - centroid) @ np.asarray(normal)
    return float(np.sqrt(np.mean(offsets**2)))
