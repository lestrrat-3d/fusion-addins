# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""Round outlines in the plan's own solids, and the rim edges found on them."""

import math
import unittest

from load import gen


def rounded_plate(wall):
    """A plate 10 x 10 x 2 whose corner at (10, 10) has a radius of 1, and a wall that starts at x = wall and rises
    from it. Past the corner's start at x = 9 the wall's side cuts the top's edge and round a hair apart."""
    def op(points, curves, origin, height):
        return {"kind": "extrude", "at": "test", "up": height, "down": 0.0, "start": 0.0, "regions": [[list(range(len(curves))), []]],
                "frame": {"origin": origin, "u": [1.0, 0.0, 0.0], "v": [0.0, 1.0, 0.0]},
                "sketch": {"points": points, "curves": curves, "constraints": [], "regions": []}}

    checks = gen("rt.checks")
    plate = checks.Prism(op([[0.0, 0.0], [10.0, 0.0], [10.0, 9.0], [9.0, 10.0], [0.0, 10.0], [9.0, 9.0]],
                            [["line", 0, 1, False], ["line", 1, 2, False], ["arc", 5, 2, 3], ["line", 3, 4, False],
                             ["line", 4, 0, False]], [0.0, 0.0, 0.0], 2.0))
    block = checks.Prism(op([[1.0, 1.0], [wall, 1.0], [wall, 2.0], [1.0, 2.0]],
                            [["line", i, (i + 1) % 4, False] for i in range(4)], [0.0, 0.0, 1.0], 4.0))
    return checks.Union([plate, block])


class RoundTest(unittest.TestCase):
    def test_a_point_by_an_arc_is_on_its_exact_side(self):
        plate = rounded_plate(9.03)
        for step in range(1, 500):
            angle = math.pi / 2 * step / 500
            for out, inside in ((-1e-9, True), (1e-9, False)):
                with self.subTest(step=step, out=out):
                    at = gen("rt.r3").Vec(9 + (1 + out) * math.cos(angle), 9 + (1 + out) * math.sin(angle), 0.5)
                    self.assertEqual(plate.inside(at), inside)

    def test_the_rim_closes_where_a_round_starts_beside_a_cut(self):
        rim = gen("rt.rim")
        up = gen("rt.r3").Vec(0.0, 0.0, 1.0)
        for wall in (9.3, 9.03, 9.01, 9.001):
            with self.subTest(wall=wall):
                outline = max(rim.loops(rim.boundary(rounded_plate(wall), rim.Plane2(up, 2.0))),
                              key=lambda loop: sum(p.length() for p in loop))
                self.assertAlmostEqual(sum(p.length() for p in outline), 38 + math.pi / 2, places=5)


class SpanTest(unittest.TestCase):
    """An extrude that reaches to both sides of its sketch, with two outlines in it."""

    def test_both_sides_and_both_outlines(self):
        checks, point = gen("rt.checks"), gen("rt.r3").Vec
        curves = [["line", i, (i + 1) % 4, False] for i in range(4)] + [["circle", 4, 1.0]]
        prism = checks.Prism({
            "up": 3.0, "down": 2.0, "start": 0.0, "regions": [[[0, 1, 2, 3], []], [[4], []]],
            "frame": {"origin": [0.0, 0.0, 10.0], "u": [1.0, 0.0, 0.0], "v": [0.0, 1.0, 0.0]},
            "sketch": {"points": [[0.0, 0.0], [2.0, 0.0], [2.0, 2.0], [0.0, 2.0], [6.0, 1.0]], "curves": curves}})
        for x, inside in ((1.0, True), (3.5, False), (6.0, True), (7.5, False)):
            for z, within in ((7.9, False), (8.1, True), (12.9, True), (13.1, False)):
                with self.subTest(x=x, z=z):
                    self.assertEqual(prism.inside(point(x, 1.0, z)), inside and within)
        flat = {round(s.origin.z, 9) for s, _ in prism.patches() if s.kind == "plane" and abs(s.axis.z) == 1.0}
        self.assertEqual(flat, {8.0, 13.0})


    def test_a_start_away_from_the_sketch(self):
        checks, point = gen("rt.checks"), gen("rt.r3").Vec
        prism = checks.Prism({
            "start": -4.0, "up": 2.5, "down": 0.0, "regions": [[[0], []]],
            "frame": {"origin": [0.0, 0.0, 10.0], "u": [1.0, 0.0, 0.0], "v": [0.0, 1.0, 0.0]},
            "sketch": {"points": [[0.0, 0.0]], "curves": [["circle", 0, 1.0]]}})
        for z, within in ((5.9, False), (6.1, True), (8.4, True), (8.6, False), (10.1, False)):
            with self.subTest(z=z):
                self.assertEqual(prism.inside(point(0.2, 0.1, z)), within)


    def test_a_tapered_extrude_leans_from_its_start(self):
        """Up or down from the start, the section narrows by 45 degrees, or widens with the opposite angle."""
        checks, point = gen("rt.checks"), gen("rt.r3").Vec
        for order in ((0, 1, 2, 3), (3, 2, 1, 0)):
            for up, down in ((1.0, 0.0), (0.0, 1.0)):
                for angle, half in ((math.pi / 4, 2.0), (-math.pi / 4, 4.0)):
                    with self.subTest(order=order, up=up, angle=angle):
                        solid = checks.Tapered({
                            "start": 5.0, "up": up, "down": down, "taper": angle, "regions": [[[0, 1, 2, 3], []]],
                            "frame": {"origin": [0.0, 0.0, 10.0], "u": [1.0, 0.0, 0.0], "v": [0.0, 1.0, 0.0]},
                            "sketch": {"points": [[-3.0, -3.0], [3.0, -3.0], [3.0, 3.0], [-3.0, 3.0]],
                                       "curves": [["line", order[i], order[(i + 1) % 4], False] for i in range(4)]}})
                        far = 15.0 + up - down
                        self.assertAlmostEqual(solid.box[1].x, max(3.0, half))
                        for z, reach in ((15.0 + 0.001 * (far - 15.0), 3.0), (15.0 + 0.999 * (far - 15.0), half)):
                            self.assertTrue(solid.inside(point(reach - 0.01, 0.3, z)))
                            self.assertFalse(solid.inside(point(reach + 0.01, 0.3, z)))
                        self.assertFalse(solid.inside(point(0.0, 0.0, 15.0 - 0.01 * (far - 15.0))))


if __name__ == "__main__":
    unittest.main()
