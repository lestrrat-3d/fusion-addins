"""Removable prisms for the three tile pockets that open onto the print bed."""

from __future__ import annotations

import dataclasses

from . import bodies, poses
from .constants import POCKET_CORNER_RADIUS, POCKET_DEPTH, POCKET_HALF
from .curves import Curve, rounded_rect
from .frames import Vec3
from .params import Params


@dataclasses.dataclass(frozen=True)
class Support:
    name: str
    opening: Vec3
    half: float
    radius: float
    height: float

    @property
    def bounds(self) -> tuple[float, float, float, float, float, float]:
        x, y, z = self.opening
        h = self.half
        return (x - h, y - h, z, x + h, y + h, z + self.height)

    def loop(self) -> list[Curve]:
        x0, y0, _, x1, y1, _ = self.bounds
        r = self.radius
        return rounded_rect(x0, y0, x1, y1, (r, r, r, r))


def pocket_supports(p: Params) -> tuple[Support, ...]:
    """Stock -Z pocket supports, or just the center support with sliding pieces."""
    gap = p.support_side_gap
    half = POCKET_HALF - gap
    # Offset the narrow pocket outline inward. The snap groove only enlarges the cut, so the prism
    # clears the groove and can slide out through the same outline. The corners close at zero radius.
    radius = max(0.0, POCKET_CORNER_RADIUS - gap)
    height = POCKET_DEPTH - p.support_layer_height
    piece_poses = (poses.CORNER_POSES, poses.EDGE_POSES, poses.CENTER_POSES)
    return tuple(
        Support(name, next(pose.center for pose in pockets if pose.normal == (0.0, 0.0, -1.0)), half, radius, height)
        for name, pockets in zip(bodies.SUPPORT_NAMES, piece_poses, strict=True)
        if not p.sliding_joints or name == bodies.CENTER_SUPPORT
    )
