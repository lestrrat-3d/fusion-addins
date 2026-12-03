"""Tile pocket poses and the frames built from them [tiles.go].

A tool or tile is built at the origin (sketch on XY, extruded along +Z) and moved by one of these frames.
"""

from __future__ import annotations

import dataclasses

from . import frames
from .constants import BEAD_LEVEL, HALF_SIZE, TILE_THICKNESS
from .frames import Axes, Vec3


@dataclasses.dataclass(frozen=True)
class PocketPose:
    """A pocket's center on its face, the outward face normal and a direction u across the face."""

    center: Vec3
    normal: Vec3
    u: Vec3

    def turned(self, rotation: Axes) -> "PocketPose":
        """The pose moved by a rotation about the origin (a piece's copy rotation)."""
        return PocketPose(frames.apply(rotation, self.center), frames.rotate(rotation, self.normal),
                          frames.rotate(rotation, self.u))


H = HALF_SIZE
CORNER_POSES: tuple[PocketPose, ...] = (
    PocketPose((-H, -19.25, -19.25), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    PocketPose((-19.25, -H, -19.25), (0.0, -1.0, 0.0), (1.0, 0.0, 0.0)),
    PocketPose((-19.25, -19.25, -H), (0.0, 0.0, -1.0), (1.0, 0.0, 0.0)),
)
EDGE_POSES: tuple[PocketPose, ...] = (
    PocketPose((0.0, -19.125, -H), (0.0, 0.0, -1.0), (1.0, 0.0, 0.0)),
    PocketPose((0.0, -H, -19.125), (0.0, -1.0, 0.0), (1.0, 0.0, 0.0)),
)
CENTER_POSES: tuple[PocketPose, ...] = (
    PocketPose((0.0, 0.0, -H), (0.0, 0.0, -1.0), (1.0, 0.0, 0.0)),
)


def pocket_frame(pose: PocketPose, origin: Vec3) -> Axes:
    """[tiles.go pocketFrame] x = u, y = -(normal x u), z = -normal: a prism built along +Z cuts into the part."""
    y = frames.scale(frames.cross(pose.normal, pose.u), -1.0)
    return (origin, pose.u, y, frames.scale(pose.normal, -1.0))


def pocket_tool_frame(pose: PocketPose) -> Axes:
    """The pocket prism's frame: its start face lies 1.0 outside the face."""
    return pocket_frame(pose, frames.add(pose.center, pose.normal))


def groove_frame(pose: PocketPose, h: float) -> Axes:
    """The groove plate's frame: its start face lies h outside the bead level, and it runs 2h into the part."""
    level = frames.sub(pose.center, frames.scale(pose.normal, TILE_THICKNESS - BEAD_LEVEL))
    return pocket_frame(pose, frames.add(level, frames.scale(pose.normal, h)))


def tile_frame(pose: PocketPose) -> Axes:
    """[tiles.go pocketPoseTransform] The canonical tile's place in the pocket: its underside TILE_THICKNESS inside the
    face, its visible face on the face. x = u, y = normal x u, z = normal."""
    return (frames.sub(pose.center, frames.scale(pose.normal, TILE_THICKNESS)), pose.u,
            frames.cross(pose.normal, pose.u), pose.normal)
