"""Every sketch profile and edge selection of the cube, as pure numbers [blocks.go, pieces.go, tiles.go, stack.go,
core.go].

Sketch coordinates:
- Prisms: (x, y) on the XY plane, extruded along +Z. A raw block is drawn in model coordinates and extruded from its
  own z0, so it needs no move ([blocks.go] builds it at the origin and translates it).
- Revolves about X (balls, barrel): (x, rho) on the XY plane.
- Revolves about Z: (rho, z) on the XZ plane. A profile the gallery draws as (rho, a) along the -Z axis is mapped by
  `along_axis(loop, -1)` to (rho, -a).
Edge selectors are in model coordinates, as the body lies when the selection is made.
"""

from __future__ import annotations

import dataclasses
import math

from . import constants as k
from . import frames
from .curves import Arc, Curve, Line, Loop, Point, polygon_area, polyline, rounded_rect, short_arc
from .frames import Axes, Vec3
from .params import Dimensions, Params

X: Vec3 = (1.0, 0.0, 0.0)
Y: Vec3 = (0.0, 1.0, 0.0)
Z: Vec3 = (0.0, 0.0, 1.0)


@dataclasses.dataclass(frozen=True)
class EdgeSel:
    """[blocks.go lineAt / arcAt] A straight edge with an end point at `point` that runs along `dir`, or (dir None) a
    circular edge with an end point at `point`."""

    point: Vec3
    dir: Vec3 | None = None

    @property
    def circular(self) -> bool:
        return self.dir is None


def line_at(point: Vec3, d: Vec3) -> EdgeSel:
    return EdgeSel(point, d)


def arc_at(point: Vec3) -> EdgeSel:
    return EdgeSel(point, None)


def _shift(sels: list[EdgeSel], t: Vec3) -> list[EdgeSel]:
    return [EdgeSel(frames.add(s.point, t), s.dir) for s in sels]


def along_axis(loop: Loop, sign: float) -> list[Curve]:
    """The loop with its second coordinate multiplied by sign (1 or -1). A mirror reverses an arc's sense, so a
    mirrored arc swaps its ends to stay counterclockwise."""
    def m(p: Point) -> Point:
        return (p[0], sign * p[1])

    out: list[Curve] = []
    for c in loop:
        if isinstance(c, Line):
            out.append(Line(m(c.start), m(c.end)))
        elif sign > 0:
            out.append(Arc(m(c.center), m(c.start), m(c.end)))
        else:
            out.append(Arc(m(c.center), m(c.end), m(c.start)))
    return out


# --- raw blocks [blocks.go] ---


@dataclasses.dataclass(frozen=True)
class Block:
    """A raw block: `loop` extruded from z0 for height, then R`inner_radius` on `inner` (none for the center block)
    and R`face_radius` on `faces`. `faces_cap_z` is set instead of `faces` when the face round is the whole outer loop
    of the start cap at that z (the center block)."""

    loop: list[Curve]
    z0: float
    height: float
    inner: list[EdgeSel]
    inner_radius: float
    faces: list[EdgeSel]
    face_radius: float
    faces_cap_z: float | None = None
    sharp_loop: list[Curve] | None = None  # the plan without its rounded corners, for the fallback
    sharp_inner: list[EdgeSel] | None = None  # the straight inner edges to round in the fallback


def corner_block(p: Params) -> Block:
    """[blocks.go cornerBlock] The (-,-,-) corner block, [0, 18.5]^3 moved by -28.5 on each axis.

    # Deviation: drawn in model coordinates and extruded from z0, where the gallery builds the block at the origin and
    # translates it: the same block in fewer timeline items (docs/cubepuzzle/deviations.md in decad-converter)."""
    s, ri, h = k.BLOCK_CORNER, p.inner_round, k.HALF_SIZE
    t: Vec3 = (-h, -h, -h)
    o: Vec3 = (0.0, 0.0, 0.0)
    inner = [line_at((s, 0, s), Y), arc_at((s, s - ri, s)), line_at((0, s, s), X)]
    faces = [
        line_at(o, X), line_at((s, 0, 0), Z), arc_at((s, 0, s - ri)), line_at((0, 0, s), X), line_at(o, Z),
        line_at((s, 0, 0), Y), arc_at((s, s - ri, 0)), line_at((0, s, 0), X), line_at(o, Y),
        line_at((0, s, 0), Z), arc_at((0, s, s - ri)), line_at((0, 0, s), Y),
    ]
    sharp_inner = [line_at((s, s, 0), Z), line_at((s, 0, s), Y), line_at((0, s, s), X)]
    return Block(
        loop=rounded_rect(-h, -h, s - h, s - h, (0.0, 0.0, ri, 0.0)),
        z0=-h, height=s,
        inner=_shift(inner, t), inner_radius=ri,
        faces=_shift(faces, t), face_radius=p.face_round,
        sharp_loop=rounded_rect(-h, -h, s - h, s - h, (0.0, 0.0, 0.0, 0.0)),
        sharp_inner=_shift(sharp_inner, t),
    )


