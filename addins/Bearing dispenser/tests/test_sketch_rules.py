# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""The no-solver rule refuses every sketch it has no proof for."""

import math
import unittest

from load import gen, records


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


def slot(change=None, ends=((3.0, 1.0), (1.0, 1.0))):
    """A slot of two lines and two half-round ends. Each arc leaves one coordinate of its far end to its own rule."""
    sketch = gen("rt.sketch")
    drawing = sketch.Sketch(sketch.Plane(gen("rt.r3").Frame()))

    def point(x, y, kinds="hv"):
        made = drawing.create_point(x, y)
        for kind, value in zip("hv", (x, y)):
            if kind in kinds:
                drawing.add_constraint(sketch.Distance(kind, drawing.origin(), made, value))
        return made

    right, left = ends
    a = point(left[0], left[1] - 1)
    b = point(right[0], right[1] - 1)
    c = point(right[0], right[1] + 1, "h")
    d = point(left[0], left[1] + 1)
    drawing.create_line(a, b)
    drawing.create_arc(point(*right), b, c)
    drawing.create_line(c, d)
    drawing.constraints = [k for k in drawing.constraints if k.data()[:3] != ["v", 0, a.index]]
    drawing.create_arc(point(*left), d, a)
    if change:
        change(sketch, drawing, [a, b, c, d])
    return drawing


def rebuilt(data):
    """A recorded sketch of distances and arcs, made again from its numbers."""
    sketch = gen("rt.sketch")
    drawing = sketch.Sketch(sketch.Plane(gen("rt.r3").Frame()))
    for x, y in data["points"][1:]:
        drawing.create_point(x, y)
    at = drawing.points
    for kind, *row in data["curves"]:
        if kind == "arc":
            drawing.create_arc(*(at[i] for i in row))
        elif kind == "circle":
            drawing.create_circle(at[row[0]], row[1])
        else:
            drawing.create_line(at[row[0]], at[row[1]]).construction = row[2]
    drawing.add_constraint(*(sketch.new_radius(drawing.curves[c[1]], c[2]) if c[0] == "radius"
                             else sketch.Distance(c[0], at[c[1]], at[c[2]], c[3]) for c in data["constraints"]
                             if c[0] != "arc"))
    return drawing


