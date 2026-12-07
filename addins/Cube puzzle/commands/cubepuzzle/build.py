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
# Deviation: build the owner's -Z sample and one of each distinct core part in their assembled positions
(docs/cubepuzzle/directives.md and deviations.md in decad-converter).
"""

from __future__ import annotations

import dataclasses
import time
import typing

import adsk.fusion

from ...lib.gen import bodies, expected, supports
from ...lib.gen.frames import IDENTITY, Axes
from ...lib.gen.params import CORE_SPHERE, Dimensions, Frame, Params, frame_axes
from ...lib.gen.report import Expect
from ...lib.gen.validate import derive
from . import checks, fusion, parts_core, parts_pieces, parts_sliding, parts_stacks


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


def _name(body: adsk.fusion.BRepBody, name: str, built: list[Built]) -> None:
    body.name = name
    built.append((name, body))


def build_all(ctx: BuildContext) -> list[Built]:
    """Build the -Z sample and the selected core bodies. Return (name, body) in build order."""
    built: list[Built] = []
    # [Build] The canonical tile, then the canonical corner, edge and center, each in its container.
    tile = parts_pieces.build_tile(ctx.into(bodies.TILES))
    if ctx.p.sliding_joints:
        corner_cap, corner_carrier = parts_sliding.build_assembled_corner(ctx.into(bodies.CORNERS))
        _name(corner_cap, bodies.CORNER_CAP, built)
        _name(corner_carrier, bodies.CORNER_CARRIER, built)
        edge_cap, edge_carrier = parts_sliding.build_assembled_edge(ctx.into(bodies.EDGES))
        _name(edge_cap, bodies.EDGE_CAP, built)
        _name(edge_carrier, bodies.EDGE_CARRIER, built)
    else:
        _name(parts_pieces.build_corner(ctx.into(bodies.CORNERS)), bodies.CORNER, built)
        _name(parts_pieces.build_edge(ctx.into(bodies.EDGES)), bodies.EDGE, built)
    _name(parts_pieces.build_center(ctx.into(bodies.CENTERS)), bodies.CENTER, built)

    # Move the canonical tile into the last pocket so no tile stays at the origin.
    ctx.into(bodies.TILES)
    for name, axes in zip(bodies.TILE_NAMES, expected.tile_frames(), strict=True):
        if name == bodies.TILE_NAMES[-1]:
            body = fusion.move(ctx, tile, axes, f"{name} move")
        else:
            body = parts_stacks.copy_moved(ctx, tile, axes, name)
        _name(body, name, built)

    # [stackFor] The -Z site is first in the gallery's center order.
    site = ctx.dm.center_sites[0]
    _name(parts_stacks.sleeve(ctx.into(bodies.SLEEVES), bodies.SLEEVE), bodies.SLEEVE, built)
    _name(parts_stacks.bolt(ctx.into(bodies.BOLTS), site, bodies.BOLT), bodies.BOLT, built)
    _name(parts_stacks.nut(ctx.into(bodies.NUTS), site, bodies.NUT), bodies.NUT, built)

    if ctx.p.core == CORE_SPHERE:
        # [coreK] Both distinct halves, one seam key and one M2 x 25 joint bolt.
        for name, upper in ((bodies.UPPER_HALF, True), (bodies.LOWER_HALF, False)):
            _name(parts_core.build_half(ctx.into(bodies.CORE_HALVES), upper), name, built)
        _name(parts_core.build_key(ctx.into(bodies.KEYS), 0, bodies.KEY), bodies.KEY, built)
        _name(parts_stacks.bolt(ctx.into(bodies.BOLTS), ctx.dm.joint_sites[0], bodies.JOINT_BOLT),
              bodies.JOINT_BOLT, built)
    else:
        # [coreS]
        _name(parts_core.build_spider(ctx.into(bodies.CORE)), bodies.SPIDER, built)

    # Stock bodies keep their -Z pocket supports. Sliding caps print separately, so only the center needs its prism.
    containers = bodies.container_of(ctx.p.core, ctx.p.sliding_joints)
    for support in supports.pocket_supports(ctx.p):
        body = fusion.prism(ctx.into(containers[support.name]), support.loop(), support.opening[2],
                            support.height, support.name)
        _name(body, support.name, built)
    return built