def edge_block(p: Params) -> Block:
    """[blocks.go edgeBlock] The edge block along X at y, z < 0: [-9.25, 9.25] x [0, 18.75]^2 moved by (0, -28.5,
    -28.5).

    # Deviation: drawn in model coordinates and extruded from z0, where the gallery builds the block at the origin and
    # translates it: the same block in fewer timeline items (docs/cubepuzzle/deviations.md in decad-converter)."""
    e, hh, ri, h = k.EDGE_HALF_LENGTH, k.BLOCK_HEIGHT, p.inner_round, k.HALF_SIZE
    t: Vec3 = (0.0, -h, -h)
    inner = [
        line_at((e, 0, hh), Y), arc_at((e, hh - ri, hh)), line_at((-e + ri, hh, hh), X),
        arc_at((-e, hh - ri, hh)), line_at((-e, 0, hh), Y),
    ]
    faces = [
        line_at((-e, 0, 0), X), line_at((e, 0, 0), Z), arc_at((e, 0, hh - ri)),
        line_at((-e + ri, 0, hh), X), arc_at((-e, 0, hh - ri)), line_at((-e, 0, 0), Z),
        line_at((e, 0, 0), Y), arc_at((e, hh - ri, 0)), line_at((-e + ri, hh, 0), X),
        arc_at((-e, hh - ri, 0)), line_at((-e, 0, 0), Y),
    ]
    sharp_inner = [
        line_at((e, hh, 0), Z), line_at((-e, hh, 0), Z),
        line_at((e, 0, hh), Y), line_at((e, hh, hh), X), line_at((-e, 0, hh), Y),
    ]
    return Block(
        loop=rounded_rect(-e, -h, e, hh - h, (0.0, 0.0, ri, ri)),
        z0=-h, height=hh,
        inner=_shift(inner, t), inner_radius=ri,
        faces=_shift(faces, t), face_radius=p.face_round,
        sharp_loop=rounded_rect(-e, -h, e, hh - h, (0.0, 0.0, 0.0, 0.0)),
        sharp_inner=_shift(sharp_inner, t),
    )


def center_block(p: Params) -> Block:
    """[blocks.go centerBlock] The -Z center block: the R`CenterInnerRound` square, 18.75 high from z = -28.5, with the
    outer loop of its start cap rounded R`FaceRound`.

    # Deviation: drawn in model coordinates and extruded from z0, where the gallery builds the block at the origin and
    # translates it: the same block in fewer timeline items (docs/cubepuzzle/deviations.md in decad-converter)."""
    e, rc, h = k.EDGE_HALF_LENGTH, p.center_inner_round, k.HALF_SIZE
    return Block(
        loop=rounded_rect(-e, -e, e, e, (rc, rc, rc, rc)),
        z0=-h, height=k.BLOCK_HEIGHT,
        inner=[], inner_radius=0.0,
        faces=[], face_radius=p.face_round, faces_cap_z=-h,
    )


# --- corner and edge operands [pieces.go] ---

Box = tuple[float, float, float, float, float, float]  # x0, x1, y0, y1, z0, z1


def box_loop(b: Box) -> list[Curve]:
    """The XY rectangle of a box, extruded from z0 to z1 [pieces.go box]."""
    return rounded_rect(b[0], b[2], b[1], b[3], (0.0, 0.0, 0.0, 0.0))


FOOT_OCTANT: Box = (-k.FOOT_FAR, -k.FOOT_PLANE, -k.FOOT_FAR, -k.FOOT_PLANE, -k.FOOT_FAR, -k.FOOT_PLANE)


