"""Validate and Derive [params.go]. Messages are the gallery's, `cubepuzzle: ` prefix included.

Numbers in messages print like Go's %g (shortest form), through report.fmt_num.
"""

from __future__ import annotations

import math

from . import placement
from .constants import (
    BORE_TOP_LEG,
    CENTER_BOLT_LENGTH,
    CENTER_CAVITY_OFFSET,
    EDGE_HALF_LENGTH,
    FOOT_PLANE,
    HALF_SIZE,
    J1_MAX_INNER_ROUND,
    J1_MAX_RADIAL_CLEARANCE,
    JOINT_BOLT_LENGTH,
    JOINT_CAVITY,
    JOINT_HEAD_HEIGHT,
    JOINT_OFFSET,
    LOBE_ROOT_ROUND,
    LOBE_ROOT_ROUND_WIDE,
    LOBE_TIE_MARGIN,
    MIN_JUNCTION_MARGIN,
    MIN_POCKET_MARGIN,
    MIN_SUPPORT_SIZE,
    POCKET_CORNER_RADIUS,
    POCKET_DEPTH,
    POCKET_HALF,
    RANGE_TOLERANCE,
    RIN,
    RU,
    SEAT,
    SLEEVE_FLANGE_RADIUS,
    SLEEVE_FLANGE_START,
    SLEEVE_JOURNAL_RADIUS,
    SLEEVE_TOP,
    TILE_THICKNESS,
)
from .fasteners import Site
from .frames import Vec3
from .junctions import j1_loop, lobe_round
from .params import CORE_SPHERE, CORE_SPIDER, Dimensions, Params, frame_is_valid, has_default_piece_geometry
from .report import fmt_num


class ValidationError(ValueError):
    """An input outside the gallery's rules; the message is the gallery's."""


def in_range(v: float, lo: float, hi: float) -> bool:
    """lo <= v <= hi with the permissive tolerance. NaN and infinities fail [params.go inRange]."""
    return v >= lo - RANGE_TOLERANCE and v <= hi + RANGE_TOLERANCE


def validate(p: Params) -> None:
    """[params.go Validate] Check the gallery fields in order, then the add-in inputs."""
    if p.core not in (CORE_SPHERE, CORE_SPIDER):
        raise ValidationError(f"cubepuzzle: Core must be CoreSphere or CoreSpider, got {int(p.core)}")
    fields = (
        ("RadialClearance", p.radial_clearance, 0.45, 0.60),
        ("SideClearance", p.side_clearance, 0.45, 0.60),
        ("FaceRound", p.face_round, 2.5, 3.0),
        ("InnerRound", p.inner_round, 5.0, min(6.0, p.face_round + 3.0)),
        ("CenterInnerRound", p.center_inner_round, p.face_round + 1.0, p.face_round + 3.0),
        ("CenterRadialGap", p.center_radial_gap, 0.25, 0.40),
        ("CenterAxialGap", p.center_axial_gap, 0.25, 0.40),
        ("TileBead", p.tile_bead, 0.0, 0.20),
    )
    for name, v, lo, hi in fields:
        if not in_range(v, lo, hi):
            raise ValidationError(
                f"cubepuzzle: {name} must be from {fmt_num(lo)} to {fmt_num(hi)} mm, got {fmt_num(v)}"
            )
    # Deviation: the gallery has no placement input, so this message is the add-in's own, worded as the Seven-segment
    # add-in's (docs/cubepuzzle/deviations.md in decad-converter).
    if p.placement is not None and not frame_is_valid(p.placement):
        raise ValidationError("cubepuzzle: invalid placement frame")
    # Deviation: the support inputs and their messages are the add-in's own. The upper limits keep each support at
    # least MIN_SUPPORT_SIZE wide and tall (docs/cubepuzzle/deviations.md in decad-converter).
    max_layer_height = POCKET_DEPTH - MIN_SUPPORT_SIZE
    if not 0 < p.support_layer_height <= max_layer_height + RANGE_TOLERANCE:
        raise ValidationError(f"Support layer height must be greater than 0 and at most {max_layer_height:g} mm")
    max_side_gap = POCKET_HALF - MIN_SUPPORT_SIZE / 2
    if not 0 < p.support_side_gap <= max_side_gap + RANGE_TOLERANCE:
        raise ValidationError(f"Support side gap must be greater than 0 and at most {max_side_gap:g} mm")
    if p.sliding_joints and not has_default_piece_geometry(p):
        raise ValidationError("Sliding joints require default piece dimensions. Turn off Sliding joints for stock.")


def pocket_margin(p: Params) -> float:
    """[params.go pocketMargin] The smaller of the side margin and the corner margin of the pocket inside the center
    face's flat region."""
    a = EDGE_HALF_LENGTH - p.face_round
    rr = p.center_inner_round - p.face_round
    cf = a - rr
    cp = POCKET_HALF - POCKET_CORNER_RADIUS
    margin = a - POCKET_HALF
    if cp > cf:
        margin = min(margin, rr - (POCKET_CORNER_RADIUS + math.sqrt(2) * (cp - cf)))
    return margin


