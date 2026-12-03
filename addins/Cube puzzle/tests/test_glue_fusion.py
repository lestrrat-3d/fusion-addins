"""The pure parts of the fusion wrappers (edge searches, arc drawing, moves), with adsk mocked."""

import types
import unittest
from unittest import mock

import _glue
from gen import frames
from gen.curves import Arc, Line
from gen.profiles import arc_at, line_at


def _pt(x, y, z):
    return types.SimpleNamespace(x=x, y=y, z=z)


class FusionTest(unittest.TestCase):
    def setUp(self):
        self.adsk = _glue.adsk_mock()
        self.adsk.core.Point3D.create = _pt
        self.f = _glue.load("fusion", self.adsk)
        self.types = self.adsk.core.Curve3DTypes

    def edge(self, a, b, kind="line"):
        """An edge from a to b (mm)."""
        curve = {"line": self.types.Line3DCurveType, "arc": self.types.Arc3DCurveType}[kind]
        return types.SimpleNamespace(
            geometry=types.SimpleNamespace(curveType=curve),
            startVertex=types.SimpleNamespace(geometry=_pt(*(v / 10 for v in a))),
            endVertex=types.SimpleNamespace(geometry=_pt(*(v / 10 for v in b))))

    def body(self, edges):
        return types.SimpleNamespace(edges=types.SimpleNamespace(count=len(edges), item=lambda i: edges[i]))

    def test_edges_matching(self):
        a = self.edge((0, 0, 0), (10, 0, 0))
        b = self.edge((10, 0, 0), (10, 5, 0), "arc")
        c = self.edge((0, 0, 0), (0, 10, 0))
        got = self.f.edges_matching(self.body([a, b, c]), [line_at((0, 0, 0), (1, 0, 0)), arc_at((10, 5, 0))], "t")
        self.assertEqual(got, [a, b])
        with self.assertRaises(self.f.BuildError):
            self.f.edges_matching(self.body([a]), [line_at((0, 0, 0), (0, 0, 1))], "t")

    def test_degenerate_edges_skipped(self):
        a = self.edge((0, 0, 0), (10, 0, 0))
        none = types.SimpleNamespace(geometry=None)
        self.assertEqual(self.f.edges_matching(self.body([none, a]), [line_at((10, 0, 0), (-1, 0, 0))], "t"), [a])

    def test_held_edges(self):
        a = self.edge((0, 0, 0), (1, 1, 1), "arc")
        b = self.edge((5, 5, 5), (6, 6, 6), "arc")
        got = self.f.held_edges(self.body([a, b]), [((1.03, 1, 1), (0, 0, 0)), ((5, 5, 5), (6, 6, 6.04))], "j")
        self.assertEqual(got, [a, b])
        with self.assertRaises(self.f.BuildError):
            self.f.held_edges(self.body([a, b]), [((0, 0, 0), (1, 1, 1.2))], "j")
        twice = self.edge((0, 0, 0), (1, 1, 1), "arc")
        with self.assertRaises(self.f.BuildError):
            self.f.held_edges(self.body([a, twice]), [((0, 0, 0), (1, 1, 1))], "j")

    def test_draw_loop_arcs_through_their_middle(self):
        calls = []
        sk = types.SimpleNamespace(name="s", modelToSketchSpace=lambda p: p)
        sk.sketchPoints = types.SimpleNamespace(add=lambda p: ("sp", p.x, p.y, p.z))
        sk.sketchCurves = types.SimpleNamespace(
            sketchLines=types.SimpleNamespace(addByTwoPoints=lambda a, b: calls.append(("line", a, b))),
            sketchArcs=types.SimpleNamespace(addByThreePoints=lambda a, m, b: calls.append(("arc", a, m, b))))
        loop = [Arc((0.0, 0.0), (-10.0, 0.0), (10.0, 0.0)), Line((10.0, 0.0), (-10.0, 0.0))]
        self.f.draw_loop(sk, self.f.XZ, loop)
        arc = calls[0]
        self.assertEqual(arc[1], ("sp", -1.0, 0.0, 0.0))
        mid = arc[2]
        # The counterclockwise half from (-10, 0) to (10, 0) passes (0, -10): on XZ that is model z = -1 cm.
        self.assertAlmostEqual(mid.x, 0.0)
        self.assertAlmostEqual(mid.z, -1.0)
        self.assertIs(calls[1][2], arc[1])  # shared end point

    def test_cut_that_removes_nothing_logs(self):
        log = []
        target = types.SimpleNamespace(volume=1.0)
        result = types.SimpleNamespace(volume=1.0, preciseBoundingBox=types.SimpleNamespace(
            minPoint=_pt(0, 0, 0), maxPoint=_pt(1, 1, 1)))
        tool = types.SimpleNamespace(preciseBoundingBox=result.preciseBoundingBox)
        feat = types.SimpleNamespace(bodies=types.SimpleNamespace(count=1, item=lambda i: result))
        comp = types.SimpleNamespace(features=types.SimpleNamespace(combineFeatures=types.SimpleNamespace(
            createInput=lambda t, c: types.SimpleNamespace(), add=lambda inp: feat)))
        ctx = types.SimpleNamespace(comp=comp, log=types.SimpleNamespace(write=lambda e, f: log.append((e, dict(f)))))
        self.f.cut(ctx, target, tool, "pocket")
        self.assertEqual([(e, f["step"], f["result"]) for e, f in log], [("cut", "pocket", "FAIL")])
        log.clear()
        result.volume = 0.5
        self.f.cut(ctx, target, tool, "pocket")
        self.assertEqual(log, [])

    def test_cut_revolve_that_removes_nothing_logs(self):
        log = []
        target = types.SimpleNamespace(volume=1.0, preciseBoundingBox=types.SimpleNamespace(
            minPoint=_pt(0, 0, 0), maxPoint=_pt(1, 1, 1)))
        feat = types.SimpleNamespace(bodies=types.SimpleNamespace(count=1, item=lambda i: target))
        self.f.profile = lambda ctx, plane, loop, what, holes=(): types.SimpleNamespace(
            parentSketch=types.SimpleNamespace())
        revolves = types.SimpleNamespace(createInput=lambda pr, ax, op: types.SimpleNamespace(
            setAngleExtent=lambda sym, ang: True), add=lambda inp: feat)
        comp = types.SimpleNamespace(features=types.SimpleNamespace(revolveFeatures=revolves),
                                     xConstructionAxis=None, zConstructionAxis=None)
        ctx = types.SimpleNamespace(comp=comp, log=types.SimpleNamespace(write=lambda e, f: log.append((e, dict(f)))))
        self.f.cut_revolve(ctx, self.f.XY, [], target, "inner sphere")
        self.assertEqual([(e, f["step"], f["result"]) for e, f in log], [("cut", "inner sphere", "FAIL")])

    def _sketch(self, profile_loops):
        """A fake sketch whose profiles have the given loop counts; it records the circles drawn."""
        circles = []
        profiles = [types.SimpleNamespace(profileLoops=types.SimpleNamespace(count=n)) for n in profile_loops]
        sk = types.SimpleNamespace(
            name="s", isComputeDeferred=True, modelToSketchSpace=lambda p: p,
            sketchPoints=types.SimpleNamespace(add=lambda p: p),
            sketchCurves=types.SimpleNamespace(
                sketchLines=types.SimpleNamespace(addByTwoPoints=lambda a, b: None),
                sketchArcs=types.SimpleNamespace(addByThreePoints=lambda a, m, b: None),
                sketchCircles=types.SimpleNamespace(addByCenterRadius=lambda c, r: circles.append((c, r)))),
            profiles=types.SimpleNamespace(count=len(profiles), item=lambda i: profiles[i]))
        self.f.new_sketch = lambda ctx, plane, name: sk
        return sk, profiles, circles

    def test_profile_with_holes(self):
        _, profiles, circles = self._sketch([1, 2])  # the hole's own disc, and the outline with its hole
        loop = [Line((0.0, 0.0), (5.0, 0.0)), Line((5.0, 0.0), (0.0, 5.0)), Line((0.0, 5.0), (0.0, 0.0))]
        got = self.f.profile(None, self.f.XY, loop, "nut", holes=(((1.0, 1.0), 0.5),))
        self.assertIs(got, profiles[1])
        self.assertEqual(len(circles), 1)
        self.assertAlmostEqual(circles[0][1], 0.05)  # cm
        self._sketch([1, 1])
        with self.assertRaises(self.f.BuildError):
            self.f.profile(None, self.f.XY, loop, "nut", holes=(((1.0, 1.0), 0.5),))
        self._sketch([1, 1])
        with self.assertRaises(self.f.BuildError):
            self.f.profile(None, self.f.XY, loop, "plain")

    def test_cut_extrude(self):
        log, inputs = [], []
        target = types.SimpleNamespace(volume=1.0, preciseBoundingBox=types.SimpleNamespace(
            minPoint=_pt(0, 0, 0), maxPoint=_pt(1, 1, 1)))
        feat = types.SimpleNamespace(bodies=types.SimpleNamespace(count=1, item=lambda i: target))
        self.f.profile = lambda ctx, plane, loop, what, holes=(): types.SimpleNamespace(
            parentSketch=types.SimpleNamespace())

        def create(pr, op):
            inp = types.SimpleNamespace(setOneSideExtent=lambda e, d: None)
            inputs.append(inp)
            return inp

        extrudes = types.SimpleNamespace(createInput=create, add=lambda inp: feat)
        ctx = types.SimpleNamespace(comp=types.SimpleNamespace(features=types.SimpleNamespace(
            extrudeFeatures=extrudes)), log=types.SimpleNamespace(write=lambda e, f: log.append((e, dict(f)))))
        self.f.cut_extrude(ctx, [], target, -17.0, 34.0, "side cut")
        self.assertEqual(inputs[0].participantBodies, [target])
        self.adsk.core.ValueInput.createByReal = lambda v: ("real", v)
        self.adsk.fusion.OffsetStartDefinition.create = lambda v: ("offset", v)
        self.f.cut_extrude(ctx, [], target, -17.0, 34.0, "side cut")
        self.assertEqual(inputs[1].startExtent, ("offset", ("real", -1.7)))  # cm
        self.assertEqual([(e, f["step"]) for e, f in log], [("cut", "side cut")] * 2)

    def test_circular_edges_at(self):
        def circle(center, radius):
            g = types.SimpleNamespace(curveType=self.types.Circle3DCurveType, center=_pt(*center), radius=radius)
            return types.SimpleNamespace(geometry=g)

        self.adsk.core.Circle3D.cast = lambda g: g
        hit = circle((0, 0, 0), 0.1)
        edges = [hit, circle((0, 0, 0.5), 0.1), circle((0, 0, 0), 0.2), circle((0.3, 0, 0), 0.1)]
        self.assertEqual(self.f.circular_edges_at(self.body(edges), 1.0, 0.0), [hit])

    def test_selector_tolerance(self):
        a = self.edge((0, 0, 0), (10, 0, 0))
        with self.assertRaises(self.f.BuildError):
            self.f.edges_matching(self.body([a]), [line_at((0, 0, 0.01), (1, 0, 0))], "t")

    def test_move_skips_identity(self):
        ctx = types.SimpleNamespace(comp=None, placement_axes=frames.IDENTITY)
        body = object()
        self.assertIs(self.f.move(ctx, body, frames.IDENTITY, "m"), body)

    def test_move_is_conjugated_by_the_placement(self):
        from gen.params import frame_axes, placement_frame
        given = []
        comp = mock.MagicMock()
        comp.features.moveFeatures.createInput2.return_value.defineAsFreeMove = lambda m: given.append(m) or True
        turn = frames.rotation((0.0, 1.0, 0.0), 180.0)
        self.f._matrix = lambda axes: axes
        for w in (frames.IDENTITY, frame_axes(placement_frame((0.0, 0.0, 48.0), (1.0, 1.0, 0.0)))):
            given.clear()
            self.f.move(types.SimpleNamespace(comp=comp, placement_axes=w), object(), turn, "m")
            self.assertEqual(given, [frames.conjugate(turn, w)])
        # With no placement the matrix is the move itself.
        self.assertEqual(frames.conjugate(turn, frames.IDENTITY), turn)

    def test_new_component_transform(self):
        from gen.params import frame_axes, placement_frame
        parent = mock.MagicMock()
        self.f._matrix = lambda axes: axes
        self.f.new_component(parent, "Corners")
        parent.occurrences.addNewComponent.assert_called_once_with(frames.IDENTITY)
        w = frame_axes(placement_frame((1.0, 2.0, 3.0), (0.0, 0.0, -1.0)))
        parent.reset_mock()
        self.assertIs(self.f.new_component(parent, "Cube puzzle", w), parent.occurrences.addNewComponent.return_value)
        parent.occurrences.addNewComponent.assert_called_once_with(w)


if __name__ == "__main__":
    unittest.main()
