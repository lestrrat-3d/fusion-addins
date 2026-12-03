"""Outlines of the flag sliders: the three types (a, g, d; b, c; e, f), the blade extension, the rooted tongue with its
drive cone, the integral groove pin of b to f, and the separate keyed groove pin of a, g and d with its hole. Own copy of
decad-gallery models/sevensegment sliders.go and groovepin.go.

Heights are model z in mm, at the unlit build pose; a lit slider is moved up by TRAVEL as a whole. An a, g or d slider body
is also built GROOVE_PIN_RAISE higher than these heights (its pin hole is cut first, then the body is moved).
"""

from __future__ import annotations

import dataclasses
import math

from . import flags_common as fc
from .constants import OFF_RADIUS, PIN_LENGTH, PIN_RADIUS, SHAFT_Z, STEM_THICKNESS, WALL_CHAMFER
from .curves import Arc, Curve, Line, Loop, Point
from .truth import SEG_E, SEG_F, SEG_A, SEG_D, SEG_G, station

SLIDER_PIN_Z = SHAFT_Z + OFF_RADIUS  # z of the groove pin's axis at the unlit pose: on the groove's off radius
SLIDER_STEM_FROM = SLIDER_PIN_Z - 5.25  # z where the stem starts
SLIDER_PIN_R = PIN_RADIUS
SLIDER_PIN_ROUND = 0.5
SLIDER_PIN_CHAMFER = 0.3
PIN_AXIS_Z = fc.ROTOR_AXIS_Z - 2.625  # the drive axis at the unlit build pose of a, g and d
SLIDER_HEAD_TOP = PIN_AXIS_Z - 12.075  # head or arm top at the build pose (unlit)
TONGUE_ROOT_DIP = 0.03  # how far the tongue's root rounds bottom out inside the head
BLADE_RIDGE_Z = SLIDER_HEAD_TOP + 16.125  # top of the blade's gable
BLADE_SHOULDER_Z = SLIDER_HEAD_TOP + 15.225
BLADE_EXT_OVERLAP = 0.1
BLADE_EXT_LENGTH = 1.8  # the blade extension beyond the arm, before its overlap
STEM_CHAMFER = WALL_CHAMFER  # the 0.5 "Surface edge finishing" chamfer of the stem's two large faces
TONGUE_END_GAP = 1.95  # the end cutter's lower line lies this far below the head top
PIN_STATION_AGD = 2.25  # the drive axis's distance from the stem along s, a, g, d
PIN_STATION_BC = 22.5  # along x, b and c
PIN_STATION_EF = 27.0  # along x, e and f
TONGUE_WIDTH = 2.1  # the tongue strip's width along s
# Root r 1.05 and feet 1.2, not 1.2 and 1.35: the gallery's kernel refuses the stem's 0.5 chamfer next to a root round of
# about 1.15 or more (sliders.go). The numbers are the gallery's, so they stay.
TONGUE_ROOT_R = 1.05  # the tongue's root rounds
TONGUE_FOOT = 1.2  # the feet where they meet the head
SLIDER_HALF_WIDE = 5.25  # half the stem's width along the rotor axis of a, g and d, and along x of b to f
STEM_HALF_AGD = SLIDER_HALF_WIDE  # the a, g, d stem's extent along x (extruded x -5.25 to 5.25)
BF_THICK = STEM_THICKNESS  # the b-f profile's extent along y
AGD_THICK = 2 * SLIDER_HALF_WIDE