class ArcRuleTest(unittest.TestCase):
    def setUp(self):
        recorded = gen("rt.sketch").RECORDED
        known = list(recorded)
        recorded.clear()
        self.addCleanup(recorded.extend, known)

    def refused(self, change, word, **how):
        _, error = slot(change, **how).solve(None)
        self.assertIsNotNone(error)
        self.assertIn(word, error.message)

    def test_accepts_a_slot(self):
        drawing = slot()
        self.assertEqual(drawing.solve(None), (None, None))
        region, = drawing.profiles()
        self.assertEqual((sorted(region.outer), region.holes), ([0, 1, 2, 3], []))
        self.assertAlmostEqual(region.area, 4 + math.pi)

    def test_every_recorded_sketch_it_covers(self):
        """The rule agrees with Go on each, without the record's help."""
        sketch = gen("rt.sketch")
        for record in records():
            for step, op in enumerate(record["ops"]):
                for data in [s["sketch"] for s in [op] + (op.get("sections") or []) if s.get("sketch")]:
                    if {c[0] for c in data["constraints"]} - {"h", "v", "arc", "radius"}:
                        continue
                    if any(c[0] in ("h", "v") and c[1] != 0
                           or c[0] == "radius" and data["curves"][c[1]][0] != "circle" for c in data["constraints"]):
                        continue  # nor does it cover a distance between two points, or the radius of an arc
                    if any(holes for _, holes in data["regions"]):
                        continue  # the rule refuses an outline inside another
                    with self.subTest(params=record["params"], step=step):
                        drawing = rebuilt(data)
                        self.assertEqual(drawing.problem(), "")
                        self.assertEqual(sorted(sketch.region_key(r.outer, r.holes) for r in drawing.profiles()),
                                         sorted(sketch.region_key(*r) for r in data["regions"]))

    def test_missing_distance(self):
        self.refused(lambda s, d, p: d.constraints.remove(next(c for c in d.constraints if c.data()[:3] == [
            "h", 0, p[2].index])), "without")

    def test_both_ends_held(self):
        self.refused(lambda s, d, p: d.add_constraint(s.new_vertical_distance(d.origin(), p[2], p[2].y)),
                     "an arc whose points all have both")

    def test_wrong_free_coordinate(self):
        def turn(s, d, p):
            next(c for c in d.constraints if c.data()[:3] == ["h", 0, p[2].index]).kind = "v"
            for c in d.constraints:
                if c.data()[:3] == ["v", 0, p[2].index]:
                    c.value = p[2].y

        self.refused(turn, "wrong direction")

    def test_either_distance_may_hold_an_arc_end(self):
        """At 45 degrees rounding picks the distance, so the picks differ between sizes. Nothing else may."""
        sketch = gen("rt.sketch")
        data = {"points": [[0, 0]] * 4, "curves": [["arc", 3, 1, 2], ["line", 2, 1, False]], "regions": [[[0, 1], []]],
                "constraints": [["h", 0, 1, 1.0], ["v", 0, 1, 2.0], ["h", 0, 2, 3.0], ["h", 0, 3, 1.0],
                                ["v", 0, 3, 1.0], ["arc"]]}

        def changed(row, kind):
            rows = [list(c) for c in data["constraints"]]
            rows[row][0] = kind
            return sketch.structure(dict(data, constraints=rows))

        self.assertEqual(changed(2, "v"), sketch.structure(data))
        for row, kind in ((0, "v"), (1, "h"), (3, "v"), (2, "distance")):
            with self.subTest(row=row, kind=kind):
                self.assertNotEqual(changed(row, kind), sketch.structure(data))

    def test_uneven_arc(self):
        self.refused(lambda s, d, p: setattr(p[2], "y", p[2].y + 1e-6), "does not match")

    def test_arc_without_its_rule(self):
        self.refused(lambda s, d, p: d.constraints.remove(next(c for c in d.constraints if c.data() == ["arc"])),
                     "without its own rule")

    def test_ring_of_arcs(self):
        sketch = gen("rt.sketch")
        drawing = sketch.Sketch(sketch.Plane(gen("rt.r3").Frame()))
        ends = [drawing.create_point(x, 0.0) for x in (1.0, 3.0)]
        centre = drawing.create_point(2.0, 0.0)
        for p in ends:
            drawing.add_constraint(sketch.new_vertical_distance(drawing.origin(), p, 0.0))
        drawing.add_constraint(sketch.new_horizontal_distance(drawing.origin(), centre, 2.0),
                               sketch.new_vertical_distance(drawing.origin(), centre, 0.0))
        drawing.create_arc(centre, ends[0], ends[1])
        drawing.create_arc(centre, ends[1], ends[0])
        self.assertIn("to start from", drawing.problem())

    def test_arcs_that_cross(self):
        # Ends 1.5 apart: each round reaches past the other.
        self.refused(None, "cross", ends=((1.0, 1.0), (2.5, 1.0)))

    def bitten(self, x):
        """A square's corner rounded by an arc, and a line up from the arc's start (5, 4) to (x, 4.5)."""
        sketch = gen("rt.sketch")
        drawing = sketch.Sketch(sketch.Plane(gen("rt.r3").Frame()))

        def point(x, y, kinds="hv"):
            made = drawing.create_point(x, y)
            for kind, value in zip("hv", (x, y)):
                if kind in kinds:
                    drawing.add_constraint(sketch.Distance(kind, drawing.origin(), made, value))
            return made

        corners = [point(5.0, 4.0), point(x, 4.5), point(6.0, 6.0), point(4.0, 6.0), point(4.0, 5.0, "h")]
        drawing.create_arc(point(4.0, 4.0), corners[0], corners[-1])
        for a, b in zip(corners, corners[1:]):
            drawing.create_line(a, b)
        return drawing.problem()

    def test_a_line_that_crosses_beside_a_shared_end(self):
        """It leaves the arc's start and crosses the arc again 4e-6 mm on. Straight up, it only touches the arc."""
        self.assertEqual(self.bitten(5.0), "")
        self.assertEqual(self.bitten(5.000001), "")
        self.assertIn("cross", self.bitten(4.999999))

    def test_two_outlines(self):
        def second(s, d, p):
            q = []
            for x, y in ((10.0, 1.0), (12.0, 1.0), (11.0, 2.0)):
                q.append(d.create_point(x, y))
                d.add_constraint(s.new_horizontal_distance(d.origin(), q[-1], x),
                                 s.new_vertical_distance(d.origin(), q[-1], y))
            for i in range(3):
                d.create_line(q[i], q[(i + 1) % 3])

        drawing = slot(second)
        self.assertEqual(drawing.solve(None), (None, None))
        one, other = drawing.profiles()
        self.assertEqual((sorted(one.outer), sorted(other.outer)), ([0, 1, 2, 3], [4, 5, 6]))
        self.assertEqual((one.holes, other.holes), ([], []))
        self.assertAlmostEqual(other.area, 1.0)
        self.assertEqual({id(c) for c in other.entities}, {id(c) for c in drawing.curves[4:]})

    @staticmethod
    def with_circle(x, y, radius, given=True):
        def add(s, d, p):
            centre = d.create_point(x, y)
            d.add_constraint(s.new_horizontal_distance(d.origin(), centre, x),
                             s.new_vertical_distance(d.origin(), centre, y))
            circle = d.create_circle(centre, radius)
            if given:
                d.add_constraint(s.new_radius(circle, given if given is not True else radius))
        return slot(add)

    def test_a_circle_beside_an_outline(self):
        drawing = self.with_circle(8.0, 1.0, 1.5)
        self.assertEqual(drawing.solve(None), (None, None))
        self.assertEqual([sorted(r.outer) for r in drawing.profiles()], [[0, 1, 2, 3], [4]])
        self.assertAlmostEqual(drawing.profiles()[1].area, 2.25 * math.pi)

    def test_circles_the_rule_refuses(self):
        for name, drawing, word in (
                ("no radius", self.with_circle(8.0, 1.0, 1.5, False), "without a radius"),
                ("another radius", self.with_circle(8.0, 1.0, 1.5, 1.6), "does not match"),
                ("across the outline", self.with_circle(5.0, 1.0, 1.5), "cross"),
                ("touching the round end", self.with_circle(5.5, 1.0, 1.5), "cross"),
                ("a hair from the round end", self.with_circle(5.5 + 5e-7, 1.0, 1.5), "closer")):
            with self.subTest(name):
                self.assertIn(word, drawing.problem())

    def test_an_outline_inside_another_is_refused(self):
        """The circle in the slot, in its round end beyond the chord, and round the whole slot."""
        for circle in ((2.0, 1.0, 0.5), (3.9, 1.0, 0.05), (2.0, 1.0, 9.0), (-5.0, 1.0, 12.0)):
            with self.subTest(circle):
                drawing = self.with_circle(*circle)
                self.assertEqual(drawing.problem(), "")
                with self.assertRaisesRegex(gen("rt").GoError, "inside another"):
                    drawing.profiles()


