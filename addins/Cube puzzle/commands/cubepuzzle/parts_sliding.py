"""The revision 5 edge and revision 1 corner sliding joints.

Profiles and frames follow decad-gallery/models/cubepuzzle/sliding_cap.go.
Required Notice: Copyright Daisuke Maki (https://github.com/lestrrat-3d/decad-gallery)
"""

from __future__ import annotations

import math
import typing

from ...lib.gen import frames
from ...lib.gen.constants import EDGE_HALF_LENGTH
from ...lib.gen.curves import Point, polyline
from ...lib.gen.frames import Axes
from ...lib.gen.params import has_default_piece_geometry
from . import fusion, parts_pieces

if typing.TYPE_CHECKING:
    import adsk.fusion

    from .build import BuildContext

_ORIGIN, _X, _Y, _Z = frames.IDENTITY
_DIAGONAL = math.sqrt(0.5)
_NORMAL = (0.0, -_DIAGONAL, -_DIAGONAL)
_EDGE_FRAME: Axes = (frames.scale(_NORMAL, 25.50), _X, (0.0, -_DIAGONAL, _DIAGONAL), _NORMAL)
_CORNER_NORMAL = frames.unit((-1.0, -1.0, -1.0))
_CORNER_SLIDE = frames.unit((2.0, -1.0, -1.0))
_CORNER_FRAME: Axes = (
    frames.scale(_CORNER_NORMAL, 28.85), _CORNER_SLIDE, frames.cross(_CORNER_NORMAL, _CORNER_SLIDE), _CORNER_NORMAL,
)
CARRIER_SEAT: Axes = ((-EDGE_HALF_LENGTH, 0.0, 0.0), _Y, _Z, _X)

_NECK = 2.40
_HEAD = 3.90
_RAIL_HEIGHT = 2.70
_FLANK_GAP = 0.10
_ROOF_GAP = 0.15
_CREST = 3.13
_SOCKET_ROOF = 3.29
_RAMP_SLOPE = math.tan(math.radians(40.0))


def _box(ctx: BuildContext, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float,
         name: str) -> adsk.fusion.BRepBody:
    loop = polyline(((x0, y0), (x1, y0), (x1, y1), (x0, y1)))
    return fusion.prism(ctx, loop, z0, z1 - z0, name)


def _prism_in_frame(ctx: BuildContext, points: tuple[Point, ...], depth: float, axes: Axes,
                    name: str) -> adsk.fusion.BRepBody:
    body = fusion.prism(ctx, polyline(points), 0.0, depth, name)
    return fusion.move(ctx, body, axes, f"{name} orientation")


def _dovetail(ctx: BuildContext, start: float, end: float, neck: float, head: float, height: float,
              name: str) -> adsk.fusion.BRepBody:
    points = ((-neck, -0.25), (neck, -0.25), (neck, 0.0), (head, height), (-head, height), (-neck, 0.0))
    return _prism_in_frame(ctx, points, end - start, ((start, 0.0, 0.0), _Y, _Z, _X), name)


def _ramp_prism(ctx: BuildContext, points: tuple[Point, ...], width: float, name: str) -> adsk.fusion.BRepBody:
    return _prism_in_frame(ctx, points, width, ((0.0, width / 2.0, 0.0), _X, _Z, (0.0, -1.0, 0.0)), name)


def _rail(ctx: BuildContext, end: float) -> adsk.fusion.BRepBody:
    rail = _dovetail(ctx, -7.25, end, _NECK, _HEAD, _RAIL_HEIGHT, "rail dovetail")
    lead, clip_height = -6.50, 3.50
    lead_points = ((lead, -0.50), (end, -0.50), (end, clip_height),
                   (lead + clip_height / _RAMP_SLOPE, clip_height), (lead, 0.0))
    lead_tool = _ramp_prism(ctx, lead_points, 9.0, "rail lead-in tool")
    rail = fusion.intersect(ctx, rail, lead_tool, "trim rail lead-in")
    latch_points = ((-0.20, 2.60), (5.55, 2.60), (5.55, _CREST), (5.20, _CREST), (-0.20, _RAIL_HEIGHT))
    latch = _ramp_prism(ctx, latch_points, 2.50, "rail latch")
    rail = fusion.join(ctx, rail, latch, "join rail latch")
    fill_start, fill_top = 8.85, 3.17
    fill_low = fill_start - (fill_top - _RAIL_HEIGHT) / _RAMP_SLOPE
    fill_points = ((fill_low, 2.60), (end, 2.60), (end, fill_top), (fill_start, fill_top),
                   (fill_low, _RAIL_HEIGHT))
    fill = _ramp_prism(ctx, fill_points, 2.50, "rail end fill")
    return fusion.join(ctx, rail, fill, "join rail end fill")