# The drive cone [sliders.go]. A base 4.2 across on the tongue's end disc, off the drive axis toward the rotor axis and
# down, where the notch has room, and a section that thins to a small tip. The cone stands on the drive axis the whole
# way down: a buttress, the hull of the junction circle and the end disc, joins them, so its front is a vertical wall and
# its back a slope, and no face points down.
CONE_DISC_R = 2.10  # the end disc that carries the base
CONE_TAU = 0.97  # the buttress's top section is the hull of the junction circle and this fraction of the way to the disc
CONE_OFFSET = 1.90  # the base centre's distance from the drive axis
CONE_OFFSET_DEG = 235.0  # its direction in the sweep frame: 180 is toward the rotor axis, 270 down
CONE_DISC_ROUND = 0.5  # the inside rounds where the disc meets the strip's sides
CONE_HALF_ANGLE = 8.0  # the right cone's half angle, degrees
CONE_PLAY = 1.0  # the slider's play along the rotor axis, either way
CONE_INSERT_R = 0.95  # the section at the pocket mouth at the full insertion (+CONE_PLAY)
CONE_FIT = 0.20  # the pocket's clearance round that section
CONE_SPAN = 2.55  # from the tongue face to the pocket mouth
CONE_JOIN = 1.30  # the junction of the buttress and the right cone lies this far outside the pocket mouth
CONE_ENGAGE = 2.85  # from the pocket mouth to the tip
CONE_CHAMFER = 0.15  # the tip's chamfer
CONE_SLOPE = math.tan(math.radians(CONE_HALF_ANGLE))
CONE_MOUTH_R = CONE_INSERT_R - CONE_PLAY * CONE_SLOPE  # the section at the mouth at the nominal pose: 0.809
CONE_JOIN_R = CONE_MOUTH_R + CONE_JOIN * CONE_SLOPE  # the section at the junction: 0.992
CONE_TIP_R = CONE_MOUTH_R - CONE_ENGAGE * CONE_SLOPE  # the section at the tip, before its chamfer: 0.409
CONE_LENGTH = CONE_JOIN + CONE_ENGAGE  # the right cone's length: 4.15
CONE_OFFSET_W = -CONE_OFFSET * math.cos(math.radians(CONE_OFFSET_DEG))  # toward the rotor axis along w: 1.090
CONE_OFFSET_Z = CONE_OFFSET * math.sin(math.radians(CONE_OFFSET_DEG))  # its height from the drive axis: -1.556

# The separate keyed groove pin of a, g and d and the blind hole it slides into [groovepin.go]. These sliders print on
# their -X face, so the pin is a body of its own; the export cuts it into two halves on x = 0, each printed flat.
GROOVE_PIN_CLEARANCE = 0.20  # radial clearance of the pin's round in the hole (Tight)
GROOVE_PIN_SHANK = 4.0  # the pin's length inside the stem
GROOVE_PIN_FLOOR_GAP = 0.20  # the gap from the pin's root end to the hole's floor
GROOVE_PIN_CHAMFER = 0.3  # the working part's tip chamfer
GROOVE_PIN_ROOT_CH = 0.55  # the root's 45 degree chamfer: the floor round 0.75 less the floor gap
GROOVE_PIN_WING_IN = 0.10  # the wing flank is pulled in this far from tangent to the round
GROOVE_PIN_TAPER = 30.0  # the wings end in a cone of this half angle, degrees
GROOVE_PIN_FLOOR_R = 0.75  # the round on the hole floor's edges
GROOVE_PIN_HOLE_ROOF = 1.0  # how far the hole's cutter stands out past the stem's face
GROOVE_PIN_RAISE = fc.GROOVE_PIN_RAISE


def is_agd(s: int) -> bool:
    return s in (SEG_A, SEG_G, SEG_D)


def is_ef(s: int) -> bool:
    return s in (SEG_E, SEG_F)


def agd_polygon() -> tuple[list[Point], dict[int, float]]:
    """The a, g, d main profile in (w, z), w relative to the slider's station, and its rounds."""
    zh, sh, rz = SLIDER_HEAD_TOP, BLADE_SHOULDER_Z, BLADE_RIDGE_Z
    h = STEM_THICKNESS / 2
    v = [(-h, SLIDER_STEM_FROM), (h, SLIDER_STEM_FROM), (h, zh - 2.475), (3.6, zh - 1.575), (3.6, zh),
         (-10.05, zh), (-10.05, sh), (-10.875, rz), (-11.7, sh), (-11.7, zh), (-12.9, zh),
         (-12.9, zh - 3.0), (-h, zh - 3.0)]
    return v, {5: 0.9, 9: 0.9, 12: 1.5}


def agd_loop() -> Loop:
    v, radii = agd_polygon()
    return fc.rounded_loop(v, radii)


def blade_x(s: int) -> tuple[float, float]:
    """The b-f blade's x range (bL, bR): the blade is 1.65 thick."""
    return (-14.7, -13.05) if is_ef(s) else (13.05, 14.7)


