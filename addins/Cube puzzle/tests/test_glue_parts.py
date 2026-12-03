"""The canonical part builders against a recording stand-in for the fusion module: the steps, their order, and
the fallbacks."""

import dataclasses
import types
import unittest

import _glue
from gen import poses, profiles
from gen.params import default_params
from gen.validate import derive


class FakeLog:
    enabled = True

    def __init__(self):
        self.records = []

    def write(self, event, fields):
        self.records.append((event, dict(fields)))


class PartsTest(unittest.TestCase):
    def setUp(self):
        self.parts = _glue.load("parts_pieces")

    def run_part(self, fn, refuse=(), **changes):
        p = dataclasses.replace(default_params(), **changes)
        rec = _glue.RecordingFusion(refuse)
        self.parts.fusion = rec
        ctx = types.SimpleNamespace(p=p, dm=derive(p), log=FakeLog(), raw=[])
        getattr(self.parts, fn)(ctx)
        return rec, ctx

    def test_corner_order(self):
        rec, ctx = self.run_part("build_corner")
        big = [c[1] for c in rec.calls if c[0] in ("extrude", "prism", "revolve", "cut_revolve", "join", "intersect",
                                                     "cut", "fillet", "move")]
        self.assertEqual(big[:9], [
            "corner block", "corner block inner round", "corner block face round", "foot octant",
            "foot octant round", "foot ball", "foot blob", "corner block and foot", "corner inner sphere"])
        self.assertIn("corner J1 round", big)
        self.assertEqual([s for s in big if s.startswith("corner pocket") and not s.endswith(("prism", "groove",
                         "union", "move"))], ["corner pocket 1", "corner pocket 2", "corner pocket 3"])
        self.assertEqual([c[2] for c in rec.calls if c[0] == "held"], [6])
        self.assertEqual(ctx.raw[0][0], "corner block")

    def test_j1_skipped_outside_the_round_box(self):
        rec, _ = self.run_part("build_corner", inner_round=5.5)
        self.assertNotIn("corner J1 round", rec.steps())

    def test_refused_junction_round_falls_back(self):
        rec, ctx = self.run_part("build_corner", refuse=("corner J1 round",))
        self.assertEqual(ctx.log.records[0][0], "fallback")
        self.assertEqual(ctx.log.records[0][1]["step"], "corner J1 round")
        self.assertIn("corner pocket 3", rec.steps("cut"))

    def test_refused_inner_round_rebuilds_with_sharp_corners(self):
        rec, ctx = self.run_part("build_edge", refuse=("edge block inner round",))
        self.assertEqual(ctx.log.records[0][1]["step"], "edge block inner round")
        self.assertEqual(rec.steps("delete"), ["edge block", "edge block sketch"])
        self.assertIn("edge block sharp", rec.steps("prism"))
        self.assertEqual([c[2] for c in rec.calls if c[1] == "edge block straight inner round" and c[0] == "edges"],
                         [5])

    def test_wrong_junction_edge_count_stops(self):
        rec = _glue.RecordingFusion()

        def held(body, ends, what):
            raise rec.BuildError(f"{what}: 0 edges")

        rec.held_edges = held
        self.parts.fusion = rec
        p = default_params()
        ctx = types.SimpleNamespace(p=p, dm=derive(p), log=FakeLog(), raw=[])
        with self.assertRaisesRegex(rec.BuildError, "corner J1 round: 0 edges"):
            self.parts.build_corner(ctx)
        self.assertEqual(ctx.log.records, [])

    def test_refused_straight_inner_round_stops(self):
        with self.assertRaisesRegex(_glue.RecordingFusion.BuildError, "straight inner round"):
            self.run_part("build_edge", refuse=("edge block inner round", "edge block straight inner round"))

    def test_raw_volume_only_at_default_rounds(self):
        _, ctx = self.run_part("build_corner", inner_round=5.5)
        self.assertEqual(ctx.raw, [])

    def test_junction_radii(self):
        rec, _ = self.run_part("build_corner")
        self.assertEqual([c[2] for c in rec.calls if c[0] == "fillet" and c[1] == "corner J1 round"], [0.5])

    def test_edge_order(self):
        rec, _ = self.run_part("build_edge")
        order = rec.steps()
        for a, b in (("arm blob", "slab"), ("tongue tip rounds", "barrel"), ("barrel slab cut", "edge block and arm"),
                     ("edge shell cut", "edge inner sphere"), ("edge inner sphere", "edge J2 round"),
                     ("edge J2 round", "edge J3 round"), ("edge J3 round", "edge pocket 1")):
            self.assertLess(order.index(a), order.index(b), (a, b))
        self.assertEqual([c[2] for c in rec.calls if c[0] == "held"], [2, 6])
        self.assertEqual([c[2] for c in rec.calls if c[0] == "fillet" and c[1] == "edge J2 round"], [0.5])
        self.assertEqual([c[2] for c in rec.calls if c[0] == "fillet" and c[1] == "edge J3 round"], [0.8])

    def test_refused_j3_round_falls_back(self):
        rec, ctx = self.run_part("build_edge", refuse=("edge J3 round",))
        self.assertEqual([(e, f["step"]) for e, f in ctx.log.records], [("fallback", "edge J3 round")])
        self.assertIn("edge pocket 2", rec.steps("cut"))

    def test_center_revolves_about_minus_z(self):
        rec, _ = self.run_part("build_center")
        cuts = [c for c in rec.calls if c[0] == "cut_revolve"]
        self.assertEqual([c[1] for c in cuts], ["center cutter", "center bores"])
        self.assertTrue(all(c[2] == "xz" for c in cuts))
        # (rho, -a): every point of the cutter lies at z <= -9.
        self.assertTrue(all(pt[1] <= -9.0 for c in cuts[0][3] for pt in (c.start, c.end)))
        self.assertIn(("cap", "center block face round", -28.5), rec.calls)

    def test_pocket_frame_and_groove(self):
        rec, _ = self.run_part("build_center")
        move = [c for c in rec.calls if c[0] == "move"][0]
        self.assertEqual(move[2], poses.pocket_tool_frame(poses.CENTER_POSES[0]))
        groove = [c for c in rec.calls if c[1] == "center pocket groove" and c[0] == "prism"][0]
        self.assertAlmostEqual(groove[2], 2.4 - profiles.groove_h(default_params()))

    def test_no_groove_without_bead(self):
        rec, _ = self.run_part("build_center", tile_bead=0.0)
        self.assertNotIn("center pocket groove", rec.steps())

    def test_tile(self):
        rec, _ = self.run_part("build_tile")
        self.assertEqual(rec.steps(), ["tile", "tile top", "tile top chamfer",
                                       "tile bead", "tile bead", "tile bead", "tile bead chamfer", "tile bead union"])
        rec, _ = self.run_part("build_tile", tile_bead=0.0)
        self.assertEqual(rec.steps(), ["tile", "tile top", "tile top chamfer"])


