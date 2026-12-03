"""Rotation tables of the 26 pieces [placement.go].

Each copy rotates about the origin by the right-hand rule. Position 0 of each table is the canonical piece itself.
"""

from __future__ import annotations

from . import frames
from .constants import DIRECTION_TOLERANCE
from .frames import Axes, Vec3
from .report import fmt_num

Rotation = tuple[Vec3, float]  # (axis, degrees)

CANONICAL: Rotation = ((0.0, 0.0, 1.0), 0.0)

CORNER_ROTATIONS: tuple[Rotation, ...] = (
    CANONICAL,  # (-,-,-)
    ((0.0, 0.0, 1.0), 180.0),  # (+,+,-)
    ((0.0, 1.0, 0.0), 180.0),  # (+,-,+)
    ((1.0, 0.0, 0.0), 180.0),  # (-,+,+)
    ((0.0, 0.0, 1.0), 90.0),  # (+,-,-)
    ((0.0, 0.0, 1.0), -90.0),  # (-,+,-)
    ((1.0, 0.0, -1.0), 180.0),  # (+,+,+)
    ((1.0, 0.0, 0.0), -90.0),  # (-,-,+)
)

EDGE_ROTATIONS: tuple[Rotation, ...] = (
    CANONICAL,  # (0,-,-)
    ((1.0, 0.0, 0.0), 90.0),  # (0,+,-)
    ((1.0, 0.0, 0.0), -90.0),  # (0,-,+)
    ((1.0, 0.0, 0.0), 180.0),  # (0,+,+)
    ((0.0, 0.0, 1.0), -90.0),  # (-,0,-)
    ((0.0, 0.0, 1.0), 90.0),  # (+,0,-)
    ((1.0, 1.0, 0.0), 180.0),  # (-,0,+)
    ((1.0, -1.0, 0.0), 180.0),  # (+,0,+)
    ((0.0, 1.0, 0.0), 90.0),  # (-,-,0)
    ((0.0, 1.0, 0.0), -90.0),  # (+,-,0)
    ((1.0, 0.0, 1.0), 180.0),  # (-,+,0)
    ((1.0, 0.0, -1.0), 180.0),  # (+,+,0)
)

CENTER_ROTATIONS: tuple[Rotation, ...] = (
    CANONICAL,  # -Z
    ((1.0, 0.0, 0.0), 180.0),  # +Z
    ((0.0, 1.0, 0.0), 90.0),  # -X
    ((0.0, 1.0, 0.0), -90.0),  # +X
    ((1.0, 0.0, 0.0), -90.0),  # -Y
    ((1.0, 0.0, 0.0), 90.0),  # +Y
)

CORNER_TARGETS: tuple[Vec3, ...] = (
    (-1.0, -1.0, -1.0), (1.0, 1.0, -1.0), (1.0, -1.0, 1.0), (-1.0, 1.0, 1.0),
    (1.0, -1.0, -1.0), (-1.0, 1.0, -1.0), (1.0, 1.0, 1.0), (-1.0, -1.0, 1.0),
)

EDGE_TARGETS: tuple[Vec3, ...] = (
    (0.0, -1.0, -1.0), (0.0, 1.0, -1.0), (0.0, -1.0, 1.0), (0.0, 1.0, 1.0),
    (-1.0, 0.0, -1.0), (1.0, 0.0, -1.0), (-1.0, 0.0, 1.0), (1.0, 0.0, 1.0),
    (-1.0, -1.0, 0.0), (1.0, -1.0, 0.0), (-1.0, 1.0, 0.0), (1.0, 1.0, 0.0),
)

CENTER_TARGETS: tuple[Vec3, ...] = (
    (0.0, 0.0, -1.0), (0.0, 0.0, 1.0), (-1.0, 0.0, 0.0),
    (1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 1.0, 0.0),
)

# Center axis labels in placement order; also the stack order.
CENTER_LABELS: tuple[str, ...] = ("-Z", "+Z", "-X", "+X", "-Y", "+Y")


def rotation_axes(r: Rotation) -> Axes:
    """The rotation as a frame; the identity for a zero angle [placement.go rotationTransform]."""
    return frames.rotation(r[0], r[1])


def check_rotations() -> str:
    """The first rotation that misses its target by more than DIRECTION_TOLERANCE, as the gallery's message, or ""
    [placement.go checkRotations]."""
    tables = (
        ("corner", CORNER_ROTATIONS, CORNER_TARGETS),
        ("edge", EDGE_ROTATIONS, EDGE_TARGETS),
        ("center", CENTER_ROTATIONS, CENTER_TARGETS),
    )
    for name, rotations, targets in tables:
        canonical = targets[0]
        for i, (r, target) in enumerate(zip(rotations, targets)):
            got = frames.rotate(rotation_axes(r), canonical)
            if not all(abs(a - b) <= DIRECTION_TOLERANCE for a, b in zip(got, target)):
                return (f"cubepuzzle: {name} rotation {i} maps the canonical direction to {_go_vec(got)}, "
                        f"want {_go_vec(target)}")
    return ""


def _go_vec(v: Vec3) -> str:
    """An r3.Vec as Go's %v prints it: {x y z}, each number in %g's shortest form."""
    return "{" + " ".join(fmt_num(c) for c in v) + "}"