def bf_polygon(s: int) -> tuple[list[Point], dict[int, float]]:
    """The b-f main profile (stem, arm, head and blade) in (x, z), and its rounds. The arm points to +x for b and c and
    to -x for e and f."""
    zh, za = SLIDER_HEAD_TOP, SLIDER_HEAD_TOP - 3.75
    sh, rz = BLADE_SHOULDER_Z, BLADE_RIDGE_Z
    bl, br = blade_x(s)
    mid = (bl + br) / 2
    h = SLIDER_HALF_WIDE
    if not is_ef(s):
        v = [(-h, SLIDER_STEM_FROM), (h, SLIDER_STEM_FROM), (h, za), (26.85, za), (26.85, zh), (br, zh), (br, sh),
             (mid, rz), (bl, sh), (bl, zh), (-h, zh)]
        return v, {2: 1.875, 5: 0.9, 9: 0.9}
    v = [(-h, SLIDER_STEM_FROM), (h, SLIDER_STEM_FROM), (h, zh), (br, zh), (br, sh), (mid, rz), (bl, sh),
         (bl, zh), (-29.25, zh), (-29.25, za), (-h, za)]
    return v, {3: 0.9, 7: 0.9, 10: 1.875}


def bf_loop(s: int) -> Loop:
    v, radii = bf_polygon(s)
    return fc.rounded_loop(v, radii)


# The stem's 0.5 chamfers (gallery sliders.go finishSlider: edgefinish.ChamferRuns on the stem's two large faces, every
# run of their outer loops of LongEdgeRun or more). Edges are straight or circular, in model mm.
LONG_EDGE_RUN = 20.0  # gallery edgefinish.LongEdgeRun: the arc length from which a boundary run is long
_TANGENT_COS = 1 - 5e-7  # gallery edgefinish tangentCos: below this two edge directions at a joint are a corner


@dataclasses.dataclass(frozen=True)
class StemEdge:
    """One edge of a stem face's outer loop: a line from a to b, or the arc about `center` between a and b."""

    a: tuple[float, float, float]
    b: tuple[float, float, float]
    center: tuple[float, float, float] | None = None  # None: a line

    @property
    def length(self) -> float:
        if self.center is None:
            return math.dist(self.a, self.b)
        r = math.dist(self.a, self.center)
        v0 = (self.a[0] - self.center[0], self.a[1] - self.center[1], self.a[2] - self.center[2])
        v1 = (self.b[0] - self.center[0], self.b[1] - self.center[1], self.b[2] - self.center[2])
        cos = sum(p * q for p, q in zip(v0, v1)) / (r * r)
        return r * math.acos(max(-1.0, min(1.0, cos)))


def _tangent(c: Curve, at: Point) -> Point:
    """The unit tangent of curve c at its end point `at`, as an undirected direction."""
    if isinstance(c, Line):
        dx, dy = c.end[0] - c.start[0], c.end[1] - c.start[1]
    else:
        dx, dy = -(at[1] - c.center[1]), at[0] - c.center[0]
    n = math.hypot(dx, dy)
    return (dx / n, dy / n)


def _curve_length(c: Curve) -> float:
    if isinstance(c, Line):
        return math.dist(c.start, c.end)
    r = math.dist(c.center, c.start)
    a0 = math.atan2(c.start[1] - c.center[1], c.start[0] - c.center[0])
    a1 = math.atan2(c.end[1] - c.center[1], c.end[0] - c.center[0])
    return r * ((a1 - a0) % (2 * math.pi))


def loop_runs(loop: Loop) -> list[list[Curve]]:
    """[edgefinish.Runs] The loop's curves, in loop order, split at its corners into tangent-continuous runs."""
    n = len(loop)
    breaks = []
    for i, c in enumerate(loop):
        nxt = loop[(i + 1) % n]
        joint = next(p for p in (c.start, c.end) if p in (nxt.start, nxt.end))
        d1, d2 = _tangent(c, joint), _tangent(nxt, joint)
        breaks.append(abs(d1[0] * d2[0] + d1[1] * d2[1]) < _TANGENT_COS)  # a corner after curve i
    if not any(breaks):
        return [list(loop)]
    start = (breaks.index(True) + 1) % n  # the first curve after a corner
    runs: list[list[Curve]] = []
    cur: list[Curve] = []
    for k in range(n):
        i = (start + k) % n
        cur.append(loop[i])
        if breaks[i]:
            runs.append(cur)
            cur = []
    return runs


def _stem_edge(c: Curve, face_y: float) -> StemEdge:
    """A profile curve in (x, z) on the plane y = face_y as a model edge."""
    a, b = (c.start[0], face_y, c.start[1]), (c.end[0], face_y, c.end[1])
    if isinstance(c, Line):
        return StemEdge(a, b)
    return StemEdge(a, b, (c.center[0], face_y, c.center[1]))


