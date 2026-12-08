import dataclasses
import math
import unittest

import _support  # noqa: F401
from gen import bodies, curves, frames, poses, profiles, supports
from gen.params import default_params


class PocketSupportTest(unittest.TestCase):
    def test_default_bounds_in_print_orientation(self):
        centers = ((-19.25, -19.25), (0.0, -19.125), (0.0, 0.0))
        prisms = supports.pocket_supports(default_params())
        self.assertEqual(tuple(s.name for s in prisms), bodies.SUPPORT_NAMES)
        for support, (x, y) in zip(prisms, centers, strict=True):
            with self.subTest(piece=support.name):
                want = (x - 4.7, y - 4.7, -28.5, x + 4.7, y + 4.7, -26.55)
                for got, expected in zip(support.bounds, want, strict=True):
                    self.assertAlmostEqual(got, expected)
                arcs = [c for c in support.loop() if isinstance(c, curves.Arc)]
                self.assertEqual(len(arcs), 4)
                for arc in arcs:
                    self.assertAlmostEqual(math.dist(arc.center, arc.start), 1.45)

    def test_near_limit_values_keep_buildable_geometry(self):
        p = dataclasses.replace(default_params(), support_layer_height=1.95, support_side_gap=5.65)
        for support in supports.pocket_supports(p):
            self.assertAlmostEqual(support.height, 0.1)
            self.assertAlmostEqual(2 * support.half, 0.1)
        # A corner radius too small to draw becomes a sharp corner.
        p = dataclasses.replace(default_params(), support_side_gap=2.449999999)
        for support in supports.pocket_supports(p):
            self.assertEqual(support.radius, 0.0)
            self.assertEqual([type(c) for c in support.loop()], [curves.Line] * 4)

    def test_fit_through_pocket_cutter(self):
        # Derive the allowable void from the same cutter loop and pose that cut each piece. The union with
        # the groove only enlarges this void. The inset also fits while translating toward the bed.
        cutter_loop = profiles.pocket_loop()
        cutter_arc = next(c for c in cutter_loop if isinstance(c, curves.Arc))
        cutter_radius = math.dist(cutter_arc.center, cutter_arc.start)
        cutter_half = max(abs(c.start[0]) for c in cutter_loop)
        corner_center = cutter_half - cutter_radius
        bed_pockets = (poses.CORNER_POSES[2], poses.EDGE_POSES[0], poses.CENTER_POSES[0])
        for gap in (0.6, 1.0, 2.45, 3.0):
            p = dataclasses.replace(default_params(), support_layer_height=0.1, support_side_gap=gap)
            for support, pose in zip(supports.pocket_supports(p), bed_pockets, strict=True):
                with self.subTest(piece=support.name, gap=gap):
                    cutter = poses.pocket_tool_frame(pose)
                    ceiling = frames.apply(cutter, (0.0, 0.0, profiles.POCKET_LENGTH))[2]
                    x0, y0, bed, x1, y1, top = support.bounds
                    self.assertEqual(bed, pose.center[2])
                    self.assertGreater(bed, cutter[0][2])
                    self.assertAlmostEqual(ceiling - top, p.support_layer_height)
                    self.assertAlmostEqual(cutter_half - (x1 - x0) / 2, gap)
                    self.assertAlmostEqual(cutter_half - (y1 - y0) / 2, gap)
                    # The same convex XY profile runs the full prism height.
                    to_cutter = frames.inverse(cutter)
                    for x, y in curves.loop_polygon(support.loop(), math.radians(5)):
                        u, v, _ = frames.apply(to_cutter, (x, y, bed))
                        a, b = abs(u) - corner_center, abs(v) - corner_center
                        distance = math.hypot(max(a, 0), max(b, 0)) + min(max(a, b), 0) - cutter_radius
                        self.assertLessEqual(distance, -gap + 1e-12)


if __name__ == "__main__":
    unittest.main()
