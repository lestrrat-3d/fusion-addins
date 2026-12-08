"""The model's inputs and derived dimensions [params.go Params, DefaultParams, Dimensions], and the placement frame.

`validate.derive` computes Dimensions. The placement rules are the other add-ins' (a point and an axis): the gallery
model has no placement input.
"""

from __future__ import annotations

import dataclasses
import math

from .fasteners import Site
from .frames import Axes, Vec3, cross, dot, norm


@dataclasses.dataclass(frozen=True)
class Frame:
    origin: Vec3 = (0.0, 0.0, 0.0)
    u: Vec3 = (1.0, 0.0, 0.0)
    v: Vec3 = (0.0, 1.0, 0.0)


def frame_is_valid(f: Frame) -> bool:
    """Port of r3 NewFrame validity: finite numbers, nonzero u and v, not collinear."""
    nums = f.origin + f.u + f.v
    if not all(math.isfinite(n) for n in nums):
        return False
    nu, nv = norm(f.u), norm(f.v)
    if nu == 0 or nv == 0:
        return False
    return norm(cross(f.u, f.v)) > 1e-12 * nu * nv


def frame_axes(f: Frame) -> Axes:
    """Return (origin, x, y, z) of the orthonormalized frame. Raises ValueError when f is invalid."""
    if not frame_is_valid(f):
        raise ValueError("invalid placement frame")
    nu = norm(f.u)
    x: Vec3 = (f.u[0] / nu, f.u[1] / nu, f.u[2] / nu)
    k = dot(f.v, x)
    w: Vec3 = (f.v[0] - k * x[0], f.v[1] - k * x[1], f.v[2] - k * x[2])
    nw = norm(w)
    y: Vec3 = (w[0] / nw, w[1] / nw, w[2] / nw)
    return (f.origin, x, y, cross(x, y))


def placement_frame(origin: Vec3 | None, axis: Vec3 | None) -> Frame | None:
    """Frame whose origin is `origin` (world origin when None) and whose Z axis is `axis` (+Z when None).

    # Deviation: the gallery model has no placement input and is built at its own origin. The add-in takes a point
    and an axis direction chosen in the dialog, as the other add-ins do (docs/cubepuzzle/directives.md and
    deviations.md in decad-converter). The point is the cube's center (the model's origin) and the axis is the cube's
    +Z face axis. U is a stable unit vector perpendicular to the axis (Y x axis, or Z x axis when the axis is nearly
    along Y) and V = axis x U, so frame_axes gives back z = axis and +Z gives the identity frame. Returns None when
    both are None. Raises ValueError with a dialog message when the axis is zero or not finite.
    """
    if origin is None and axis is None:
        return None
    o = origin if origin is not None else (0.0, 0.0, 0.0)
    a = axis if axis is not None else (0.0, 0.0, 1.0)
    if not all(math.isfinite(n) for n in o):
        raise ValueError("placement origin must be a finite point")
    if not all(math.isfinite(n) for n in a) or norm(a) < 1e-9:
        raise ValueError("placement axis must be a nonzero direction")
    n = norm(a)
    z: Vec3 = (a[0] / n, a[1] / n, a[2] / n)
    ref: Vec3 = (0.0, 1.0, 0.0) if abs(z[1]) < 0.9 else (0.0, 0.0, 1.0)
    u = cross(ref, z)
    nu = norm(u)
    u = (u[0] / nu, u[1] / nu, u[2] / nu)
    return Frame(o, u, cross(z, u))

# CoreKind [params.go]
CORE_SPHERE = 0  # the sphere bearing core K
CORE_SPIDER = 1  # the printed spider core S

DEFAULT_SUPPORT_LAYER_HEIGHT = 0.1  # mm; the gallery README prints the pieces at 0.08 to 0.10 mm layers
DEFAULT_SUPPORT_SIDE_GAP = 1.0  # mm per side


def core_name(kind: int) -> str:
    """"sphere" or "spider"; other values "CoreKind(n)" [params.go CoreKind.String]."""
    if kind == CORE_SPHERE:
        return "sphere"
    if kind == CORE_SPIDER:
        return "spider"
    return f"CoreKind({kind})"


@dataclasses.dataclass(frozen=True)
class Params:
    """The gallery's inputs in its order, followed by add-in inputs. Lengths in mm."""

    core: int = CORE_SPHERE
    radial_clearance: float = 0.45
    side_clearance: float = 0.45
    face_round: float = 3.0
    inner_round: float = 5.0
    center_inner_round: float = 6.0
    center_radial_gap: float = 0.25
    center_axial_gap: float = 0.25
    tile_bead: float = 0.12
    # Deviation: not a gallery input. None builds the cube at the design origin in the gallery's pose; a Frame places
    # the whole cube (docs/cubepuzzle/directives.md in decad-converter).
    placement: Frame | None = None
    # Deviation: the owner requested removable supports for the three bed-facing pockets.
    support_layer_height: float = DEFAULT_SUPPORT_LAYER_HEIGHT
    support_side_gap: float = DEFAULT_SUPPORT_SIDE_GAP
    sliding_joints: bool = False


def default_params() -> Params:
    """[params.go DefaultParams] The sphere core."""
    return Params()


def has_default_piece_geometry(p: Params) -> bool:
    """The fitted split depends on the default piece and tile dimensions."""
    defaults = default_params()
    return dataclasses.replace(p, core=defaults.core, placement=None, sliding_joints=False,
                               support_layer_height=defaults.support_layer_height,
                               support_side_gap=defaults.support_side_gap) == defaults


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