def stem_chamfer_runs(s: int) -> list[list[StemEdge]]:
    """The runs of the stem's two large faces that take the 0.5 chamfer, on the slider's profile prism at station(s).

    b to f: the prism's two faces at y = station -+ 1/2 stem are the profile; a run is long from LONG_EDGE_RUN. A run that
    reaches above the head top is left out: the blade extension (+y face) and the tongue (-y face) are joined there.
    a, g, d: the faces are the stem's sides; their only long runs are the stem's vertical edges at x = +-5.25."""
    yi, h = station(s), STEM_THICKNESS / 2
    out: list[list[StemEdge]] = []
    if is_agd(s):
        # The profile's edges at w = -h and w = +h run from the foot to the first corner: zh - 3.0 and zh - 2.475.
        for w, top in ((-h, SLIDER_HEAD_TOP - 3.0), (h, SLIDER_HEAD_TOP - 2.475)):
            for x in (-SLIDER_HALF_WIDE, SLIDER_HALF_WIDE):
                out.append([StemEdge((x, yi + w, SLIDER_STEM_FROM), (x, yi + w, top))])
        return out
    loop = bf_loop(s)
    for face_y in (yi - h, yi + h):
        for run in loop_runs(loop):
            if sum(_curve_length(c) for c in run) < LONG_EDGE_RUN:
                continue
            if any(max(c.start[1], c.end[1]) > SLIDER_HEAD_TOP + 1e-6 for c in run):
                continue
            out.append([_stem_edge(c, face_y) for c in run])
    return out


def blade_extension(s: int) -> list[Point]:
    """The b-f blade extension beyond the arm, in (x, z)."""
    bl, br = blade_x(s)
    return [(bl, SLIDER_HEAD_TOP), (br, SLIDER_HEAD_TOP), (br, BLADE_SHOULDER_Z), ((bl + br) / 2, BLADE_RIDGE_Z),
            (bl, BLADE_SHOULDER_Z)]


def to_axis(u_is_x: bool) -> float:
    """+1 when the rotor axis lies toward +w from the drive axis along the tongue sketch's w coordinate, -1 when it
    lies toward -w [toAxis]."""
    return -1.0 if u_is_x else 1.0


def hull_loop(c1: Point, r1: float, c2: Point, r2: float) -> Loop:
    """The hull of circle 1 (centre c1, radius r1) and circle 2 (c2, r2), r1 >= r2 [hullLoop]: arc 1 on the far side of
    circle 1, the lower tangent, arc 2 on the far side of circle 2, the upper tangent."""
    th = math.atan2(c2[1] - c1[1], c2[0] - c1[0])
    bt = math.acos((r1 - r2) / math.hypot(c2[0] - c1[0], c2[1] - c1[1]))

    def pt(c: Point, r: float, a: float) -> Point:
        return (c[0] + r * math.cos(a), c[1] + r * math.sin(a))

    t1p, t1m = pt(c1, r1, th + bt), pt(c1, r1, th - bt)
    t2p, t2m = pt(c2, r2, th + bt), pt(c2, r2, th - bt)
    return [Arc(c1, t1p, t1m), Line(t1m, t2m), Arc(c2, t2m, t2p), Line(t2p, t1p)]