def foot_octant_round() -> list[EdgeSel]:
    """The three edges that meet at (-5, -5, -5), rounded R`FootRound`."""
    v: Vec3 = (-k.FOOT_PLANE, -k.FOOT_PLANE, -k.FOOT_PLANE)
    return [line_at(v, X), line_at(v, Y), line_at(v, Z)]


def arm_box(dm: Dimensions) -> Box:
    w = dm.tongue_half_width
    return (-(w + 1), w + 1, k.ARM_BOX_FAR, k.ARM_BOX_NEAR, k.ARM_BOX_FAR, k.ARM_BOX_NEAR)


def slab_box(dm: Dimensions) -> Box:
    w = dm.tongue_half_width
    return (-w, w, -k.FOOT_FAR, -k.TONGUE_TIP, -k.FOOT_FAR, -k.TONGUE_TIP)


def slab_tip_round(dm: Dimensions) -> list[EdgeSel]:
    """[pieces.go edgeOperands] The seven slab edges rounded R0.75."""
    w, tt, far = dm.tongue_half_width, k.TONGUE_TIP, k.FOOT_FAR
    return [
        line_at((-w, -tt, -far), Z), line_at((w, -tt, -far), Z),
        line_at((-w, -tt, -far), X), line_at((-w, -tt, -tt), X),
        line_at((-w, -far, -tt), Y), line_at((w, -far, -tt), Y),
        line_at((-w, -far, -tt), X),
    ]


def ball_loop(r: float) -> list[Curve]:
    """[document.go drawBall] The semicircle below the X axis and its diameter, in (x, rho), revolved about X."""
    return [Arc((0.0, 0.0), (-r, 0.0), (r, 0.0)), Line((r, 0.0), (-r, 0.0))]


@dataclasses.dataclass(frozen=True)
class BarrelNumbers:
    rho_e: float
    c: float
    x_a: float
    length: float


def barrel_numbers() -> BarrelNumbers:
    """[pieces.go barrelNumbers]"""
    rho_e = math.sqrt(k.RU * k.RU - k.EDGE_HALF_LENGTH * k.EDGE_HALF_LENGTH)
    c = rho_e - 8.25
    x_a = (-c + math.sqrt(2 * k.RU * k.RU - c * c)) / 2
    return BarrelNumbers(rho_e, c, x_a, (k.BARREL_HALF_WIDTH - x_a) * math.sqrt(2) + k.BARREL_OVERRUN)


def barrel_loop() -> list[Curve]:
    """The outline of the barrel's middle region joined with its two small regions [pieces.go drawBarrel,
    barrelRegions], in (x, rho), revolved about X.

    # Deviation: drawn as this one loop. The gallery draws the whole Ru circle, the axis, the two verticals and the
    # two cone lines, and joins three of the regions they bound; the joined region is this loop."""
    n = barrel_numbers()
    hw, top = k.BARREL_HALF_WIDTH, n.rho_e + 1.5
    a: Point = (n.x_a, n.x_a + n.c)
    b: Point = (-n.x_a, n.x_a + n.c)
    return [
        Line((-hw, 0.0), (hw, 0.0)),
        Line((hw, 0.0), (hw, top)),
        Line((hw, top), a),
        Arc((0.0, 0.0), a, b),
        Line(b, (-hw, top)),
        Line((-hw, top), (-hw, 0.0)),
    ]


# --- center operands [pieces.go] ---


@dataclasses.dataclass(frozen=True)
class CutterPoints:
    rho_c: float
    crossing: Point  # where the tube line meets Ru, before the root round
    fillet_center: Point  # F
    on_circle: Point  # q: the root round's end on Ru
    on_tube: Point  # the root round's end on the tube


def cutter_points() -> CutterPoints:
    rho_c = math.sqrt(k.RU * k.RU - k.CENTER_CUT * k.CENTER_CUT)
    tr, r = k.CENTER_TUBE_RADIUS, k.ROOT_ROUND
    f_rho = tr + r
    f: Point = (f_rho, math.sqrt((k.RU - r) ** 2 - f_rho * f_rho))
    s = k.RU / (k.RU - r)
    return CutterPoints(
        rho_c=rho_c,
        crossing=(tr, math.sqrt(k.RU * k.RU - tr * tr)),
        fillet_center=f,
        on_circle=(f[0] * s, f[1] * s),
        on_tube=(tr, f[1]),
    )


