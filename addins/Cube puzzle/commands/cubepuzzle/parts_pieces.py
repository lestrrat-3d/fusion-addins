"""The canonical tile, corner, edge and center [tiles.go, blocks.go, pieces.go], each built in its container.

Operand bodies (foot, arm, slab, barrel, balls, pocket tools) are built in the piece's container and consumed by the
combine that uses them, so only the piece is left.
"""

from __future__ import annotations

import typing

import adsk.fusion

from ...lib.gen import constants as k
from ...lib.gen import expected, frames, junctions, poses, profiles
from ...lib.gen.poses import PocketPose
from ...lib.gen.profiles import Block
from . import fusion
from .fusion import XY, XZ

if typing.TYPE_CHECKING:
    from .build import BuildContext


def _fallback(ctx: BuildContext, step: str, e: Exception) -> None:
    ctx.log.write("fallback", [("step", step), ("error", str(e))])


def raw_block(ctx: BuildContext, b: Block, what: str) -> adsk.fusion.BRepBody:
    """[blocks.go] The plan prism with its R`ri` inner round and its R`rf` face round.

    # Deviation: when Fusion refuses the R`ri` fillet of a chain that holds the R`ri` plan arc (a fillet as large as the
    # arc it runs along), the block is rebuilt with sharp plan corners and its straight inner edges filleted at R`ri` in
    # one feature, with a `fallback` line. Three equal rounds meeting at a corner make the same corner sphere."""
    pr = fusion.profile(ctx, XY, b.loop, f"{what} sketch")
    feat = fusion.extrude(ctx, pr, b.z0, b.height, what)
    body = feat.bodies.item(0)
    if b.inner:
        edges = fusion.edges_matching(body, b.inner, f"{what} inner round")
        try:
            fusion.fillet(ctx, edges, b.inner_radius, f"{what} inner round")
        except fusion.BuildError as e:
            if b.sharp_loop is None or b.sharp_inner is None:
                raise
            _fallback(ctx, f"{what} inner round", e)
            sketch = pr.parentSketch
            fusion.delete_feature(feat, what)
            fusion.delete_feature(sketch, f"{what} sketch")
            body = fusion.prism(ctx, b.sharp_loop, b.z0, b.height, f"{what} sharp")
            edges = fusion.edges_matching(body, b.sharp_inner, f"{what} straight inner round")
            fusion.fillet(ctx, edges, b.inner_radius, f"{what} straight inner round")
    if b.faces_cap_z is not None:
        edges = fusion.cap_loop(body, b.faces_cap_z, f"{what} face round")
    else:
        edges = fusion.edges_matching(body, b.faces, f"{what} face round")
    fusion.fillet(ctx, edges, b.face_radius, f"{what} face round")
    return body


def _junction(ctx: BuildContext, body: adsk.fusion.BRepBody, ends: list, radius: float, what: str) -> None:
    """[junctions.go roundJ1 / roundJ2 / roundJ3] Fillet the held junction edges in one feature.

    # Deviation: a junction round Fusion refuses leaves the junction sharp, with a `fallback` line; the gallery has no
    # fallback. A wrong edge count still stops the build, as the gallery's heldEdges does."""
    edges = fusion.held_edges(body, ends, what)
    try:
        fusion.fillet(ctx, edges, radius, what)
    except fusion.BuildError as e:
        _fallback(ctx, what, e)


def _plate(ctx: BuildContext, plate: profiles.Plate, z0: float, what: str) -> adsk.fusion.BRepBody:
    """A rounded square plate from z0 with both cap loops chamfered."""
    body = fusion.prism(ctx, plate.loop(), z0, plate.height, what)
    edges = fusion.cap_loop(body, z0, what) + fusion.cap_loop(body, z0 + plate.height, what)
    fusion.chamfer(ctx, edges, plate.chamfer, f"{what} chamfer")
    return body


def _pocket(ctx: BuildContext, body: adsk.fusion.BRepBody, pose: PocketPose, what: str) -> adsk.fusion.BRepBody:
    """[tiles.go pocketTool] The pocket prism, joined with the chamfered groove plate when TileBead > 0, built at the
    origin, moved onto the pose and cut.

    # Deviation: the gallery sketches the tool on the pocket frame; Fusion sketches here are on the origin planes
    # (setByPlane fails, knowledge/sketch-and-features.md), so the tool is built at the origin and moved
    # (docs/cubepuzzle/deviations.md in decad-converter)."""
    tool_frame = poses.pocket_tool_frame(pose)
    tool = fusion.prism(ctx, profiles.pocket_loop(), 0.0, profiles.POCKET_LENGTH, f"{what} prism")
    plate = profiles.groove_plate(ctx.p)
    if plate is not None:
        groove = poses.groove_frame(pose, profiles.groove_h(ctx.p))
        z0 = frames.dot(frames.sub(groove[0], tool_frame[0]), tool_frame[3])
        tool = fusion.join(ctx, tool, _plate(ctx, plate, z0, f"{what} groove"), f"{what} groove union")
    tool = fusion.move(ctx, tool, tool_frame, f"{what} move")
    return fusion.cut(ctx, body, tool, what)


def build_tile(ctx: BuildContext) -> adsk.fusion.BRepBody:
    """[tiles.go tileBody] The canonical tile at the origin: underside on z = 0, visible face on z = 2."""
    tile = fusion.prism(ctx, profiles.tile_loop(), 0.0, k.TILE_THICKNESS, "tile")
    fusion.chamfer(ctx, fusion.cap_loop(tile, k.TILE_THICKNESS, "tile top"), k.TILE_TOP_CHAMFER, "tile top chamfer")
    plate = profiles.bead_plate(ctx.p)
    if plate is not None:
        tile = fusion.join(ctx, tile, _plate(ctx, plate, plate.z0, "tile bead"), "tile bead union")
    return tile