def tongue_outline(sl: float, sr: float, dc: float, zc: float, jw: float, jz: float) -> Loop:
    """The tongue in (w, z) [tongueOutline]: the strip [sl, sr] with its feet and r 1.05 root rounds at the head, its two
    sides up to the end disc of radius CONE_DISC_R about (dc, zc), and the two CONE_DISC_ROUND inside rounds that join
    each side to it. The end is the hull of that disc and the junction circle of radius CONE_JOIN_R about the drive axis
    (jw, jz): the disc's arc round the back, two tangent lines and the junction circle's arc at the front."""
    zh = SLIDER_HEAD_TOP
    rr, ft = TONGUE_ROOT_R, TONGUE_FOOT
    zr = zh + rr - TONGUE_ROOT_DIP
    big, rf = CONE_DISC_R, CONE_DISC_ROUND
    # The inside rounds' centres lie outside the strip's side and outside the disc: rf from the side, big + rf from the
    # disc centre.
    f_r = (sr + rf, zc - math.sqrt((big + rf) ** 2 - (sr + rf - dc) ** 2))
    f_l = (sl - rf, zc - math.sqrt((big + rf) ** 2 - (sl - rf - dc) ** 2))

    def on_disc(f: Point) -> Point:
        dx, dy = f[0] - dc, f[1] - zc
        d = math.hypot(dx, dy)
        return (dc + big * dx / d, zc + big * dy / d)

    t_r, t_l = on_disc(f_r), on_disc(f_l)
    right: list[Point] = [(sr + ft, zh - ft), (sr + ft, zr - rr)]
    right += fc.quarter_round(sr + rr, zr, rr, 270, 180, 8)
    left = fc.quarter_round(sl - rr, zr, rr, 0, -90, 8)
    left = left + [(sl - ft, zr - rr), (sl - ft, zh - ft)]
    side_r, side_l = (sr, f_r[1]), (sl, f_l[1])
    # The two external tangents of the disc and the junction circle: normals at th -+ bt, th the direction from the disc
    # to the junction circle, taken counter-clockwise from the right round's point on the disc.
    rj = CONE_JOIN_R
    th = math.atan2(jz - zc, jw - dc)
    bt = math.acos((big - rj) / math.hypot(jw - dc, jz - zc))
    a_r0 = math.atan2(t_r[1] - zc, t_r[0] - dc)

    def norm(a: float) -> float:
        while a < a_r0:
            a += 2 * math.pi
        while a >= a_r0 + 2 * math.pi:
            a -= 2 * math.pi
        return a

    n1, n2 = sorted((norm(th - bt), norm(th + bt)))

    def pt(cw: float, cz: float, r: float, a: float) -> Point:
        return (cw + r * math.cos(a), cz + r * math.sin(a))

    t_d1, t_j1, t_j2, t_d2 = pt(dc, zc, big, n1), pt(jw, jz, rj, n1), pt(jw, jz, rj, n2), pt(dc, zc, big, n2)
    out: Loop = []
    for a, b in zip(right, right[1:]):
        out.append(Line(a, b))
    out.append(Line(right[-1], side_r))
    out.append(Arc(f_r, t_r, side_r))  # counter-clockwise from the disc to the side: the round turns outward
    out.append(Arc((dc, zc), t_r, t_d1))
    out.append(Line(t_d1, t_j1))
    out.append(Arc((jw, jz), t_j1, t_j2))
    out.append(Line(t_j2, t_d2))
    out.append(Arc((dc, zc), t_d2, t_l))
    out.append(Arc(f_l, side_l, t_l))
    out.append(Line(side_l, left[0]))
    for a, b in zip(left, left[1:]):
        out.append(Line(a, b))
    out.append(Line(left[-1], right[0]))
    return out


def tongue_cutter(ue: float, zp: float) -> list[Point]:
    """The tongue's end cutter in (u, z): it removes everything past ue except the root rounds to the head."""
    ztop = zp + 4.5
    rr, ft = TONGUE_ROOT_R, TONGUE_FOOT
    zc_e = SLIDER_HEAD_TOP + rr - TONGUE_ROOT_DIP
    far = ue + 2.0
    cv: list[Point] = [(ue, ztop)]
    cv += fc.quarter_round(ue + rr, zc_e, rr, 180, 270, 8)
    cv += [(ue + ft, zc_e - rr), (ue + ft, SLIDER_HEAD_TOP - TONGUE_END_GAP),
           (far, SLIDER_HEAD_TOP - TONGUE_END_GAP), (far, ztop)]
    return cv


def drive_cone_meridian() -> list[Point]:
    """The right cone's (r, z) section, z along the drive axis from the junction plane: radius CONE_JOIN_R there, 8
    degrees down to the tip, the tip chamfered CONE_CHAMFER."""
    r_end = CONE_TIP_R + CONE_CHAMFER * CONE_SLOPE  # the radius where the chamfer starts, CONE_CHAMFER back from the tip
    return [(0.0, 0.0), (CONE_JOIN_R, 0.0), (r_end, CONE_LENGTH - CONE_CHAMFER), (r_end - CONE_CHAMFER, CONE_LENGTH),
            (0.0, CONE_LENGTH)]


