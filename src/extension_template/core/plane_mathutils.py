"""The same best-fit plane, with Blender's built-in ``mathutils`` and nothing else.

``mathutils`` has no SVD and no eigen-solver, which is why this looks like a job only NumPy
can do. It isn't. The plane's normal is the eigenvector of the points' covariance matrix
with the *smallest* eigenvalue, and **inverse iteration** finds exactly that one using only
a 3 x 3 inverse and matrix-vector products:

    v <- normalise(C^-1 v), repeated

Each step multiplies every component of ``v`` by one over its eigenvalue, so the smallest
eigenvalue's direction grows fastest and takes over. For a 3 x 3 matrix a few dozen steps
reach machine precision.

Two things differ from NumPy, and both show in the comparison report:

* **Speed.** The covariance is summed in a Python loop, so a big mesh takes far longer.
* **Precision.** ``mathutils`` stores single-precision floats, so the answer agrees with
  NumPy's double precision to about 1e-7, not 1e-15. The sums below are kept in Python
  floats, which are double, and only the final 3 x 3 goes through ``mathutils``.

It needs nothing beyond what every Blender ships.
"""

from __future__ import annotations

from mathutils import Matrix, Vector

#: Where inverse iteration starts. Any vector works unless it happens to be exactly
#: perpendicular to the answer, so avoid the axes and the diagonals.
_START = Vector((0.267, 0.534, 0.802))


def fit_plane(points, iterations: int = 64) -> tuple[Vector, Vector]:
    """``(centroid, unit normal)`` of the least-squares plane through ``points``.

    ``points`` is a sequence of ``mathutils.Vector``. Raises ValueError for fewer than three
    points, or points on a line.
    """
    points = [Vector(p) for p in points]
    if len(points) < 3:
        raise ValueError(f"a plane needs at least 3 points, got {len(points)}")

    count = len(points)
    # Summed in Python floats (double precision); mathutils would round each step to single.
    mean = [sum(p[axis] for p in points) / count for axis in range(3)]
    sums = [[0.0] * 3 for _ in range(3)]
    for point in points:
        d = [point[axis] - mean[axis] for axis in range(3)]
        for row in range(3):
            for col in range(3):
                sums[row][col] += d[row] * d[col]

    trace = sums[0][0] + sums[1][1] + sums[2][2]
    if trace <= 0.0:
        raise ValueError("the points are all in one place, so no plane fits them")
    # A line leaves two eigenvalues at zero, and inverse iteration would then settle anywhere
    # in that plane of candidates. The second-smallest eigenvalue tells a line from a plane.
    if _middle_eigenvalue(sums, trace) <= 1e-9 * trace:
        raise ValueError("the points lie on a line, so no plane fits them")

    # Points exactly on a plane make the covariance singular -- its smallest eigenvalue is
    # zero -- so it cannot be inverted as it is. Adding a multiple of the identity fixes that
    # and moves no eigenvector, only how fast the iteration converges. The shift has to
    # survive single precision, hence 1e-6 of the trace rather than something tinier.
    covariance = Matrix(sums)
    inverse = (covariance + Matrix.Identity(3) * (trace * 1e-6)).inverted()

    normal = _START.copy()
    for _ in range(iterations):
        normal = (inverse @ normal).normalized()
    return Vector(mean), normal


def rms_distance(points, centroid: Vector, normal: Vector) -> float:
    """Root-mean-square distance of ``points`` from the plane."""
    total = sum(((Vector(p) - centroid).dot(normal)) ** 2 for p in points)
    return (total / len(points)) ** 0.5


def _middle_eigenvalue(covariance, trace: float) -> float:
    """The middle eigenvalue of a symmetric 3 x 3, from its characteristic polynomial.

    For eigenvalues a <= b <= c: trace = a + b + c, the sum of the principal 2 x 2 minors
    is ab + bc + ca, and det = abc. Only ``b`` is needed, to tell a line (b = 0) from a
    plane, and on a line ``a`` is zero too, so ``b`` is zero exactly when the sum of minors
    is.
    """
    c = covariance
    minors = (
        c[0][0] * c[1][1] - c[0][1] * c[1][0]
        + c[1][1] * c[2][2] - c[1][2] * c[2][1]
        + c[0][0] * c[2][2] - c[0][2] * c[2][0]
    )
    # ab + bc + ca with a ~ 0 is ~ b * c, and c <= trace, so this under-estimates b.
    return minors / trace
