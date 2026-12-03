"""Orchestration: creates the Cube puzzle component and its container components, then builds the bodies in the
gallery's order [assembly.go Build].

# Deviation: no parameter table and no sketch dimensions or constraints; plain numbers are used throughout
(repo-wide precedent, docs/cubepuzzle/deviations.md in decad-converter).
# Deviation: the gallery's NewDocument chain tolerance has no Fusion counterpart and is not used.
# Deviation: only the gallery's Build is translated. BuildSleeve (a tightened sleeve, trim -0.4 to 0 mm) has no
dialog input and every sleeve uses trim 0; the cube is built in its assembled pose only, with no print layout. Fusion
does not force this: it is the first version's scope (docs/cubepuzzle/deviations.md in decad-converter).
# Deviation: containers are sub-components of the top component at the identity transform, created before the first
body; each body is built in its container's component, because Fusion groups bodies only through components.
# Deviation: the top component's occurrence carries the placement chosen by the dialog's two selections; the gallery
has no placement input (docs/cubepuzzle/directives.md and deviations.md in decad-converter).
"""

from __future__ import annotations

import dataclasses
import time
import typing

import adsk.fusion

from ...lib.gen import bodies, expected, placement, poses, profiles
from ...lib.gen.frames import IDENTITY, Axes
from ...lib.gen.params import CORE_SPHERE, Dimensions, Frame, Params, frame_axes
from ...lib.gen.report import Expect
from ...lib.gen.validate import derive
from . import checks, fusion, parts_core, parts_pieces, parts_stacks


class Log(typing.Protocol):
    enabled: bool

    def write(self, event: str, fields: list[tuple[str, object]]) -> None: ...


Built = tuple[str, adsk.fusion.BRepBody]  # (body name, body)


@dataclasses.dataclass
class BuildContext:
    comp: adsk.fusion.Component  # receives the current body's sketches and features
    top: adsk.fusion.Component  # the Cube puzzle component
    p: Params
    dm: Dimensions
    log: Log
    placement_axes: Axes = IDENTITY  # the top component's occurrence transform (frames.conjugate)
    containers: dict[str, adsk.fusion.Component] = dataclasses.field(default_factory=dict)
    raw: list[tuple[str, float, Expect]] = dataclasses.field(default_factory=list)  # raw block volumes
    shared: dict[str, tuple[adsk.fusion.BRepBody, tuple]] = dataclasses.field(default_factory=dict)

    def into(self, container: str) -> "BuildContext":
        """Build the next bodies in this container."""
        self.comp = self.containers[container]
        return self


def build_cube(design: adsk.fusion.Design, p: Params, log: Log) -> None:
    if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        raise fusion.BuildError("switch the design to parametric (capture design history) and run again")
    started = time.time()
    dm = derive(p)
    # The placement frame becomes the occurrence transform. Bodies stay in the component's own coordinates, so the
    # parts, the copy checks and the build checks work in the cube's local frame and need no conversion; only a move's
    # matrix is conjugated (fusion.move).
    placement_axes = frame_axes(p.placement or Frame())
    top = fusion.new_component(design.rootComponent, bodies.TOP_NAME, placement_axes).component
    ctx = BuildContext(comp=top, top=top, p=p, dm=dm, log=log, placement_axes=placement_axes)
    # [Model.file] One sub-component per container, made before any body.
    for name in bodies.containers(p.core):
        ctx.containers[name] = fusion.new_component(top, name).component
    built = build_all(ctx)
    checks.run_all(ctx, built, time.time() - started)


def _name(body: adsk.fusion.BRepBody, name: str, built: list[Built]) -> adsk.fusion.BRepBody:
    body.name = name
    built.append((name, body))
    return body


def build_all(ctx: BuildContext) -> list[Built]:
    """Every body in the gallery's order. Returns (name, body) in build order."""
    built: list[Built] = []
    # [Build] The canonical tile, then the canonical corner, edge and center, each in its container.
    tile = parts_pieces.build_tile(ctx.into(bodies.TILES))
    corner = parts_pieces.build_corner(ctx.into(bodies.CORNERS))
    edge = parts_pieces.build_edge(ctx.into(bodies.EDGES))
    center = parts_pieces.build_center(ctx.into(bodies.CENTERS))

    # [placer.family] Position 0 is the canonical piece, every other a rotated copy of it. Each piece's tiles follow
    # it; the 54th placement moves the canonical tile itself, so no tile stays at the origin.
    tile_frames = expected.tile_frames()
    placed = 0
    families = (
        (bodies.CORNERS, bodies.corner_name, corner, placement.CORNER_ROTATIONS, len(poses.CORNER_POSES)),
        (bodies.EDGES, bodies.edge_name, edge, placement.EDGE_ROTATIONS, len(poses.EDGE_POSES)),
        (bodies.CENTERS, bodies.center_name, center, placement.CENTER_ROTATIONS, len(poses.CENTER_POSES)),
    )
    for container, name, canonical, rotations, tiles_per_piece in families:
        for i, r in enumerate(rotations):
            ctx.into(container)
            piece = canonical if i == 0 else parts_stacks.copy_moved(ctx, canonical, placement.rotation_axes(r),
                                                                     name(i))
            _name(piece, name(i), built)
            ctx.into(bodies.TILES)
            for _ in range(tiles_per_piece):
                tname = bodies.tile_name(placed)
                a = tile_frames[placed]
                placed += 1
                if placed == bodies.TILE_COUNT:
                    body = fusion.move(ctx, tile, a, f"{tname} move")
                else:
                    body = parts_stacks.copy_moved(ctx, tile, a, tname)
                _name(body, tname, built)

    # [stackFor] Six stacks in center order: sleeve, bolt, nut.
    for i, r in enumerate(placement.CENTER_ROTATIONS):
        site = ctx.dm.center_sites[i]
        _name(parts_stacks.sleeve(ctx.into(bodies.SLEEVES), placement.rotation_axes(r), bodies.sleeve_name(i)),
              bodies.sleeve_name(i), built)
        _name(parts_stacks.bolt(ctx.into(bodies.BOLTS), site, bodies.bolt_name(i)), bodies.bolt_name(i), built)
        _name(parts_stacks.nut(ctx.into(bodies.NUTS), site, bodies.nut_name(i)), bodies.nut_name(i), built)

    if ctx.p.core == CORE_SPHERE:
        # [coreK] The two halves, the two keys, then each joint's bolt and nut.
        for name, upper in ((bodies.UPPER_HALF, True), (bodies.LOWER_HALF, False)):
            _name(parts_core.build_half(ctx.into(bodies.CORE_HALVES), upper), name, built)
        for i in range(len(profiles.KEY_CENTERS)):
            _name(parts_core.build_key(ctx.into(bodies.KEYS), i, bodies.key_name(i)), bodies.key_name(i), built)
        for i, site in enumerate(ctx.dm.joint_sites):
            bname, nname = bodies.joint_bolt_name(i), bodies.joint_nut_name(i)
            _name(parts_core.joint_bolt(ctx.into(bodies.BOLTS), site, bname), bname, built)
            _name(parts_core.joint_nut(ctx.into(bodies.NUTS), site, nname), nname, built)
    else:
        # [coreS]
        _name(parts_core.build_spider(ctx.into(bodies.CORE)), bodies.SPIDER, built)
    return built