def groove_pin_meridian() -> list[Point]:
    """The integral groove pin of b to f [pin]: its (r, s) section, s along +Y from the stem's +Y face; it starts 0.5
    inside the stem."""
    rd, top = SLIDER_PIN_ROUND, SLIDER_PIN_R + SLIDER_PIN_ROUND
    v: list[Point] = [(0.0, -rd), (top, -rd)]  # (r, s)
    for s, r in fc.quarter_round(rd, top, rd, 180, 270, 8):
        v.append((r, s))
    v += [(SLIDER_PIN_R, fc.PIN_LENGTH - SLIDER_PIN_CHAMFER), (SLIDER_PIN_R - SLIDER_PIN_CHAMFER, fc.PIN_LENGTH),
          (0.0, fc.PIN_LENGTH)]
    return v


@dataclasses.dataclass(frozen=True)
class Tongue:
    """The arguments of the gallery's rootedTongue."""

    u_is_x: bool
    ua: float  # the print face
    ue: float  # the cone face
    sl: float
    sr: float
    sc: float  # the drive axis, along w
    zp: float  # the drive axis's height

    @property
    def dc(self) -> float:
        """The end disc's centre along w."""
        return self.sc + to_axis(self.u_is_x) * CONE_OFFSET_W

    @property
    def zc(self) -> float:
        """The end disc's centre height."""
        return self.zp + CONE_OFFSET_Z

    @property
    def outline(self) -> Loop:
        return tongue_outline(self.sl, self.sr, self.dc, self.zc, self.sc, self.zp)

    @property
    def hull_length(self) -> float:
        return self.ue + 1.6 - self.ua

    @property
    def _w_lo(self) -> float:
        return min(self.sl, self.dc - CONE_DISC_R)

    @property
    def cutter_length(self) -> float:
        return max(self.sr, self.dc + CONE_DISC_R) - self._w_lo + 4.5

    @property
    def cutter_at(self) -> float:
        return self._w_lo - 2.25

    @property
    def uj(self) -> float:
        """The junction plane of the buttress and the right cone, along u."""
        return self.ue + CONE_SPAN - CONE_JOIN

    def plane_point(self, w: float, z: float) -> Point:
        """A (w, z) point in the coordinates of the planes u = const that `section_axes` maps: (w, z) when u is X,
        (z, w) when u is Y [rootedTongue plane]."""
        return (w, z) if self.u_is_x else (z, w)

    @property
    def section_axes(self) -> fc.Axes:
        """The frame whose local z is u and whose local (x, y) are `plane_point`'s coordinates."""
        if self.u_is_x:
            return ((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))
        return ((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))

    def buttress_section(self, t: float) -> Loop:
        """The buttress's section at fraction t: the hull of the junction circle and the circle at fraction t of the way
        from the end disc to the junction circle (centre and radius interpolated). t = 0 lies on the tongue's end face,
        t = CONE_TAU on the junction plane."""
        cw, cz = self.sc + (1 - t) * (self.dc - self.sc), self.zp + (1 - t) * (self.zc - self.zp)
        rr = (1 - t) * CONE_DISC_R + t * CONE_JOIN_R
        return hull_loop(self.plane_point(cw, cz), rr, self.plane_point(self.sc, self.zp), CONE_JOIN_R)

    @property
    def cone_axes(self) -> fc.Axes:
        """The right cone's frame: origin on the drive axis at the junction plane, local z along +u."""
        if self.u_is_x:
            return ((self.uj, self.sc, self.zp), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))
        return ((self.sc, self.uj, self.zp), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))


def tongue_for(s: int) -> Tongue:
    yi = station(s)
    if is_agd(s):
        return Tongue(True, -SLIDER_HALF_WIDE, -2.85, yi + PIN_STATION_AGD - TONGUE_WIDTH, yi + PIN_STATION_AGD,
                      yi + PIN_STATION_AGD, PIN_AXIS_Z)
    zp = PIN_AXIS_Z + fc.raise_(s)
    if is_ef(s):
        sl = -PIN_STATION_EF
        return Tongue(False, yi - STEM_THICKNESS / 2, yi - 0.3, sl, sl + TONGUE_WIDTH, sl, zp)
    return Tongue(False, yi - STEM_THICKNESS / 2, yi - 0.3, PIN_STATION_BC, PIN_STATION_BC + TONGUE_WIDTH, PIN_STATION_BC, zp)


# ---- the separate groove pin of a, g and d ----------------------------------------------------------------------


def groove_pin_root(s: int) -> float:
    """The y of the separate groove pin's root end: GROOVE_PIN_SHANK inside the stem's +Y face."""
    return station(s) + STEM_THICKNESS / 2 - GROOVE_PIN_SHANK