def _ball(ctx: BuildContext, r: float, what: str) -> adsk.fusion.BRepBody:
    return fusion.revolve(ctx, XY, profiles.ball_loop(r), what)


def _record_raw(ctx: BuildContext, name: str, body: adsk.fusion.BRepBody, want) -> None:
    if expected.rounds_at_defaults(ctx.p):
        ctx.raw.append((name, fusion.volume_mm3(body), want))


def build_corner(ctx: BuildContext) -> adsk.fusion.BRepBody:
    """[pieces.go cornerPiece] The (-,-,-) corner with its pockets, no tiles."""
    p, dm = ctx.p, ctx.dm
    block = raw_block(ctx, profiles.corner_block(p), "corner block")
    _record_raw(ctx, "corner block", block, expected.RAW_CORNER)
    b = profiles.FOOT_OCTANT
    oct_ = fusion.prism(ctx, profiles.box_loop(b), b[4], b[5] - b[4], "foot octant")
    fusion.fillet(ctx, fusion.edges_matching(oct_, profiles.foot_octant_round(), "foot octant round"), k.FOOT_ROUND,
                  "foot octant round")
    foot = fusion.intersect(ctx, oct_, _ball(ctx, dm.rout, "foot ball"), "foot blob")
    core = fusion.join(ctx, block, foot, "corner block and foot")
    # Deviation: the Rin ball is one cut revolve, not a ball body and a cut (see fusion.cut_revolve).
    core = fusion.cut_revolve(ctx, XY, profiles.ball_loop(k.RIN), core, "corner inner sphere")
    if dm.j1_rounded:
        loop = junctions.j1_loop(p.inner_round, dm.rout)
        if loop is None:
            raise fusion.BuildError("corner J1 round: the J1 loop has no closed form at these inputs")
        _junction(ctx, core, loop, k.CORNER_ROOT_ROUND, "corner J1 round")
    for i, pose in enumerate(poses.CORNER_POSES):
        core = _pocket(ctx, core, pose, f"corner pocket {i + 1}")
    return core


def build_edge(ctx: BuildContext) -> adsk.fusion.BRepBody:
    """[pieces.go edgePiece] The edge along X at y, z < 0 with its pockets, no tiles."""
    p, dm = ctx.p, ctx.dm
    block = raw_block(ctx, profiles.edge_block(p), "edge block")
    _record_raw(ctx, "edge block", block, expected.RAW_EDGE)
    b = profiles.arm_box(dm)
    arm_box = fusion.prism(ctx, profiles.box_loop(b), b[4], b[5] - b[4], "arm box")
    arm = fusion.intersect(ctx, arm_box, _ball(ctx, dm.rout, "arm ball"), "arm blob")
    b = profiles.slab_box(dm)
    slab = fusion.prism(ctx, profiles.box_loop(b), b[4], b[5] - b[4], "slab")
    fusion.fillet(ctx, fusion.edges_matching(slab, profiles.slab_tip_round(dm), "tongue tip rounds"), k.TIP_ROUND,
                  "tongue tip rounds")
    barrel = fusion.revolve(ctx, XY, profiles.barrel_loop(), "barrel")
    shell = fusion.cut(ctx, barrel, slab, "barrel slab cut")
    core = fusion.join(ctx, block, arm, "edge block and arm")
    core = fusion.cut(ctx, core, shell, "edge shell cut")
    # Deviation: the Rin ball is one cut revolve, not a ball body and a cut (see fusion.cut_revolve).
    core = fusion.cut_revolve(ctx, XY, profiles.ball_loop(k.RIN), core, "edge inner sphere")
    w = dm.tongue_half_width
    _junction(ctx, core, junctions.j2_ends(p.inner_round, w), dm.lobe_round, "edge J2 round")
    # J3 after J2, as the gallery orders it: decad builds the chain's end on the slab face only where J2's round has
    # carried the plan-round cylinder past that face.
    _junction(ctx, core, junctions.j3_ends(p.inner_round, w, dm.rout), k.ARM_ROOT_ROUND, "edge J3 round")
    for i, pose in enumerate(poses.EDGE_POSES):
        core = _pocket(ctx, core, pose, f"edge pocket {i + 1}")
    return core


def build_center(ctx: BuildContext) -> adsk.fusion.BRepBody:
    """[pieces.go centerPiece] The -Z center with its pocket, no tile. The cutter and the bores are drawn in (rho, a)
    along -Z and cut as revolves about Z."""
    p, dm = ctx.p, ctx.dm
    block = raw_block(ctx, profiles.center_block(p), "center block")
    _record_raw(ctx, "center block", block, expected.RAW_CENTER)
    # Deviation: the cutter and the bores are each one cut revolve about Z drawn on XZ; the gallery revolves tool
    # bodies (revolveRho) and cuts them (see fusion.cut_revolve).
    core = fusion.cut_revolve(ctx, XZ, profiles.along_axis(profiles.center_cutter_loop(dm), -1), block,
                              "center cutter")
    core = fusion.cut_revolve(ctx, XZ, profiles.along_axis(profiles.center_bores_loop(dm), -1), core, "center bores")
    return _pocket(ctx, core, poses.CENTER_POSES[0], "center pocket")
