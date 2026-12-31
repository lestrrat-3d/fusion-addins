# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""The no-solver rule refuses every sketch it has no proof for."""

import unittest

from load import gen


def square(change=None):
    sketch = gen("rt.sketch")
    frame = gen("rt.r3").Frame()
    drawing = sketch.Sketch(sketch.Plane(frame))
    points = []
    for x, y in ((1.0, 1.0), (3.0, 1.0), (3.0, 2.0), (1.0, 2.0)):
        point = drawing.create_point(x, y)
        drawing.add_constraint(sketch.new_horizontal_distance(drawing.origin(), point, x),
                               sketch.new_vertical_distance(drawing.origin(), point, y))
        points.append(point)
    for i in range(4):
        drawing.create_line(points[i], points[(i + 1) % 4])
    if change:
        change(sketch, drawing, points)
    return drawing


class SketchRuleTest(unittest.TestCase):
    def refused(self, change, word):
        drawing = square(change)
        _, error = drawing.solve(None)
        self.assertIsNotNone(error)
        self.assertIn(word, error.message)
        self.assertIsNotNone(drawing.verify(None).check())

    def test_accepts_a_dimensioned_square(self):
        drawing = square()
        self.assertEqual(drawing.solve(None), (None, None))
        self.assertIsNone(drawing.verify(None).check())
        regions = drawing.profiles()
        self.assertEqual([(sorted(r.outer), r.holes, r.area) for r in regions], [([0, 1, 2, 3], [], 2.0)])

    def test_missing_distance(self):
        self.refused(lambda s, d, p: d.constraints.pop(), "without")

    def test_doubled_distance(self):
        self.refused(lambda s, d, p: d.add_constraint(d.constraints[0]), "two distances")

    def test_wrong_target(self):
        self.refused(lambda s, d, p: setattr(d.constraints[0], "value", 1.001), "does not match")

    def test_a_recorded_sketch_is_accepted_and_a_changed_one_is_not(self):
        sketch = gen("rt.sketch")

        def turn(s, d, p):
            d.add_constraint(s.new_horizontal(d.curves[0]))

        sketch.RECORDED[:] = [square(turn).data()]
        self.addCleanup(sketch.RECORDED.clear)
        self.assertEqual(square(turn).solve(None), (None, None))
        self.refused(lambda s, d, p: d.add_constraint(s.new_horizontal(d.curves[1])), "distance that does not")

    def test_coincident_points(self):
        def collapse(s, d, p):
            p[1].x = p[0].x
            d.constraints[2].value = p[0].x

        self.refused(collapse, "closer")

    def test_crossing_curves(self):
        def bow(s, d, p):
            d.curves[1].end, d.curves[3].start = p[3], p[2]

        self.refused(bow, "cross")


if __name__ == "__main__":
    unittest.main()
