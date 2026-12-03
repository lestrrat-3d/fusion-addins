"""Outlines of the printed pivot blocks and of their pockets in the cradle and the top plate.

Own copy of decad-gallery models/sevensegment pivot.go (pivotBlock, roundedPrism, pivotPocketTool, toSegment). A block
is built in its own frame: local x is s (across the rotor), local y is up and local z is u, at the +u end. The -u end
turns the block 180 degrees about local y before it goes onto the rotor's frame. Lengths are mm.
"""

from __future__ import annotations

from . import flags_common as fc
from . import frames
from .constants import CRADLE_THICK, JOURNAL_RADIUS, PRESS_FIT, ROTOR_HALF_LENGTH, SEAM
from .curves import Loop, Point
from .truth import SEGMENTS

# A block is 4.8 x 5.9 (s by z) and 1.807 long along u. A stepped cone stands on its rotor-side face: a 45 degree frustum
# from a diameter 4.0 base to the junction (diameter 1.49), then an 8 degree cone to a ball tip of R 0.45. The cone turns
# in the rotor's end bore and bears on the edge where the bore's r 0.9 cylinder meets its 45 degree mouth; the ball tips
# rest 0.2 from the bore floors. All lengths are mm along u from the rotor's middle [pivot.go].
PIVOT_WALL = ROTOR_HALF_LENGTH + 0.25  # the plates' end wall (u 18.625); the pocket opens through it
PIVOT_OUTER = PIVOT_WALL + 3.0  # the block's outer face (u 21.625); the pocket ends PRESS_FIT beyond
PIVOT_END_PLAY = 0.2  # the ball tip's distance from the bore floor at the modeled pose
PIVOT_BASE_R = 2.0  # the frustum's base on the block's face: diameter 4.0

# The 8 degree cone: sin, cos and tan of the half angle, as the gallery writes them.
PIVOT_CONE_SIN = 0.13917310096006544
PIVOT_CONE_COS = 0.9902680687415704
PIVOT_CONE_TAN = 0.14054083470239145
PIVOT_TIP_R = 0.45  # the ball tip

PIVOT_BORE_FLOOR = 15.85  # the rotor's end bore floor: 0.85 beyond type B's second pocket floor (u 15.0)
PIVOT_PIN_TIP = PIVOT_BORE_FLOOR + PIVOT_END_PLAY  # the ball tip's apex
PIVOT_TANGENT_R = PIVOT_TIP_R * PIVOT_CONE_COS  # where the cone meets the ball: r 0.4456
PIVOT_TANGENT_U = PIVOT_PIN_TIP + PIVOT_TIP_R * (1 - PIVOT_CONE_SIN)

# The cone's radial clearance at the bore's edge: 0.2 normal to the cone, plus the end play's rise along the cone.
PIVOT_TIGHT = 0.2 / PIVOT_CONE_COS
PIVOT_CLEAR = PIVOT_TIGHT + PIVOT_END_PLAY * PIVOT_CONE_TAN  # 0.2301
PIVOT_CONTACT_R = JOURNAL_RADIUS - PIVOT_CLEAR  # the pin's radius at the bore's edge, modeled: 0.6699
PIVOT_CONTACT_U = PIVOT_TANGENT_U + (PIVOT_CONTACT_R - PIVOT_TANGENT_R) / PIVOT_CONE_TAN  # the bore's edge: u 18.033
PIVOT_MOUTH_R = JOURNAL_RADIUS + (ROTOR_HALF_LENGTH - PIVOT_CONTACT_U)  # the 45 degree mouth's radius at the end face

# The frustum is the line r = u - PIVOT_FRUSTUM_C. The block's face is where it reaches the base radius; the junction is
# where it meets the cone.
PIVOT_FRUSTUM_C = PIVOT_CONTACT_U + PIVOT_END_PLAY - JOURNAL_RADIUS + 0.2 * 2 ** 0.5 + PIVOT_TIGHT
PIVOT_BLOCK_FROM = PIVOT_FRUSTUM_C + PIVOT_BASE_R  # the block's rotor-side face: u 19.818
PIVOT_BLOCK_LONG = PIVOT_OUTER - PIVOT_BLOCK_FROM
PIVOT_JUNCTION_U = (PIVOT_FRUSTUM_C + PIVOT_TANGENT_R - PIVOT_TANGENT_U * PIVOT_CONE_TAN) / (1 - PIVOT_CONE_TAN)
PIVOT_JUNCTION_R = PIVOT_JUNCTION_U - PIVOT_FRUSTUM_C