def center_cutter_loop(dm: Dimensions) -> list[Curve]:
    """[pieces.go drawCenterCutter] In (rho, a) along the center's outward axis; the root round drawn as an arc."""
    cp = cutter_points()
    end = dm.center_tube_end
    p0: Point = (0.0, k.CUTTER_FLOOR)
    p1: Point = (k.CUTTER_RADIUS, k.CUTTER_FLOOR)
    p2: Point = (k.CUTTER_RADIUS, k.CENTER_CUT)
    p3: Point = (cp.rho_c, k.CENTER_CUT)
    c: Point = (k.CENTER_TUBE_RADIUS, end + k.CHAMFER_LEG)
    d: Point = (k.TUBE_END_INNER, end)
    e: Point = (0.0, end)
    return [
        Line(p0, p1), Line(p1, p2), Line(p2, p3),
        Arc((0.0, 0.0), p3, cp.on_circle),
        short_arc(cp.fillet_center, cp.on_circle, cp.on_tube),
        Line(cp.on_tube, c), Line(c, d), Line(d, e), Line(e, p0),
    ]


def center_bores_loop(dm: Dimensions) -> list[Curve]:
    """[pieces.go drawCenterBores] In (rho, a)."""
    shoulder = dm.center_shoulder
    top = dm.pocket_floor + k.POCKET_BORE_CLEAR
    return polyline([
        (0.0, k.BORES_FLOOR), (dm.center_bore_radius, k.BORES_FLOOR),
        (dm.center_bore_radius, shoulder - k.BORE_TOP_LEG), (dm.center_bore_top, shoulder),
        (k.COUNTERBORE_RADIUS, shoulder), (k.COUNTERBORE_RADIUS, top), (0.0, top),
    ])


# --- tiles and pockets [tiles.go] ---


@dataclasses.dataclass(frozen=True)
class Plate:
    """A rounded square of half-width `half` and corner radius `radius`, extruded from z0 for `height` in its own
    frame, with both cap loops chamfered `chamfer`."""

    half: float
    radius: float
    z0: float
    height: float
    chamfer: float

    def loop(self) -> list[Curve]:
        r = self.radius
        return rounded_rect(-self.half, -self.half, self.half, self.half, (r, r, r, r))


def tile_loop() -> list[Curve]:
    r = k.TILE_CORNER_RADIUS
    return rounded_rect(-k.TILE_HALF, -k.TILE_HALF, k.TILE_HALF, k.TILE_HALF, (r, r, r, r))


def bead_plate(p: Params) -> Plate | None:
    """The tile's bead plate, or None when TileBead is 0."""
    b = p.tile_bead
    if b <= 0:
        return None
    h = b + 0.35
    return Plate(k.TILE_HALF + b, k.TILE_CORNER_RADIUS + b, k.BEAD_LEVEL - h, 2 * h, b + 0.3)


def pocket_loop() -> list[Curve]:
    r = k.POCKET_CORNER_RADIUS
    return rounded_rect(-k.POCKET_HALF, -k.POCKET_HALF, k.POCKET_HALF, k.POCKET_HALF, (r, r, r, r))


POCKET_LENGTH = 1.0 + k.POCKET_DEPTH  # the pocket prism runs from 1.0 outside the face to the pocket floor


def groove_plate(p: Params) -> Plate | None:
    """The pocket's groove plate in `poses.groove_frame(pose, groove_h(p))`, or None when TileBead is 0."""
    b = p.tile_bead
    if b <= 0:
        return None
    h = groove_h(p)
    return Plate(k.TILE_HALF + b + 0.05, k.TILE_CORNER_RADIUS + b + 0.05, 0.0, 2 * h, b + 0.35)


def groove_h(p: Params) -> float:
    return p.tile_bead + 0.4207


# --- stack [stack.go] ---


def sleeve_loop() -> list[Curve]:
    """[stack.go drawSleeve] In (rho, a), trim 0; the journal-to-flange corner rounded R0.5 (an arc that adds
    material)."""
    r = k.SLEEVE_ROUND
    j, f, under, top = k.SLEEVE_JOURNAL_RADIUS, k.SLEEVE_FLANGE_RADIUS, k.SLEEVE_FLANGE_START, k.SLEEVE_TOP
    floor = top - k.SLEEVE_POCKET_DEEP
    b = k.SLEEVE_BORE_RADIUS
    t1: Point = (j, under - r)
    t2: Point = (j + r, under)
    return [
        Line((b, k.SEAT), (j, k.SEAT)),
        Line((j, k.SEAT), t1),
        short_arc((j + r, under - r), t1, t2),
        Line(t2, (f, under)),
        Line((f, under), (f, top)),
        Line((f, top), (j, top)),
        Line((j, top), (j, floor)),
        Line((j, floor), (b, floor)),
        Line((b, floor), (b, k.SEAT)),
    ]


