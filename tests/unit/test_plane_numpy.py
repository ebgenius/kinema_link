"""The NumPy plane fit, outside Blender."""

from __future__ import annotations

import numpy as np
import pytest

from ..conftest import load

plane_numpy = load("core.plane_numpy")


def _tilted_grid(normal, noise=0.0, seed=0):
    """A 10 x 10 grid of points on the plane through (1, 2, 3) with this normal."""
    normal = np.asarray(normal, dtype=float) / np.linalg.norm(normal)
    helper = np.array([1.0, 0.0, 0.0]) if abs(normal[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    u = np.cross(normal, helper)
    u /= np.linalg.norm(u)
    v = np.cross(normal, u)
    grid = [np.array([1.0, 2.0, 3.0]) + a * u + b * v for a in range(10) for b in range(10)]
    points = np.array(grid)
    if noise:
        points += np.random.default_rng(seed).normal(0.0, noise, points.shape)
    return points, normal


def test_an_exact_plane_is_recovered():
    points, normal = _tilted_grid((1.0, 2.0, 3.0))
    centroid, fitted = plane_numpy.fit_plane(points)
    assert abs(abs(fitted @ normal) - 1.0) < 1e-12
    assert np.allclose(centroid, points.mean(axis=0))
    assert plane_numpy.rms_distance(points, centroid, fitted) < 1e-12


def test_noise_is_averaged_out():
    points, normal = _tilted_grid((0.0, -1.0, 4.0), noise=0.01)
    centroid, fitted = plane_numpy.fit_plane(points)
    assert abs(fitted @ normal) > 0.999
    assert 0.005 < plane_numpy.rms_distance(points, centroid, fitted) < 0.02


def test_the_normal_is_unit_length():
    points, _ = _tilted_grid((3.0, 1.0, 0.5), noise=0.1)
    _, fitted = plane_numpy.fit_plane(points)
    assert np.linalg.norm(fitted) == pytest.approx(1.0)


def test_too_few_points():
    with pytest.raises(ValueError, match="at least 3"):
        plane_numpy.fit_plane([[0, 0, 0], [1, 0, 0]])


def test_points_on_a_line_have_no_plane():
    line = [[t, 2 * t, 3 * t] for t in range(5)]
    with pytest.raises(ValueError, match="line"):
        plane_numpy.fit_plane(line)


def test_the_wrong_shape():
    with pytest.raises(ValueError, match="N x 3"):
        plane_numpy.fit_plane([[0, 0], [1, 0], [0, 1]])