def groove_pin_axes(s: int) -> fc.Axes:
    """The separate pin's frame: origin on its axis at its root end, at the unlit pin height (on the groove's
    centreline); local z along +Y, local x along +Z and local y along +X."""
    return ((0.0, groove_pin_root(s), SLIDER_PIN_Z), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))


def groove_pin_round() -> list[Point]:
    """[groovePin] The pin's round as an (r, z) section from its root end: radius PIN_RADIUS over GROOVE_PIN_SHANK +
    PIN_LENGTH, the root chamfered 0.55 at 45 degrees and the tip 0.3."""
    rad, length = PIN_RADIUS, GROOVE_PIN_SHANK + PIN_LENGTH
    ch, c = GROOVE_PIN_ROOT_CH, GROOVE_PIN_CHAMFER
    return [(0.0, 0.0), (rad - ch, 0.0), (rad, ch), (rad, length - c), (rad - c, length), (0.0, length)]


def groove_pin_wings() -> list[Point]:
    """[groovePin] The wing octagon in the pin frame's (x, y) = (z - pin z, x): flats at |x| = PIN_RADIUS and flanks
    |x| + |z| = PIN_RADIUS sqrt 2 - 0.1, closed inside the round; extruded GROOVE_PIN_SHANK from the root end."""
    rad = PIN_RADIUS
    k = rad * math.sqrt(2) - GROOVE_PIN_WING_IN
    zf = k - rad
    xi = 1.5
    zi = k - xi
    xz = [(rad, -zf), (rad, zf), (xi, zi), (-xi, zi), (-rad, zf), (-rad, -zf), (-xi, -zi), (xi, -zi)]
    return [(z, x) for x, z in xz]


def groove_pin_envelope() -> list[Point]:
    """[groovePin] The wings' envelope as an (r, z) section from the root end: r 2.6 over the shank, the 45 degree root
    cone, a 30 degree cone that crosses the round 0.1 inside the stem face, then PIN_RADIUS - 0.05 past it."""
    rad = PIN_RADIUS
    tn = math.tan(math.radians(GROOVE_PIN_TAPER))
    sx = GROOVE_PIN_SHANK - 0.1
    root_r = rad - GROOVE_PIN_ROOT_CH - 0.1
    return [(0.0, 0.0), (root_r, 0.0), (2.6, 2.6 - root_r), (2.6, sx - (2.6 - rad) / tn), (rad - 0.05, sx + 0.05 / tn),
            (rad - 0.05, GROOVE_PIN_SHANK + 0.05), (0.0, GROOVE_PIN_SHANK + 0.05)]


def groove_pin_hole_axes(s: int) -> fc.Axes:
    """The hole cutter's frame [groovePinHole]: origin on the hole's axis at its floor, GROOVE_PIN_SHANK +
    GROOVE_PIN_FLOOR_GAP inside the stem's +Y face, GROOVE_PIN_RAISE below the pin's axis (the body is raised by that
    much afterwards); local z along +Y, local x along +Z and local y along +X."""
    floor = station(s) + STEM_THICKNESS / 2 - GROOVE_PIN_SHANK - GROOVE_PIN_FLOOR_GAP
    return ((0.0, floor, SLIDER_PIN_Z - fc.raise_(s)), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))


GROOVE_PIN_HOLE_LENGTH = GROOVE_PIN_SHANK + GROOVE_PIN_FLOOR_GAP + GROOVE_PIN_HOLE_ROOF  # from the floor out past the face


def groove_pin_hole_loop() -> Loop:
    """[groovePinHole] The keyed hole in the hole frame's (x, y) = (z - hole z, x): a circle of radius PIN_RADIUS + 0.2
    whose two arcs face +-z, and 45 degree V faces tangent to them that meet in sharp apexes at x = +-r sqrt 2."""
    rh = PIN_RADIUS + GROOVE_PIN_CLEARANCE
    c: Point = (0.0, 0.0)

    def at(deg: float) -> Point:
        a = math.radians(deg)
        return (rh * math.cos(a), rh * math.sin(a))

    p_m45, p45, p135, p225 = at(-45), at(45), at(135), at(225)
    apex_p, apex_m = (0.0, rh * math.sqrt(2)), (0.0, -rh * math.sqrt(2))
    return [Arc(c, p_m45, p45), Line(p45, apex_p), Line(apex_p, p135), Arc(c, p135, p225), Line(p225, apex_m),
            Line(apex_m, p_m45)]