PIVOT_BLOCK_SIDE = 4.8  # the block's width, along s
PIVOT_BLOCK_HIGH = 2 * (CRADLE_THICK - 1.0 - PRESS_FIT)  # along z: 1.0 of cradle stays under its pocket (5.9)
PIVOT_CORNER_R = 0.675  # the block's rounds
PIVOT_POCKET_R = PIVOT_CORNER_R + PRESS_FIT
PIVOT_POCKET_HALF = PIVOT_BLOCK_SIDE / 2 + PRESS_FIT  # the pocket's half width along s
PIVOT_POCKET_LOW = PIVOT_BLOCK_HIGH / 2 + PRESS_FIT  # the pocket's floor, below the axis: 1.0 of cradle under it
PIVOT_POCKET_HIGH = SEAM + PIVOT_BLOCK_HIGH / 2 + PRESS_FIT  # its roof, above the axis, over the seam

ENDS: tuple[float, float] = (-1.0, 1.0)  # the rotor's -u end then its +u end, as in Parts.PivotBlocks[seg][0..1]

_IDENTITY: fc.Axes = ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
_TURN_ABOUT_UP: fc.Axes = ((0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0))


def pin_meridian() -> list[Point]:
    """The pin as an (r, z) section at the +u end [pivotPinMeridian]: it starts 0.1 inside the block (a cone that starts
    on the face is refused by decad), runs the 45 degree frustum to the junction and the 8 degree cone to the ball, and
    closes the ball tip in 8 chords. The ball is tangent to the cone, so its arc starts 8 degrees from the equator."""
    pts: list[Point] = [(0.0, PIVOT_BLOCK_FROM + 0.1), (PIVOT_BASE_R + 0.1, PIVOT_BLOCK_FROM + 0.1),
                        (PIVOT_JUNCTION_R, PIVOT_JUNCTION_U), (PIVOT_TANGENT_R, PIVOT_TANGENT_U)]
    arc = fc.quarter_round(0.0, PIVOT_PIN_TIP + PIVOT_TIP_R, PIVOT_TIP_R, -8, -90, 8)
    return pts + arc[1:]


def block_dims() -> tuple[float, float, float, float, float, float]:
    """The block's roundedPrism arguments: half, below, above, rad, u0, u1."""
    return (PIVOT_BLOCK_SIDE / 2, PIVOT_BLOCK_HIGH / 2, PIVOT_BLOCK_HIGH / 2, PIVOT_CORNER_R, PIVOT_BLOCK_FROM,
            PIVOT_OUTER)


def pocket_dims() -> tuple[float, float, float, float, float, float]:
    """The pocket's roundedPrism arguments, from 1 mm inside the end wall to PRESS_FIT past the block's outer face."""
    return (PIVOT_POCKET_HALF, PIVOT_POCKET_LOW, PIVOT_POCKET_HIGH, PIVOT_POCKET_R, PIVOT_WALL - 1,
            PIVOT_OUTER + PRESS_FIT)


def rounded_prism_sections(half: float, below: float, above: float, rad: float, u0: float, u1: float):
    """The two prisms whose intersection is a block or a pocket [roundedPrism]. Returns
    ((section outline, frame, start z, length), (plan outline, frame, start z, length)).

    The section prism (a rectangle across the rotor and z, its four long edges rounded) starts at u0; the plan prism (u
    by s, its corners rounded) starts 1 mm before it, so the near rounds lie outside the body and u0 is a plain face."""
    sec: Loop = fc.rect_loop(-half, half, -below, above, rad)
    plan: Loop = fc.rect_loop(u0 - 1, u1, -half, half, rad)
    plan_axes = fc.plane_axes((0.0, -below - 1, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))  # normal +Y
    return (sec, _IDENTITY, u0, u1 - u0 + 1), (plan, plan_axes, 0.0, below + above + 2)


def segment_axes(s: int, sgn: float) -> fc.Axes:
    """The frame that moves a body built at the +u end onto segment s's end sgn at turn 0 [toSegment]."""
    frame = fc.rotor_frame(s)
    return frame if sgn > 0 else frames.compose(frame, _TURN_ABOUT_UP)


def block_bounds(s: int, sgn: float) -> tuple[float, float, float, float, float, float]:
    """The expected bounding box of the block at segment s's end sgn in the model frame: the ball tip's apex to the outer
    face along u, the block's width along s and its height about the axis (rounds and the pin cone stay inside it)."""
    half, below, above, _, _, u1 = block_dims()
    corners = [fc.plan(s, sgn * u, sv) for u in (PIVOT_PIN_TIP, u1) for sv in (-half, half)]
    xs, ys = [c[0] for c in corners], [c[1] for c in corners]
    return (min(xs), min(ys), fc.ROTOR_AXIS_Z - below, max(xs), max(ys), fc.ROTOR_AXIS_Z + above)


ALL_ENDS: tuple[tuple[int, float], ...] = tuple((s, sgn) for s in SEGMENTS for sgn in ENDS)
