"""The K core [core.go coreK]: two hemispheres with every cut of their half, two keys, and the M2 x 25 joint bolts and
nuts. The S core [core.go coreS]: one spider.

Every tool is built at the origin (an XY prism along +Z, or an XZ profile revolved about Z) and moved onto its frame
(knowledge/sketch-and-features.md "Move body"). A tool that is filleted, chamfered, joined or moved is cut with a
combine, one per tool, in the gallery's order; the own bore, a plain profile about Z, is one cut revolve.

# Deviation: the gallery sketches each tool on its own frame; Fusion sketches here are on the origin planes
# (setByPlane fails, knowledge/sketch-and-features.md), so each tool is built at the origin and moved
# (docs/cubepuzzle/deviations.md in decad-converter).
"""

from __future__ import annotations

import typing

import adsk.fusion

from ...lib.gen import constants as k
from ...lib.gen import fasteners, frames, placement, profiles
from ...lib.gen.fasteners import Site
from ...lib.gen.frames import Axes, Vec3
from . import fusion, parts_stacks
from .fusion import XY, XZ

if typing.TYPE_CHECKING:
    from .build import BuildContext

AREA_TOL = 1e-3  # mm^2: how far the roof prism's cap area may lie from the closed form after a roof chamfer
_UP: Vec3 = (0.0, 0.0, 1.0)
_DOWN: Vec3 = (0.0, 0.0, -1.0)


def _cut(ctx: BuildContext, body: adsk.fusion.BRepBody, tool: adsk.fusion.BRepBody, what: str
         ) -> adsk.fusion.BRepBody:
    return fusion.cut(ctx, body, tool, what)


def _bore_tool(ctx: BuildContext, axes: Axes, what: str) -> adsk.fusion.BRepBody:
    """[core.go boreTool] The bore revolved about -Z, moved so -Z lies on the bore's axis."""
    tool = fusion.revolve(ctx, XZ, profiles.along_axis(profiles.bore_loop(ctx.dm), -1), what)
    return fusion.move(ctx, tool, axes, f"{what} move")


def _roof_edge_chamfer(ctx: BuildContext, feat: adsk.fusion.ExtrudeFeature, i: int, done: dict[int, float],
                       what: str) -> None:
    """[core.go roofPrism] The asymmetric chamfer of roof edge i: 0.5 on the start cap, sqrt(2)/2 on the roof face.

    The reference does not say which face takes `distanceOne`, so the start cap's area decides: kept on the
    closed-form area, deleted and redone flipped on the other one, and the build stops when neither matches or the redo
    still misses.

    # Deviation: decad names the cap as the chamfer's reference face; `addTwoDistancesChamferEdgeSet` takes no face
    # (docs/cubepuzzle/deviations.md in decad-converter)."""
    pts = k.ROOF_POLYGON
    a, b = pts[i], pts[(i + 1) % len(pts)]
    want = profiles.roof_cap_area({**done, i: profiles.ROOF_CAP_DISTANCE})
    other = profiles.roof_cap_area({**done, i: profiles.ROOF_FACE_DISTANCE})

    def chamfer(flipped: bool) -> tuple[typing.Any, float]:
        body = feat.bodies.item(0)
        edge = fusion.edge_along(fusion.cap_loop(body, 0.0, what), (a[0], a[1], 0.0), (b[0], b[1], 0.0), what)
        ch = fusion.chamfer_two(ctx, edge, profiles.ROOF_CAP_DISTANCE, profiles.ROOF_FACE_DISTANCE, flipped, what)
        return ch, fusion.cap_area(feat.bodies.item(0), 0.0, what)

    ch, area = chamfer(False)
    if abs(area - want) <= AREA_TOL:
        return
    if abs(area - other) > AREA_TOL:
        raise fusion.BuildError(f"{what}: cap area {area:.4f} mm^2, expected {want:.4f} or {other:.4f}")
    fusion.delete_feature(ch, what)
    _, area = chamfer(True)
    if abs(area - want) > AREA_TOL:
        raise fusion.BuildError(f"{what}: flipped chamfer gives cap area {area:.4f} mm^2, expected {want:.4f}")


def _roof_prism(ctx: BuildContext, u: Vec3, hgt: Vec3, what: str) -> adsk.fusion.BRepBody:
    """[core.go roofPrism] The teardrop prism at the origin, its start cap's roof edges chamfered asymmetrically and
    its other start cap edges 0.5, then moved to start 15.8 along the seam axis u."""
    pr = fusion.profile(ctx, XY, profiles.roof_loop(), f"{what} sketch")
    feat = fusion.extrude(ctx, pr, 0.0, profiles.roof_length(ctx.dm), what)
    done: dict[int, float] = {}
    for i in profiles.ROOF_EDGES:
        _roof_edge_chamfer(ctx, feat, i, done, f"{what} roof edge {i}")
        done[i] = profiles.ROOF_CAP_DISTANCE
    body = feat.bodies.item(0)
    rest = fusion.lines_along(fusion.cap_loop(body, 0.0, f"{what} sides"), [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0)])
    if len(rest) != len(profiles.ROOF_SIDE_EDGES):
        raise fusion.BuildError(f"{what}: {len(rest)} side edges on the cap, expected {len(profiles.ROOF_SIDE_EDGES)}")
    fusion.chamfer(ctx, rest, k.SEAM_CHAMFER, f"{what} side chamfer")
    return fusion.move(ctx, body, profiles.roof_frame(u, hgt), f"{what} move")


