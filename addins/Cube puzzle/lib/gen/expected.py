"""Expected volumes and bounding boxes that the build checks compare against [instructions.md "Representative cases",
"Volumes"].

Volumes in mm^3, boxes as (min x, y, z, max x, y, z) in mm.
"""

from __future__ import annotations

import dataclasses
import math

from . import frames, profiles, supports
from . import constants as k
from .fasteners import (
    HEAD_DIAMETER,
    HEAD_POCKET_DEPTH,
    NUT_ACROSS_FLATS,
    NUT_THICKNESS,
    Site,
    nut_across_corners,
)
from .frames import Axes
from .params import Params, default_params
from .report import Expect

BoxT = tuple[float, float, float, float, float, float]

PIN_TOLERANCE = 0.5  # the gallery's `|V - pin| <= bound + 0.5`
RAW_TOLERANCE = 0.5  # raw blocks; the gallery's bound + 5e-4 does not carry over to Fusion's blends
BOX_TOLERANCE = 0.01
SLIDING_BOX_TOLERANCE = 0.05  # the gallery print references are tessellated


@dataclasses.dataclass(frozen=True)
class Pin:
    volume: float
    bound: float  # the gallery's mesh bound at its chord

    def expect(self) -> Expect:
        return Expect(self.volume, self.bound + PIN_TOLERANCE)


# Regression pins at the default inputs.
CORNER_PIN = Pin(5603.3423, 0.022101)
EDGE_PIN = Pin(4724.4839, 0.010037)
CENTER_PIN = Pin(1690.9513, 0.002563)
UPPER_PIN = Pin(16075.7681, 0.012666)
LOWER_PIN = Pin(16078.4288, 0.012666)
KEY_PIN = Pin(67.7430, 0.044034)
SPIDER_PIN = Pin(15039.3388, 0.003167)

# Raw block volumes at the default rounds.
RAW_CORNER = Expect(5769.8229, RAW_TOLERANCE)
RAW_EDGE = Expect(5825.8269, RAW_TOLERANCE)
RAW_CENTER = Expect(5722.8650, RAW_TOLERANCE)


def at_defaults(p: Params) -> bool:
    """True when every pinned input is at its default."""
    d = default_params()
    return all(getattr(p, f.name) == getattr(d, f.name) for f in dataclasses.fields(p)
               if f.name not in ("core", "support_layer_height", "support_side_gap", "sliding_joints"))


def rounds_at_defaults(p: Params) -> bool:
    """True when the rounds the raw blocks depend on are the defaults."""
    d = default_params()
    return (p.face_round, p.inner_round, p.center_inner_round) == (d.face_round, d.inner_round, d.center_inner_round)


def sleeve_volume() -> Expect:
    """Closed form (Pappus) at any input. 1e-2 mm^3 leaves room for Fusion's volume of the exact R0.5 arc."""
    return Expect(profiles.sleeve_volume(), 1e-2)


# --- boxes of the canonical parts ---

H = k.HALF_SIZE
CORNER_BOX: BoxT = (-H, -H, -H, -k.FOOT_PLANE, -k.FOOT_PLANE, -k.FOOT_PLANE)
EDGE_BOX: BoxT = (-k.EDGE_HALF_LENGTH, -H, -H, k.EDGE_HALF_LENGTH, -k.TONGUE_TIP, -k.TONGUE_TIP)


def center_box(p: Params) -> BoxT:
    e = k.EDGE_HALF_LENGTH
    return (-e, -e, -H, e, e, -(k.SEAT + p.center_axial_gap))


def tile_box(p: Params) -> BoxT:
    """The canonical tile at the origin, visible face up."""
    plate = profiles.bead_plate(p)
    half = plate.half if plate else k.TILE_HALF
    z0 = min(0.0, plate.z0) if plate else 0.0
    return (-half, -half, z0, half, half, k.TILE_THICKNESS)


SLEEVE_BOX: BoxT = (-k.SLEEVE_FLANGE_RADIUS, -k.SLEEVE_FLANGE_RADIUS, -k.SLEEVE_TOP,
                    k.SLEEVE_FLANGE_RADIUS, k.SLEEVE_FLANGE_RADIUS, -k.SEAT)  # on -Z
SPIDER_BOX: BoxT = (-k.SPIDER_EDGE, -k.SPIDER_EDGE, -15.0, k.SPIDER_EDGE, k.SPIDER_EDGE, 15.0)


def key_box(i: int) -> BoxT:
    """Key i: a rounded rectangle along (1, -1, 0), so its x and y reach is the support of the rounded rectangle in
    those directions."""
    c = profiles.KEY_CENTERS[i]
    r = k.KEY_ROUND
    reach = ((k.KEY_LONG / 2 - r) + (k.KEY_SHORT / 2 - r)) / math.sqrt(2) + r
    hz = k.KEY_HEIGHT / 2
    return (c[0] - reach, c[1] - reach, -hz, c[0] + reach, c[1] + reach, hz)