class StacksTest(unittest.TestCase):
    def setUp(self):
        self.stacks = _glue.load("parts_stacks")
        self.rec = _glue.RecordingFusion()
        self.stacks.fusion = self.rec
        p = default_params()
        self.ctx = types.SimpleNamespace(p=p, dm=derive(p), log=FakeLog(), shared={})

    def test_bolt_steps(self):
        site = self.ctx.dm.center_sites[0]
        self.stacks.bolt(self.ctx, site, "Bolt -Z")
        self.assertEqual([c[0] for c in self.rec.calls], ["revolve", "circles", "fillet", "cut_extrude", "move"])
        self.assertEqual(self.rec.calls[-1][2], site.bolt_axes())
        self.stacks.bolt(self.ctx, self.ctx.dm.center_sites[1], "Bolt +Z")
        self.assertEqual([c[0] for c in self.rec.calls[5:]], ["copy", "move"])

    def test_nut_steps(self):
        site = self.ctx.dm.center_sites[2]
        self.stacks.nut(self.ctx, site, "Nut -X")
        self.assertEqual(self.rec.steps(), ["Nut -X", "Nut -X lower chamfer", "Nut -X upper chamfer", "Nut -X move"])
        self.assertEqual(self.rec.calls[-1][2], site.nut_axes())
        self.assertEqual(self.rec.calls[0][4], 1)  # the bore

    def test_sleeve_revolves_about_minus_z(self):
        self.stacks.sleeve(self.ctx, ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)), "S")
        rev = self.rec.calls[0]
        self.assertEqual((rev[0], rev[2]), ("revolve", "xz"))
        # (rho, z) on -Z: every point lies between the flange top and the seat, below the origin.
        from gen import constants as k
        zs = [pt[1] for c in rev[3] for pt in (c.start, c.end)]
        self.assertAlmostEqual(min(zs), -k.SLEEVE_TOP)
        self.assertAlmostEqual(max(zs), -k.SEAT)


if __name__ == "__main__":
    unittest.main()