class OutlineTest(unittest.TestCase):
    """How near curves come, for each pair of kinds."""

    def near(self, *curves, shared=None):
        sketch = gen("rt.sketch")
        made = []
        for curve in curves:
            points = [sketch.Point(-1 if xy == shared else len(made) * 3 + i, *xy) for i, xy in enumerate(curve)]
            made.append((sketch.Line if len(points) == 2 else sketch.Arc)(len(made), *points))
        return gen("rt.outline").problem(made, 1e-6)

    def test_pairs(self):
        top = ((0.0, 0.0), (1.0, 0.0), (-1.0, 0.0))  # the upper half of a circle of radius 1
        for name, pair, want in (
                ("line through arc", (((0.0, 0.5), (0.0, 2.0)), top), "cross"),
                ("line under the arc's open side", (((-2.0, -0.5), (2.0, -0.5)), top), ""),
                ("line just over the arc", (((-2.0, 1.0 + 5e-7), (2.0, 1.0 + 5e-7)), top), "closer"),
                ("line clear over the arc", (((-2.0, 1.0 + 2e-6), (2.0, 1.0 + 2e-6)), top), ""),
                ("arc through arc", (((0.0, 1.0), (1.0, 1.0), (-1.0, 1.0)), ((0.0, 1.5), (0.0, 0.5), (0.0, 2.5))),
                 "cross"),
                ("arc just outside arc", (((0.0, 0.0), (1.0 + 5e-7, 0.0), (-1.0 - 5e-7, 0.0)), top), "closer"),
                ("arcs back to back", (((0.0, 2.0 + 5e-7), (-1.0, 2.0 + 5e-7), (1.0, 2.0 + 5e-7)), top), "closer"),
                ("arcs apart", (((0.0, 2.1), (-1.0, 2.1), (1.0, 2.1)), top), ""),
                ("lines that cross", (((0.0, 0.0), (1.0, 1.0)), ((0.0, 1.0), (1.0, 0.0))), "cross"),
                ("lines end to side", (((0.0, 0.0), (1.0, 0.0)), ((0.5, 5e-7), (0.5, 1.0))), "closer")):
            for order in (pair, pair[::-1]):
                with self.subTest(name):
                    found = self.near(*order)
                    self.assertIn(want, found) if want else self.assertEqual(found, "")

    def test_pairs_that_share_an_end(self):
        """A smooth join, the same join turned a little so that the curves cross again beside it, and turned back."""
        top, left = ((0.0, 0.0), (1.0, 0.0), (-1.0, 0.0)), ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0))
        for turn in (1e-9, 1e-7, 2e-6, 1e-4, 0.3):
            x, y = math.sin(turn), math.cos(turn)
            for name, other, want in (
                    ("line touches", ((1.0, 0.0), (1.0, 1.0)), ""),
                    ("line cuts", ((1.0, 0.0), (1.0 - x, y)), "cross"),
                    ("line leaves", ((1.0, 0.0), (1.0 + x, y)), ""),
                    ("line joins on", ((1.0, 0.0), (1.0, -1.0)), ""),
                    ("line joins on with a bend in", ((1.0, 0.0), (1.0 - x, -y)), ""),
                    ("line joins on with a bend out", ((1.0, 0.0), (1.0 + x, -y)), ""),
                    ("arc touches", ((3.0, 0.0), (3.0, 2.0), (1.0, 0.0)), ""),
                    ("arc cuts", ((1.0 + 2 * y, 2 * x), (1.0 + 2 * y, 2 * x + 2), (1.0, 0.0)), "cross"),
                    ("arc leaves", ((1.0 + 2 * y, -2 * x), (1.0 + 2 * y, 2 - 2 * x), (1.0, 0.0)), "")):
                for first in (top, left):
                    for order in ((first, other), (other, first)):
                        with self.subTest(name, turn=turn):
                            found = self.near(*order, shared=(1.0, 0.0))
                            self.assertIn(want, found) if want else self.assertEqual(found, "")

    def test_one_arc_drawn_twice(self):
        whole = ((0.0, 0.0), (1.0, 0.0), (-1.0, 0.0))
        self.assertIn("cross", self.near(whole, whole, shared=(1.0, 0.0)))


if __name__ == "__main__":
    unittest.main()
