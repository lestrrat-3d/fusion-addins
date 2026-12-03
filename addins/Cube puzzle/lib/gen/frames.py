"""Rigid frames as (origin, x, y, z) tuples, and the change of frame a move feature needs.

Fusion applies a move feature's transform in the top-level (assembly) frame, not in the frame of the component that
holds the body. A body in a component whose occurrence has the transform W, moved by the transform M of the component
frame, must be given W M W^-1: Fusion then applies W^-1 (W M W^-1) W = M to the body's own coordinates. For a move
that only translates, W M W^-1 and M agree when W is a pure translation, which is why those moves came out right while
rotated moves came out displaced by (R - I) times W's translation.
"""

from __future__ import annotations

import math

Vec3 = tuple[float, float, float]
Axes = tuple[Vec3, Vec3, Vec3, Vec3]  # (origin, x, y, z); the columns of the rotation are x, y and z


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def rotate(a: Axes, v: Vec3) -> Vec3:
    """a's rotation applied to v."""
    _, x, y, z = a
    return (
        x[0] * v[0] + y[0] * v[1] + z[0] * v[2],
        x[1] * v[0] + y[1] * v[1] + z[1] * v[2],
        x[2] * v[0] + y[2] * v[1] + z[2] * v[2],
    )


def apply(a: Axes, p: Vec3) -> Vec3:
    """The point p moved by the frame a: origin + R p."""
    r = rotate(a, p)
    o = a[0]
    return (o[0] + r[0], o[1] + r[1], o[2] + r[2])


def compose(a: Axes, b: Axes) -> Axes:
    """The frame that applies b first, then a."""
    return (apply(a, b[0]), rotate(a, b[1]), rotate(a, b[2]), rotate(a, b[3]))


def inverse(a: Axes) -> Axes:
    o, x, y, z = a
    inv_x: Vec3 = (x[0], y[0], z[0])
    inv_y: Vec3 = (x[1], y[1], z[1])
    inv_z: Vec3 = (x[2], y[2], z[2])
    return ((-_dot(x, o), -_dot(y, o), -_dot(z, o)), inv_x, inv_y, inv_z)


def conjugate(move: Axes, occurrence: Axes) -> Axes:
    """The transform to give Fusion's move feature so that a body of a component placed by `occurrence` is moved by
    `move` in the component's own frame: W M W^-1."""
    return compose(compose(occurrence, move), inverse(occurrence))


IDENTITY: Axes = ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a: Vec3, b: Vec3) -> float:
    return _dot(a, b)


def cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a: Vec3) -> float:
    return math.sqrt(_dot(a, a))


def unit(a: Vec3) -> Vec3:
    n = norm(a)
    if n == 0:
        raise ValueError("zero vector has no direction")
    return scale(a, 1.0 / n)


def translation(t: Vec3) -> Axes:
    return (t, (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def _snap(v: float) -> float:
    """v, or the nearest of -1, 0 and 1 when it lies within 1e-12 of it, so a quarter or half turn is exact."""
    for k in (-1.0, 0.0, 1.0):
        if abs(v - k) <= 1e-12:
            return k
    return v


def rotation(axis: Vec3, degrees: float) -> Axes:
    """The rotation about the line through the origin along `axis` by `degrees`, right-hand rule (Rodrigues). A zero
    angle is the identity [placement.go rotationTransform]."""
    if degrees == 0:
        return IDENTITY
    k = unit(axis)
    t = math.radians(degrees)
    c, s = math.cos(t), math.sin(t)

    def turn(v: Vec3) -> Vec3:
        kv = cross(k, v)
        kd = _dot(k, v) * (1 - c)
        r = (v[0] * c + kv[0] * s + k[0] * kd, v[1] * c + kv[1] * s + k[1] * kd, v[2] * c + kv[2] * s + k[2] * kd)
        return (_snap(r[0]), _snap(r[1]), _snap(r[2]))

    return ((0.0, 0.0, 0.0), turn((1.0, 0.0, 0.0)), turn((0.0, 1.0, 0.0)), turn((0.0, 0.0, 1.0)))


def axis_frame(origin: Vec3, axis: Vec3) -> Axes:
    """A right-handed frame at `origin` whose z is `axis` (unit): x is the first of +X, +Y, +Z not parallel to it,
    made orthogonal to it [document.go axisFrame, with V renamed z]."""
    z = unit(axis)
    for cand in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)):
        x = sub(cand, scale(z, _dot(cand, z)))
        if norm(x) > 1e-9:
            x = unit(x)
            return (origin, x, cross(z, x), z)
    raise ValueError("axis frame: no direction is orthogonal")


def box_of(a: Axes, lo: Vec3, hi: Vec3) -> tuple[float, float, float, float, float, float]:
    """The axis-aligned box (min x, y, z, max x, y, z) of the local box [lo, hi] moved by a."""
    pts = [apply(a, (x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    return (
        min(p[0] for p in pts), min(p[1] for p in pts), min(p[2] for p in pts),
        max(p[0] for p in pts), max(p[1] for p in pts), max(p[2] for p in pts),
    )