def _hole_tool(ctx: BuildContext, site: Site, what: str) -> adsk.fusion.BRepBody:
    """[m2fastener RoundedHoleTool] The clearance hole's meridian revolved about Z, moved onto the site's line."""
    loop = fasteners.meridian_loop(fasteners.rounded_hole_meridian(site))
    return fusion.move(ctx, fusion.revolve(ctx, XZ, loop, what), site.axes(), f"{what} move")


def _hex_tool(ctx: BuildContext, depth: float, what: str) -> adsk.fusion.BRepBody:
    """[m2fastener HexPocketTool] The hexagonal prism from the cavity, corners on NUT_CAVITY_RADIUS, the first along
    the site's corner; at the origin (the caller rounds it, then moves it)."""
    return fusion.prism(ctx, fasteners.hexagon_by_radius(fasteners.NUT_CAVITY_RADIUS), 0.0, depth, what)


def _nut_cavity_tool(ctx: BuildContext, site: Site, what: str) -> adsk.fusion.BRepBody:
    """[core.go nutCavityTool] The hex pocket as deep as a nut cavity, both cap loops rounded R0.5 in one feature."""
    h = fasteners.NUT_CAVITY_HEIGHT
    tool = _hex_tool(ctx, h, what)
    fusion.fillet(ctx, fusion.cap_loop(tool, 0.0, what) + fusion.cap_loop(tool, h, what), k.NUT_CAVITY_ROUND,
                  f"{what} round")
    return fusion.move(ctx, tool, site.axes(site.cavity), f"{what} move")


def _joint_nut_pocket(ctx: BuildContext, site: Site, what: str) -> adsk.fusion.BRepBody:
    """[m2fastener RoundedHexPocketTool] 3.0 deep, its closed end's loop (the start cap) rounded R0.5."""
    tool = _hex_tool(ctx, k.JOINT_NUT_DEPTH, what)
    fusion.fillet(ctx, fusion.cap_loop(tool, 0.0, what), k.NUT_CAVITY_ROUND, f"{what} round")
    return fusion.move(ctx, tool, site.axes(site.cavity), f"{what} move")


def _head_pocket(ctx: BuildContext, site: Site, what: str) -> adsk.fusion.BRepBody:
    """[m2fastener PocketTool] The head pocket's cylinder, as a revolved rectangle, moved onto the site."""
    r, t0, length = fasteners.pocket_tool_span()
    loop = profiles.polyline([(0.0, t0), (r, t0), (r, t0 + length), (0.0, t0 + length)])
    return fusion.move(ctx, fusion.revolve(ctx, XZ, loop, what), site.axes(), f"{what} move")


def _joint_bore(ctx: BuildContext, site: Site, upper: bool, what: str) -> adsk.fusion.BRepBody:
    """[core.go jointBore] The counterbore revolved about Z, moved onto the joint axis (parallel to Z)."""
    tool = fusion.revolve(ctx, XZ, profiles.joint_bore_loop(ctx.dm, upper), what)
    return fusion.move(ctx, tool, frames.translation((site.head[0], site.head[1], 0.0)), f"{what} move")


def _blunt_tool(ctx: BuildContext, site: Site, upper: bool, what: str) -> adsk.fusion.BRepBody:
    """[core.go bluntTool] The frustum revolved about Z, turned so Z lies on the joint normal n."""
    n = profiles.joint_normal(ctx.dm, site.head[0], site.head[1], upper)
    tool = fusion.revolve(ctx, XZ, profiles.frustum_loop(ctx.dm.rk, ctx.dm.blunt_radius), what)
    return fusion.move(ctx, tool, frames.axis_frame((0.0, 0.0, 0.0), n), f"{what} move")


def _key_pocket(ctx: BuildContext, center: Vec3, upper: bool, what: str) -> adsk.fusion.BRepBody:
    """[core.go keyPocketTool] From 1.0 past the seam to 2.2 into the half; its closed end's cap loop chamfered 0.5."""
    length = profiles.KEY_POCKET_LENGTH
    tool = fusion.prism(ctx, profiles.key_pocket_loop(), 0.0, length, what)
    fusion.chamfer(ctx, fusion.cap_loop(tool, length, what), k.SEAM_CHAMFER, f"{what} chamfer")
    return fusion.move(ctx, tool, profiles.key_pocket_frame(center, upper), f"{what} move")