def center_site(core: int, u: Vec3) -> Site:
    """[params.go centerSite] The bolt site of the center whose outward axis is u."""
    if u[2] != 0:
        corner: Vec3 = (1.0, 0.0, 0.0) if core == CORE_SPHERE else (1 / math.sqrt(2), 1 / math.sqrt(2), 0.0)
    elif u[0] != 0:
        corner = (0.0, 1.0, 0.0) if core == CORE_SPHERE else (0.0, 0.0, 1.0)
    else:
        corner = (1.0, 0.0, 0.0) if core == CORE_SPHERE else (0.0, 0.0, 1.0)
    return Site(
        head=(u[0] * SLEEVE_TOP, u[1] * SLEEVE_TOP, u[2] * SLEEVE_TOP),
        dir=(-u[0], -u[1], -u[2]),
        corner=corner,
        length=CENTER_BOLT_LENGTH,
        cavity=SLEEVE_TOP - CENTER_CAVITY_OFFSET,
    )


def joint_sites() -> tuple[Site, Site]:
    """[params.go jointSites] The two joint bolt sites of the K core."""

    def site(x: float, y: float) -> Site:
        return Site(head=(x, y, JOINT_HEAD_HEIGHT), dir=(0.0, 0.0, -1.0), corner=(1.0, 0.0, 0.0),
                    length=JOINT_BOLT_LENGTH, cavity=JOINT_CAVITY)

    return site(JOINT_OFFSET, JOINT_OFFSET), site(-JOINT_OFFSET, -JOINT_OFFSET)


def derive(p: Params) -> Dimensions:
    """[params.go Derive] Validate, then compute the derived dimensions and check them. Raises ValidationError."""
    validate(p)
    rout = RU - p.radial_clearance
    rk = RIN - p.radial_clearance
    w = FOOT_PLANE - p.side_clearance
    bore = SLEEVE_JOURNAL_RADIUS + p.center_radial_gap
    margin = w - (EDGE_HALF_LENGTH - p.inner_round)
    j1 = (
        p.inner_round <= J1_MAX_INNER_ROUND + RANGE_TOLERANCE
        and p.radial_clearance <= J1_MAX_RADIAL_CLEARANCE + RANGE_TOLERANCE
        and j1_loop(p.inner_round, rout) is not None
    )
    tilt = blunt = 0.0
    if p.core == CORE_SPHERE:
        t = math.asin(JOINT_OFFSET * math.sqrt(2) / rk)
        tilt = t * 180 / math.pi
        blunt = 3.2 / math.cos(t) + 0.6
    centers = tuple(center_site(p.core, u) for u in placement.CENTER_TARGETS)
    joints = joint_sites() if p.core == CORE_SPHERE else ()

    if not margin >= MIN_JUNCTION_MARGIN - RANGE_TOLERANCE:
        raise ValidationError(
            f"cubepuzzle: JunctionMargin must be at least {fmt_num(MIN_JUNCTION_MARGIN)} mm, got {fmt_num(margin)}"
        )
    lobe = lobe_round(p.inner_round, w, rout)
    if lobe is None:
        raise ValidationError(
            f"cubepuzzle: the J2 round ends within {fmt_num(LOBE_TIE_MARGIN)} mm of the arm corner at "
            f"{fmt_num(LOBE_ROOT_ROUND)} and at {fmt_num(LOBE_ROOT_ROUND_WIDE)} mm"
        )
    bore_top = bore + BORE_TOP_LEG
    if not bore_top <= SLEEVE_FLANGE_RADIUS - 0.2 + RANGE_TOLERANCE:
        raise ValidationError(
            f"cubepuzzle: CenterBoreTop must be at most {fmt_num(SLEEVE_FLANGE_RADIUS - 0.2)} mm, got "
            f"{fmt_num(bore_top)}"
        )
    pm = pocket_margin(p)
    if not pm >= MIN_POCKET_MARGIN - RANGE_TOLERANCE:
        raise ValidationError(
            f"cubepuzzle: pocket margin must be at least {fmt_num(MIN_POCKET_MARGIN)} mm, got {fmt_num(pm)}"
        )
    msg = placement.check_rotations()
    if msg:
        raise ValidationError(msg)
    for i, s in enumerate(centers):
        msg = s.validate()
        if msg:
            raise ValidationError(f"cubepuzzle: center site {i}: {msg}")
    for i, s in enumerate(joints):
        msg = s.validate()
        if msg:
            raise ValidationError(f"cubepuzzle: joint site {i}: {msg}")

    return Dimensions(
        rout=rout,
        rk=rk,
        tongue_half_width=w,
        center_bore_radius=bore,
        center_bore_top=bore_top,
        center_tube_end=SEAT + p.center_axial_gap,
        center_shoulder=SLEEVE_FLANGE_START - p.center_axial_gap,
        pocket_floor=HALF_SIZE - POCKET_DEPTH,
        tile_underside=HALF_SIZE - TILE_THICKNESS,
        head_to_tile_gap=HALF_SIZE - TILE_THICKNESS - SLEEVE_TOP,
        joint_tilt=tilt,
        blunt_radius=blunt,
        junction_margin=margin,
        j1_rounded=j1,
        lobe_round=lobe,
        center_sites=centers,
        joint_sites=joints,
        corner_signs=placement.CORNER_TARGETS,
        edge_dirs=placement.EDGE_TARGETS,
        center_axes=placement.CENTER_TARGETS,
    )