def _track(ctx: BuildContext, end: float) -> adsk.fusion.BRepBody:
    flank = (_HEAD - _NECK) / _RAIL_HEIGHT
    track = _dovetail(ctx, -6.65, end, _NECK + _FLANK_GAP, _HEAD + _FLANK_GAP + flank * _ROOF_GAP,
                      _RAIL_HEIGHT + _ROOF_GAP, "cap track tool")
    socket = _box(ctx, 1.30, 5.69, -1.40, 1.40, 2.75, _SOCKET_ROOF, "cap socket tool")
    track = fusion.join(ctx, track, socket, "join cap socket tool")
    mouth = _box(ctx, 6.62, end, -1.45, 1.45, 2.75, _SOCKET_ROOF, "cap mouth tool")
    return fusion.join(ctx, track, mouth, "join cap mouth tool")


def _split(ctx: BuildContext, stock: adsk.fusion.BRepBody, frame: Axes, half_width: float,
           cap_height: float, carrier_depth: float, end: float) -> tuple[adsk.fusion.BRepBody, adsk.fusion.BRepBody]:
    stock = fusion.move(ctx, stock, frames.inverse(frame), "place stock in split frame")

    cap_blank = fusion.copy_body(ctx, stock, "copy stock for cap")
    cap_mask = _box(ctx, -half_width, half_width, -25, 25, 0, cap_height, "cap split tool")
    cap = fusion.intersect(ctx, cap_blank, cap_mask, "split off cap")
    cap = fusion.cut(ctx, cap, _track(ctx, end), "cut cap track and socket")

    carrier_blank = fusion.copy_body(ctx, stock, "copy stock for carrier")
    carrier_mask = _box(ctx, -half_width, half_width, -25, 25, -carrier_depth, 0, "carrier split tool")
    carrier = fusion.intersect(ctx, carrier_blank, carrier_mask, "split off carrier")
    rail = fusion.intersect(ctx, _rail(ctx, end), stock, "trim rail to stock")
    return cap, fusion.join(ctx, carrier, rail, "join rail to carrier")


def _edge_pair(ctx: BuildContext) -> tuple[adsk.fusion.BRepBody, adsk.fusion.BRepBody]:
    if not has_default_piece_geometry(ctx.p):
        raise fusion.BuildError("the sliding edge requires default piece dimensions")
    return _split(ctx, parts_pieces.build_edge(ctx), _EDGE_FRAME, 12, 19, 20, 11)


def build_default_edge(ctx: BuildContext) -> tuple[adsk.fusion.BRepBody, adsk.fusion.BRepBody]:
    """Build the standalone default edge trial in its two print poses."""
    cap, carrier = _edge_pair(ctx)
    carrier = fusion.move(ctx, carrier, frames.inverse(CARRIER_SEAT), "place edge carrier on bed")
    cap.name = "Edge Cap"
    carrier.name = "Edge Carrier"
    return cap, carrier


def build_assembled_edge(ctx: BuildContext) -> tuple[adsk.fusion.BRepBody, adsk.fusion.BRepBody]:
    cap, carrier = _edge_pair(ctx)
    return (fusion.move(ctx, cap, _EDGE_FRAME, "seat edge cap"),
            fusion.move(ctx, carrier, _EDGE_FRAME, "seat edge carrier"))


def build_assembled_corner(ctx: BuildContext) -> tuple[adsk.fusion.BRepBody, adsk.fusion.BRepBody]:
    cap, carrier = _split(ctx, parts_pieces.build_corner(ctx), _CORNER_FRAME, 25, 26, 24, 15)
    return (fusion.move(ctx, cap, _CORNER_FRAME, "seat corner cap"),
            fusion.move(ctx, carrier, _CORNER_FRAME, "seat corner carrier"))