def sleeve_volume() -> float:
    """The sleeve's volume by Pappus: 2 pi times the profile's first moment about the axis."""
    from .curves import loop_polygon

    pts = loop_polygon(sleeve_loop(), math.radians(0.05))
    n = len(pts)
    moment = 0.0
    for i in range(n):
        (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
        cr = x0 * y1 - x1 * y0
        moment += cr * (x0 + x1)
    return abs(2 * math.pi * moment / 6)


# --- core [core.go] ---


def cap_loop(floor: float, rho: float, top: float, r: float) -> list[Curve]:
    """[core.go drawCap] (0, floor) -> (rho, floor) -> (rho, top) -> (0, top), the corner at (rho, floor) rounded r."""
    s = 1.0 if top > floor else -1.0
    a: Point = (rho - r, floor)
    b: Point = (rho, floor + s * r)
    return [
        Line((0.0, floor), a),
        short_arc((rho - r, floor + s * r), a, b),
        Line(b, (rho, top)),
        Line((rho, top), (0.0, top)),
        Line((0.0, top), (0.0, floor)),
    ]


def bore_loop(dm: Dimensions) -> list[Curve]:
    """[core.go boreTool] In (rho, a) along the bore's axis."""
    return cap_loop(k.SEAT, k.K_BORE_RADIUS, dm.rk + k.BORE_REACH, k.BORE_FLOOR_ROUND)


def joint_bore_loop(dm: Dimensions, upper: bool) -> list[Curve]:
    """[core.go jointBore] In (rho, z) about the joint axis, built about Z and moved to the axis."""
    if upper:
        return cap_loop(k.JOINT_UPPER_FLOOR, k.JOINT_BORE_RADIUS, dm.rk + k.BORE_REACH, k.BORE_FLOOR_ROUND)
    return cap_loop(k.JOINT_LOWER_FLOOR, k.JOINT_BORE_RADIUS, -(dm.rk + k.BORE_REACH), k.BORE_FLOOR_ROUND)


def hemisphere_loop(rk: float, upper: bool) -> list[Curve]:
    """[core.go drawHemisphere] In (rho, z): the equator, the 0.5 seam rim chamfer, the arc to the pole, the axis."""
    phi = 0.5 / rk
    sign = 1.0 if upper else -1.0
    o: Point = (0.0, 0.0)
    equator: Point = (rk - k.SEAM_CHAMFER, 0.0)
    rim: Point = (rk * math.cos(phi), sign * rk * math.sin(phi))
    pole: Point = (0.0, sign * rk)
    arc = Arc(o, rim, pole) if upper else Arc(o, pole, rim)
    return [Line(o, equator), Line(equator, rim), arc, Line(pole, o)]


ROOF_EDGES = (2, 4)  # the roof edges of ROOF_POLYGON: their chamfer is 0.5 on the cap and sqrt(2)/2 on the roof face
ROOF_SIDE_EDGES = (0, 1, 3, 5)  # chamfered 0.5 after the roof edges


def roof_loop() -> list[Curve]:
    """[core.go drawRoof] In (across, height)."""
    return polyline(list(k.ROOF_POLYGON))


def roof_frame(u: Vec3, hgt: Vec3) -> Axes:
    """[core.go roofPrism] x = hgt x u (across), y = hgt, z = u, at 15.8 along u."""
    return (frames.scale(u, k.SEAM_ROOF_START), frames.cross(hgt, u), hgt, u)


def roof_length(dm: Dimensions) -> float:
    return dm.rk + k.ROOF_REACH - k.SEAM_ROOF_START


def offset_polygon_area(pts: tuple[Point, ...], offsets: tuple[float, ...]) -> float:
    """The area of the convex counterclockwise polygon pts with edge i (pts[i] to pts[i + 1]) moved inward by
    offsets[i]."""
    n = len(pts)
    lines: list[tuple[float, float, float]] = []  # inward unit normal (a, b) and c: a x + b y >= c inside
    for i in range(n):
        (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        a, b = -dy / ln, dx / ln
        lines.append((a, b, a * x0 + b * y0 + offsets[i]))
    out: list[Point] = []
    for i in range(n):
        a1, b1, c1 = lines[i - 1]
        a2, b2, c2 = lines[i]
        det = a1 * b2 - a2 * b1
        out.append(((c1 * b2 - c2 * b1) / det, (a1 * c2 - a2 * c1) / det))
    return polygon_area(out)


def roof_cap_area(chamfered: dict[int, float]) -> float:
    """The roof prism's start cap area after the chamfers so far: edge index -> its distance on the cap."""
    offsets = tuple(chamfered.get(i, 0.0) for i in range(len(k.ROOF_POLYGON)))
    return offset_polygon_area(k.ROOF_POLYGON, offsets)


ROOF_CAP_DISTANCE = k.SEAM_CHAMFER  # the roof edges' chamfer on the cap
ROOF_FACE_DISTANCE = math.sqrt(2) / 2  # and on the roof face


def frustum_loop(rk: float, rc: float) -> list[Curve]:
    """[core.go drawFrustum] In (r, t): built about Z (t along +Z) and turned onto the joint normal n."""
    t_s = math.sqrt(rk * rk - rc * rc)
    t0 = t_s - rc + k.FRUSTUM_TRUNCATION
    t_end = rk + 1.0
    return polyline([
        (0.0, t0), (k.FRUSTUM_TRUNCATION, t0), (rc + rk + 1.0 - t_s, t_end), (0.0, t_end),
    ])


def joint_normal(dm: Dimensions, jx: float, jy: float, upper: bool) -> Vec3:
    """[core.go bluntTool] n: where the joint axis meets the RK sphere, as a unit vector."""
    z = math.sqrt(dm.rk * dm.rk - (jx * jx + jy * jy))
    if not upper:
        z = -z
    return (jx / dm.rk, jy / dm.rk, z / dm.rk)


KEY_CENTERS: tuple[Vec3, Vec3] = ((k.JOINT_OFFSET, -k.JOINT_OFFSET, 0.0), (-k.JOINT_OFFSET, k.JOINT_OFFSET, 0.0))


def key_frame(origin: Vec3, up: bool) -> Axes:
    """[core.go keyFrame] x along (1, -1, 0), z = +Z for up and -Z otherwise."""
    long: Vec3 = (1 / math.sqrt(2), -1 / math.sqrt(2), 0.0)
    normal: Vec3 = Z if up else (0.0, 0.0, -1.0)
    return (origin, long, frames.cross(normal, long), normal)


def key_pocket_loop() -> list[Curve]:
    r = k.KEY_POCKET_ROUND
    return rounded_rect(-k.KEY_POCKET_LONG / 2, -k.KEY_POCKET_SHORT / 2, k.KEY_POCKET_LONG / 2,
                        k.KEY_POCKET_SHORT / 2, (r, r, r, r))


def key_pocket_frame(center: Vec3, upper: bool) -> Axes:
    z = -k.KEY_POCKET_REACH if upper else k.KEY_POCKET_REACH
    return key_frame((center[0], center[1], z), upper)


KEY_POCKET_LENGTH = k.KEY_POCKET_REACH + k.KEY_POCKET_DEPTH


def key_loop() -> list[Curve]:
    r = k.KEY_ROUND
    return rounded_rect(-k.KEY_LONG / 2, -k.KEY_SHORT / 2, k.KEY_LONG / 2, k.KEY_SHORT / 2, (r, r, r, r))


def key_body_frame(center: Vec3) -> Axes:
    return key_frame((center[0], center[1], -k.KEY_HEIGHT / 2), True)


def spider_loop() -> list[Curve]:
    """[core.go drawSpider] In (rho, z)."""
    return polyline(list(k.SPIDER_PROFILE))


def spider_boxes() -> tuple[Box, ...]:
    """[core.go coreS] The four side cuts."""
    e, r = k.SPIDER_EDGE, k.SPIDER_BOX_REACH
    return ((e, r, -r, r, -r, r), (-r, -e, -r, r, -r, r), (-r, r, e, r, -r, r), (-r, r, -r, -e, -r, r))