def build_half(ctx: BuildContext, upper: bool) -> adsk.fusion.BRepBody:
    """[core.go hemisphere] The blank and every cut of the half, in the gallery's order."""
    dm = ctx.dm
    name = "upper core half" if upper else "lower core half"
    own_index, hgt = (1, _UP) if upper else (0, _DOWN)
    own = dm.center_sites[own_index]
    seams = dm.center_sites[2:]
    half = fusion.revolve(ctx, XZ, profiles.hemisphere_loop(dm.rk, upper), name)

    sign = 1 if upper else -1  # the own bore's axis is +Z for the upper half and -Z for the lower
    half = fusion.cut_revolve(ctx, XZ, profiles.along_axis(profiles.bore_loop(dm), sign), half, f"{name} own bore")
    for i, axis in enumerate(dm.center_axes[2:], 2):
        what = f"{name} seam bore {i - 1}"
        tool = _bore_tool(ctx, placement.rotation_axes(placement.CENTER_ROTATIONS[i]), what)
        tool = fusion.join(ctx, tool, _roof_prism(ctx, axis, hgt, f"{what} roof"), f"{what} and roof")
        half = _cut(ctx, half, tool, what)
    for j, site in enumerate((own, *seams, *dm.joint_sites)):
        kind = "own" if j == 0 else ("seam" if j <= len(seams) else "joint")
        what = f"{name} {kind} bolt hole {j + 1}"
        half = _cut(ctx, half, _hole_tool(ctx, site, what), what)
    for j, site in enumerate((own, *seams)):
        what = f"{name} {'own' if j == 0 else 'seam'} nut cavity {j + 1}"
        half = _cut(ctx, half, _nut_cavity_tool(ctx, site, what), what)
    for j, site in enumerate(dm.joint_sites):
        what = f"{name} joint counterbore {j + 1}"
        half = _cut(ctx, half, _joint_bore(ctx, site, upper, what), what)
    for j, site in enumerate(dm.joint_sites):
        if upper:
            what = f"{name} joint head pocket {j + 1}"
            half = _cut(ctx, half, _head_pocket(ctx, site, what), what)
        else:
            what = f"{name} joint nut pocket {j + 1}"
            half = _cut(ctx, half, _joint_nut_pocket(ctx, site, what), what)
    for j, site in enumerate(dm.joint_sites):
        what = f"{name} rim blunting {j + 1}"
        half = _cut(ctx, half, _blunt_tool(ctx, site, upper, what), what)
    for j, center in enumerate(profiles.KEY_CENTERS):
        what = f"{name} key pocket {j + 1}"
        half = _cut(ctx, half, _key_pocket(ctx, center, upper, what), what)
    if not half.isSolid:
        raise fusion.BuildError(f"{name}: result is not a solid")
    return half


def build_key(ctx: BuildContext, i: int, what: str) -> adsk.fusion.BRepBody:
    """[core.go keyBody] The key centered on the seam, both cap loops chamfered 0.55."""
    h = k.KEY_HEIGHT
    key = fusion.prism(ctx, profiles.key_loop(), 0.0, h, what)
    fusion.chamfer(ctx, fusion.cap_loop(key, 0.0, what) + fusion.cap_loop(key, h, what), k.KEY_CHAMFER,
                   f"{what} chamfer")
    return fusion.move(ctx, key, profiles.key_body_frame(profiles.KEY_CENTERS[i]), f"{what} move")


def _keyhole_tool(ctx: BuildContext, site: Site, what: str) -> adsk.fusion.BRepBody:
    """[core.go keyholeTool] The keyhole section extruded over the nut cavity's height, both cap loops rounded R0.5,
    moved onto the site's cavity frame."""
    h = fasteners.NUT_CAVITY_HEIGHT
    tool = fusion.prism(ctx, fasteners.keyhole_loop(), 0.0, h, what)
    fusion.fillet(ctx, fusion.cap_loop(tool, 0.0, what) + fusion.cap_loop(tool, h, what), k.NUT_CAVITY_ROUND,
                  f"{what} round")
    return fusion.move(ctx, tool, site.axes(site.cavity), f"{what} move")


def build_spider(ctx: BuildContext) -> adsk.fusion.BRepBody:
    """[core.go coreS] The blank revolved about Z, four side cuts, six bolt holes and six keyhole slots.

    # Deviation: each side cut is one cut extrude of its plain box; the gallery builds box bodies and cuts them
    # (docs/cubepuzzle/deviations.md in decad-converter)."""
    spider = fusion.revolve(ctx, XZ, profiles.spider_loop(), "spider")
    for i, b in enumerate(profiles.spider_boxes()):
        spider = fusion.cut_extrude(ctx, profiles.box_loop(b), spider, b[4], b[5] - b[4], f"spider side cut {i + 1}")
    for i, site in enumerate(ctx.dm.center_sites):
        what = f"spider bolt hole {i + 1}"
        spider = _cut(ctx, spider, _hole_tool(ctx, site, what), what)
    for i, site in enumerate(ctx.dm.center_sites):
        what = f"spider keyhole {i + 1}"
        spider = _cut(ctx, spider, _keyhole_tool(ctx, site, what), what)
    if not spider.isSolid:
        raise fusion.BuildError("spider: result is not a solid")
    return spider


def joint_bolt(ctx: BuildContext, site: Site, what: str) -> adsk.fusion.BRepBody:
    return parts_stacks.bolt(ctx, site, what)


def joint_nut(ctx: BuildContext, site: Site, what: str) -> adsk.fusion.BRepBody:
    return parts_stacks.nut(ctx, site, what)


