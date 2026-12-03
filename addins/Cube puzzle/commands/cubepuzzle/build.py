"""Orchestration: creates the Cube puzzle component and its container components, then builds the bodies in the
gallery's order [assembly.go Build].

# Deviation: no parameter table and no sketch dimensions or constraints; plain numbers are used throughout
(repo-wide precedent, docs/cubepuzzle/deviations.md in decad-converter).
# Deviation: the gallery's NewDocument chain tolerance has no Fusion counterpart and is not used.
# Deviation: containers are sub-components of the top component at the identity transform, created before the first
body; each body is built in its container's component, because Fusion groups bodies only through components.
"""

from __future__ import annotations

import dataclasses
import time
import typing

import adsk.fusion

from ...lib.gen import bodies, expected
from ...lib.gen.params import Dimensions, Params
from ...lib.gen.report import Expect
from ...lib.gen.validate import derive
from . import checks, fusion, parts_pieces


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
    top = fusion.new_component(design.rootComponent, bodies.TOP_NAME).component
    ctx = BuildContext(comp=top, top=top, p=p, dm=dm, log=log)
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
    # [Build] The canonical tile, then the canonical corner, edge and center.
    tile = parts_pieces.build_tile(ctx.into(bodies.TILES))
    _name(parts_pieces.build_corner(ctx.into(bodies.CORNERS)), bodies.corner_name(0), built)
    _name(parts_pieces.build_edge(ctx.into(bodies.EDGES)), bodies.edge_name(0), built)
    _name(parts_pieces.build_center(ctx.into(bodies.CENTERS)), bodies.center_name(0), built)
    # [placer.family] The 54th tile placement moves the canonical tile itself into the last pocket.
    last = bodies.tile_name(bodies.TILE_COUNT - 1)
    _name(fusion.move(ctx.into(bodies.TILES), tile, expected.tile_frames()[-1], f"{last} move"), last, built)
    return built
