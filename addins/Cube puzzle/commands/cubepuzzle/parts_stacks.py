"""The copies of the canonical pieces and tiles [assembly.go placer.family, placement.go copyRotated/copyTile] and the
six center stacks [stack.go stackFor]: sleeve, M2 x 18 bolt and nut.

The gallery's `decad.Copy(...).Place(...)` is a copy/paste of the body into its container plus one free move
(knowledge/sketch-and-features.md "Copy of a body"): two timeline items per copy instead of the whole build.
"""

from __future__ import annotations

import typing

import adsk.fusion

from ...lib.gen import fasteners, frames, profiles
from ...lib.gen.fasteners import Site
from ...lib.gen.frames import Axes
from . import fusion
from .fusion import XZ

if typing.TYPE_CHECKING:
    from .build import BuildContext

# mm: how far a copy's centre of mass may lie from where the move should put it. Fusion computes the centre at low
# accuracy; 0.01 is the tolerance the Seven-segment copies ran with.
_COPY_TOL = 0.01


def copy_moved(ctx: BuildContext, src: adsk.fusion.BRepBody, rel: Axes, what: str) -> adsk.fusion.BRepBody:
    """A copy of src pasted into the current component and moved by rel. A copy whose centre of mass lands off its
    place stops the build."""
    want = frames.apply(rel, fusion.centre_mm(src))
    copy = fusion.move(ctx, fusion.copy_body(ctx, src, f"{what} copy"), rel, f"{what} move")
    got = fusion.centre_mm(copy)
    if max(abs(a - b) for a, b in zip(want, got)) > _COPY_TOL:
        raise fusion.BuildError(f"{what}: the copy's centre is at {got}, expected {want}")
    return copy


def _shared(ctx: BuildContext, key: str, pose: Axes, build: typing.Callable[[], adsk.fusion.BRepBody], what: str
            ) -> adsk.fusion.BRepBody:
    """[m2fastener PlaceBolt / PlaceNut] The first body of a kind is built by `build` (which also moves it onto pose);
    each later one is a copy of it moved by the frame that takes the first body's pose to its own.

    # Deviation: the gallery builds every bolt and nut; repeated ones are copies here (Seven-segment precedent,
    # knowledge/performance.md "Building a large model quickly")."""
    first = ctx.shared.get(key)
    if first is None:
        body = build()
        ctx.shared[key] = (body, pose)
        return body
    src, src_pose = first
    return copy_moved(ctx, src, frames.compose(pose, frames.inverse(src_pose)), what)


def sleeve(ctx: BuildContext, axes: Axes, what: str) -> adsk.fusion.BRepBody:
    """[stack.go sleeveBody] The sleeve revolved about -Z at the origin, then moved by the center's rotation, so it
    lies on that center's axis. Trim is 0, as in the gallery's Build.

    # Deviation: the gallery revolves each sleeve about its own axis; here every sleeve is revolved about -Z and
    # turned, because Fusion sketches here are on the origin planes
    # (docs/cubepuzzle/deviations.md in decad-converter)."""
    body = fusion.revolve(ctx, XZ, profiles.along_axis(profiles.sleeve_loop(), -1), what)
    return fusion.move(ctx, body, axes, f"{what} move")


def _build_bolt(ctx: BuildContext, site: Site, what: str) -> adsk.fusion.BRepBody:
    """[m2bolt Build] M2 socket head cap screw: revolved section, underhead fillet, hex socket; moved onto the site."""
    body = fusion.revolve(ctx, XZ, fasteners.bolt_section(site.length), what)
    edges = fusion.circular_edges_at(body, fasteners.SHANK_DIAMETER / 2, 0.0)
    if len(edges) != 1:
        raise fusion.BuildError(f"{what} underhead fillet: found {len(edges)} underhead edges, expected 1")
    fusion.fillet(ctx, edges, fasteners.UNDERHEAD_RADIUS, f"{what} underhead fillet")
    body = fusion.cut_extrude(ctx, fasteners.hexagon_loop(fasteners.SOCKET_ACROSS_FLATS), body,
                              fasteners.HEAD_HEIGHT - fasteners.SOCKET_DEPTH,
                              fasteners.SOCKET_DEPTH + fasteners.SOCKET_CUTTER_RISE, f"{what} socket")
    return fusion.move(ctx, body, site.bolt_axes(), f"{what} move")


def _build_nut(ctx: BuildContext, site: Site, what: str) -> adsk.fusion.BRepBody:
    """[m2nut Build] M2 hex nut: hexagon with a bore, then a revolved chamfer cut on each face; moved onto the site.

    # Deviation: each chamfer is one cut revolve of its section; the gallery's `hexnut` cuts a chamfer body
    # (Seven-segment precedent)."""
    nut = fusion.prism(ctx, fasteners.hexagon_loop(fasteners.NUT_ACROSS_FLATS), 0.0, fasteners.NUT_THICKNESS, what,
                       holes=(((0.0, 0.0), fasteners.NUT_BORE_DIAMETER / 2),))
    for side, upper in (("lower", False), ("upper", True)):
        nut = fusion.cut_revolve(ctx, XZ, fasteners.nut_chamfer_section(upper), nut, f"{what} {side} chamfer")
    return fusion.move(ctx, nut, site.nut_axes(), f"{what} move")


def bolt(ctx: BuildContext, site: Site, what: str) -> adsk.fusion.BRepBody:
    """The bolt on site; bolts of one length after the first are copies."""
    return _shared(ctx, f"bolt {site.length:g}", site.bolt_axes(), lambda: _build_bolt(ctx, site, what), what)


def nut(ctx: BuildContext, site: Site, what: str) -> adsk.fusion.BRepBody:
    """The nut on site; nuts after the first are copies."""
    return _shared(ctx, "nut", site.nut_axes(), lambda: _build_nut(ctx, site, what), what)


