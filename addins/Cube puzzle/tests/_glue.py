"""Shared helpers for the glue tests: import a glue module with adsk mocked, and a recording stand-in for the
`fusion` wrapper module so a part builder's steps can be read back in order."""

from __future__ import annotations

import importlib
import sys
from unittest import mock

import _support
from gen import frames

PKG = "Cube puzzle.commands.cubepuzzle"


def adsk_mock() -> mock.MagicMock:
    adsk = mock.MagicMock()
    adsk.fusion.FeatureOperations.CutFeatureOperation = "cut"
    adsk.fusion.FeatureOperations.JoinFeatureOperation = "join"
    adsk.fusion.FeatureOperations.IntersectFeatureOperation = "intersect"
    return adsk


def load(name: str, adsk: mock.MagicMock | None = None):
    """Import PKG.name freshly with adsk mocked."""
    adsk = adsk or adsk_mock()
    fakes = {"adsk": adsk, "adsk.core": adsk.core, "adsk.fusion": adsk.fusion}
    with mock.patch.dict(sys.modules, fakes), mock.patch.object(sys, "path", [_support.ADDINS] + sys.path):
        for mod in list(sys.modules):
            if mod.startswith(PKG):
                sys.modules.pop(mod)
        return importlib.import_module(f"{PKG}.{name}")


class Body:
    def __init__(self, what, centre=(0.0, 0.0, 0.0)):
        self.what = what
        self.name = ""
        self.isSolid = True
        self.centre = centre


class Feat:
    def __init__(self, body):
        self.bodies = mock.MagicMock()
        self.bodies.item.return_value = body
        self.parentSketch = mock.MagicMock()


class RecordingFusion:
    """Stands in for the fusion module: records (call, what, extra) and returns placeholder bodies. A fillet or chamfer
    whose `what` is in `refuse` raises BuildError, as Fusion refusing it would."""

    XY, XZ = "xy", "xz"

    class BuildError(RuntimeError):
        pass

    def __init__(self, refuse: tuple[str, ...] = ()):
        self.calls: list[tuple] = []
        self.refuse = refuse
        self.areas: list[float] = []  # cap_area results, in turn; empty: 0.0

    def _rec(self, call, what, *extra):
        self.calls.append((call, what) + extra)
        if call in ("fillet", "chamfer") and what in self.refuse:
            raise self.BuildError(f"{what}: refused")

    def steps(self, call=None):
        return [c[1] for c in self.calls if call is None or c[0] == call]

    def profile(self, ctx, plane, loop, what):
        self._rec("profile", what, plane)
        pr = mock.MagicMock()
        pr.loop = loop
        return pr

    def extrude(self, ctx, pr, z, length, what):
        self._rec("extrude", what, z, length)
        return Feat(Body(what))

    def prism(self, ctx, loop, z, length, what, holes=()):
        self._rec("prism", what, z, length, len(holes))
        return Body(what)

    def revolve(self, ctx, plane, loop, what):
        self._rec("revolve", what, plane, loop)
        return Body(what)

    def cut_revolve(self, ctx, plane, loop, target, what):
        self._rec("cut_revolve", what, plane, loop)
        return target

    def join(self, ctx, target, tool, what):
        self._rec("join", what)
        return target

    def intersect(self, ctx, target, tool, what):
        self._rec("intersect", what)
        return target

    def cut(self, ctx, target, tool, what):
        self._rec("cut", what)
        return target

    def fillet(self, ctx, edges, radius, what):
        self._rec("fillet", what, radius)

    def chamfer(self, ctx, edges, distance, what):
        self._rec("chamfer", what, distance)

    def chamfer_two(self, ctx, edge, one, two, flipped, what):
        self._rec("chamfer_two", what, flipped)
        return Feat(None)

    def delete_feature(self, feat, what):
        self._rec("delete", what)

    def move(self, ctx, body, axes, what):
        self._rec("move", what, axes)
        body.centre = frames.apply(axes, body.centre)
        return body

    def copy_body(self, ctx, body, what):
        self._rec("copy", what)
        return Body(what, body.centre)

    def centre_mm(self, body):
        return body.centre

    def cut_extrude(self, ctx, loop, target, z, length, what):
        self._rec("cut_extrude", what, z, length, loop)
        return target

    def circular_edges_at(self, body, radius, z):
        self._rec("circles", "circular edges", radius, z)
        return [object()]

    def edges_matching(self, body, sels, what):
        self._rec("edges", what, len(sels))
        return [object()] * len(sels)

    def held_edges(self, body, ends, what):
        self._rec("held", what, len(ends))
        return [object()] * len(ends)

    def cap_loop(self, body, z, what):
        self._rec("cap", what, z)
        return [object()]

    def cap_area(self, body, z, what):
        self._rec("cap_area", what, z)
        return self.areas.pop(0) if self.areas else 0.0

    def edge_along(self, edges, a, b, what):
        self._rec("edge_along", what, a, b)
        return object()

    def lines_along(self, edges, dirs):
        return [object()] * 4

    def volume_mm3(self, body):
        return 1.0