def moved_box(box: BoxT, a: Axes) -> BoxT:
    return frames.box_of(a, box[:3], box[3:])


def bolt_box(site: Site) -> BoxT:
    """The bolt in its site frame: head radius across, from the head's top face to the tip."""
    r = HEAD_DIAMETER / 2
    return frames.box_of(site.axes(), (-r, -r, 0.0), (r, r, HEAD_POCKET_DEPTH + site.length))


def nut_box(site: Site) -> BoxT:
    """The nut in its frame: corners along x, flats across y."""
    c, f = nut_across_corners() / 2, NUT_ACROSS_FLATS / 2
    return frames.box_of(site.nut_axes(), (-c, -f, 0.0), (c, f, NUT_THICKNESS))


def box_matches(got: BoxT, want: BoxT, tol: float = BOX_TOLERANCE) -> bool:
    return all(abs(a - b) <= tol for a, b in zip(got, want))


# --- the expectation of every body ---


@dataclasses.dataclass(frozen=True)
class PartExpect:
    volume: Expect | None  # None: no expected volume at these inputs
    box: BoxT | None
    probes: tuple  # probes.Probe tuples, in model coordinates


def _moved_probes(ps: tuple, a: Axes) -> tuple:
    return tuple((what, frames.apply(a, pt), inside) for what, pt, inside in ps)


def part_table(p: Params, dm) -> dict[str, PartExpect]:
    """Body name -> what the build checks compare it with, in the cube's local frame."""
    from . import bodies, probes

    pins = at_defaults(p)
    out: dict[str, PartExpect] = {}
    families = (
        (bodies.CORNER, CORNER_PIN, CORNER_BOX, probes.CORNER),
        (bodies.EDGE, EDGE_PIN, EDGE_BOX, probes.EDGE),
        (bodies.CENTER, CENTER_PIN, center_box(p), probes.CENTER),
    )
    for name, pin, box, ps in families:
        out[name] = PartExpect(pin.expect() if pins else None, box, ps)
    if p.sliding_joints:
        del out[bodies.CORNER], out[bodies.EDGE]
        # Bounds from gallery revisions 5 and 1, with their mesh vertices restored to the seated cube frame.
        split_boxes = {
            bodies.CORNER_CAP: (-28.5, -28.5, -28.5, -10.0, -10.0, -10.0),
            bodies.CORNER_CARRIER: (-26.6915, -26.6913, -26.6915, -5.0, -5.0, -5.0),
            bodies.EDGE_CAP: (-9.25, -28.5, -28.5, 9.25, -9.8388, -9.8389),
            bodies.EDGE_CARRIER: (-9.25, -26.2235, -26.2237, 9.25, -5.0, -5.0),
        }
        out.update((name, PartExpect(None, box, ())) for name, box in split_boxes.items())
    tile = tile_box(p)
    for name, a in zip(bodies.TILE_NAMES, tile_frames(), strict=True):
        out[name] = PartExpect(None, moved_box(tile, a), _moved_probes(probes.TILE, a))
    site = dm.center_sites[0]
    out[bodies.SLEEVE] = PartExpect(sleeve_volume(), SLEEVE_BOX, probes.SLEEVE)
    out[bodies.BOLT] = PartExpect(None, bolt_box(site), ())
    out[bodies.NUT] = PartExpect(None, nut_box(site), ())
    core = probes.core_probes(p.core)
    if dm.joint_sites:
        out[bodies.JOINT_BOLT] = PartExpect(None, bolt_box(dm.joint_sites[0]), ())
        out[bodies.UPPER_HALF] = PartExpect(UPPER_PIN.expect() if pins else None, None, core[bodies.UPPER_HALF])
        out[bodies.LOWER_HALF] = PartExpect(LOWER_PIN.expect() if pins else None, None, core[bodies.LOWER_HALF])
        out[bodies.KEY] = PartExpect(KEY_PIN.expect() if pins else None, key_box(0), core[bodies.KEY])
    else:
        out[bodies.SPIDER] = PartExpect(SPIDER_PIN.expect() if pins else None, SPIDER_BOX, core[bodies.SPIDER])
    for support in supports.pocket_supports(p):
        area = (2 * support.half) ** 2 - (4 - math.pi) * support.radius ** 2
        out[support.name] = PartExpect(Expect(area * support.height, 0.01), support.bounds, ())
    return out


def tile_frames() -> list[Axes]:
    """The six tile placements in the selected corner, edge and center's pocket order."""
    from . import poses

    return [poses.tile_frame(pose) for pose in poses.CORNER_POSES + poses.EDGE_POSES + poses.CENTER_POSES]
