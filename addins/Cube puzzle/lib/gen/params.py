"""The model's inputs and derived dimensions [params.go Params, DefaultParams, Dimensions].

`validate.derive` computes Dimensions; this module only holds the types.
"""

from __future__ import annotations

import dataclasses

from .fasteners import Site
from .frames import Vec3

# CoreKind [params.go]
CORE_SPHERE = 0  # the sphere bearing core K
CORE_SPIDER = 1  # the printed spider core S


def core_name(kind: int) -> str:
    """"sphere" or "spider"; other values "CoreKind(n)" [params.go CoreKind.String]."""
    if kind == CORE_SPHERE:
        return "sphere"
    if kind == CORE_SPIDER:
        return "spider"
    return f"CoreKind({kind})"


@dataclasses.dataclass(frozen=True)
class Params:
    """The gallery's inputs, in its order. Lengths in mm."""

    core: int = CORE_SPHERE
    radial_clearance: float = 0.45
    side_clearance: float = 0.45
    face_round: float = 3.0
    inner_round: float = 5.0
    center_inner_round: float = 6.0
    center_radial_gap: float = 0.25
    center_axial_gap: float = 0.25
    tile_bead: float = 0.12


def default_params() -> Params:
    """[params.go DefaultParams] The sphere core."""
    return Params()


@dataclasses.dataclass(frozen=True)
class Dimensions:
    """[params.go Dimensions] Values derived from Params. joint_tilt and blunt_radius are 0 and joint_sites is empty
    for the spider core."""

    rout: float
    rk: float
    tongue_half_width: float
    center_bore_radius: float
    center_bore_top: float
    center_tube_end: float
    center_shoulder: float
    pocket_floor: float
    tile_underside: float
    head_to_tile_gap: float
    joint_tilt: float  # degrees
    blunt_radius: float
    junction_margin: float
    j1_rounded: bool  # J1 is the six-edge loop inside the J1 round box: the model rounds it
    lobe_round: float  # J2 round radius
    center_sites: tuple[Site, ...]  # order -Z, +Z, -X, +X, -Y, +Y
    joint_sites: tuple[Site, ...]  # K core only
    corner_signs: tuple[Vec3, ...]
    edge_dirs: tuple[Vec3, ...]
    center_axes: tuple[Vec3, ...]
