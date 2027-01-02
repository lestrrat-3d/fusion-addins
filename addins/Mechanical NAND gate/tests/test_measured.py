# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""The tests of an add-in that is judged against decad's measures: the plan equals the recorded builds, every sketch
is fully constrained, and the checks notice a body that differs from decad's."""

import math
import random
import sys
import types
import unittest
import unittest.mock

from load import gen, plan_for, records, validate_cases
from standins import NAME, PLANES, Component, design, freedom, load_build

PLAN_LIMIT = 1e-9
SHORT_LINE = 0.03  # mm; a build with lines of 0.044 mm was taken
FIELDS = ("kind", "inputs", "output", "frame", "drawing", "sketch", "regions", "axis", "extent", "start", "up", "down",
          "taper", "size", "matrix")


class PlanTest(unittest.TestCase):
    def same(self, planned, recorded, where):
        if isinstance(recorded, dict):
            self.assertEqual(sorted(planned), sorted(recorded), where)
            for key in recorded:
                # A sketch's own regions are in Go's order in the record and sorted in the plan.
                theirs = sorted(recorded[key]) if key == "regions" and where.endswith(".sketch") else recorded[key]
                self.same(planned[key], theirs, "%s.%s" % (where, key))
        elif isinstance(recorded, list):
            self.assertEqual(len(planned), len(recorded), where)
            for i, (a, b) in enumerate(zip(planned, recorded)):
                self.same(a, b, "%s[%d]" % (where, i))
        elif isinstance(recorded, str):
            self.assertEqual(planned, recorded, where)
        else:
            self.assertAlmostEqual(planned, recorded, delta=PLAN_LIMIT, msg=where)

    def test_plan_matches_every_record(self):
        self.assertTrue(records())
        for record in records():
            with self.subTest(build=record["params"]):
                plan, expected = plan_for(record["params"])
                self.assertEqual(len(plan["ops"]), len(record["ops"]))
                for i, (planned, recorded) in enumerate(zip(plan["ops"], record["ops"])):
                    # A chamfer's edges are found in Fusion, by the rule the step names.
                    keys = [k for k in FIELDS if k in planned and k in recorded]
                    self.same({k: planned[k] for k in keys}, {k: recorded[k] for k in keys}, "op %d" % i)
                    self.assertEqual(planned["measured"], recorded["result"])
                self.assertEqual(plan["bodies"], record["bodies"])
                self.assertEqual(len(expected), len(record["bodies"]))

    def test_input_check_matches_the_model(self):
        for case in validate_cases():
            with self.subTest(case=case["values"]):
                self.assertEqual(gen().validate(case["values"]), case["error"])


class SketchConstraintTest(unittest.TestCase):
    """Every sketch of every build, from the constraints the Fusion half adds: nothing free, nothing spare."""

    def setUp(self):
        self.build = load_build([])
        self.constrain = sys.modules[NAME + ".commands.constrain"]

    def check_all(self, plan):
        report, count = self.constrain.Report(), 0
        for step, op in enumerate(plan["ops"]):
            for section in op.get("sections") or ([op] if "sketch" in op else []):
                drawing = self.build.draw(Component([]), section, report)[0]
                self.assertEqual(freedom(drawing), (0, 0), "step %d, (free, spare)" % (step + 1))
                # Fusion refused to hold a point at the end of a line of 0.02 mm.
                points = section["sketch"]["points"]
                short = min((math.dist(points[c[1]], points[c[2]]) for c in section["sketch"]["curves"]
                             if c[0] == "line"), default=1.0)
                self.assertGreater(short, SHORT_LINE, "step %d at %s has a very short line" % (step + 1, op["at"]))
                self.assertEqual(drawing.sketchDimensions.repeated, [], "step %d" % (step + 1))
                count += 1
        self.assertEqual(report.problems, [])
        self.assertEqual((report.sketches, report.full), (count, count))
        self.assertTrue(count)

    def test_every_sketch_is_fully_constrained(self):
        for record in records():
            with self.subTest(build=record["params"]):
                self.check_all(plan_for(record["params"])[0])

    def test_whichever_way_the_sketch_axes_run(self):
        plan = plan_for(records()[0]["params"])[0]
        kept = dict(PLANES)
        self.addCleanup(PLANES.update, kept)
        for name, (u, v) in kept.items():
            PLANES[name] = (v, tuple(-c for c in u))
        self.check_all(plan)


def point(x, y, z):
    return types.SimpleNamespace(x=x / 10, y=y / 10, z=z / 10)


def body(volume, low=(0, 0, 0), high=(1, 1, 1)):
    """A Fusion body that only has a volume in mm3 and a box in mm."""
    properties = types.SimpleNamespace(volume=volume / 1000)
    return types.SimpleNamespace(getPhysicalProperties=lambda accuracy: properties, faces=types.SimpleNamespace(count=6),
                                 preciseBoundingBox=types.SimpleNamespace(minPoint=point(*low),
                                                                          maxPoint=point(*high)))


def measured(volume):
    return {"measured": {"volume": volume, "volume_bound": 0.0}}


class MeasureTest(unittest.TestCase):
    def setUp(self):
        self.build = load_build([])
        self.wanted = {"component": "part", "volume": 1.0, "volume_bound": 0.0, "min": [0, 0, 0], "max": [1, 1, 1],
                       "bounds_bound": 0.0}

    def test_accepts_the_measured_body(self):
        self.build.check(body(1.0), self.wanted)

    def test_refuses_another_volume_and_another_box(self):
        with self.assertRaisesRegex(self.build.BuildError, "volume"):
            self.build.check(body(1.1), self.wanted)
        with self.assertRaisesRegex(self.build.BuildError, "max corner"):
            self.build.check(body(1.0, high=(1, 1, 1.5)), self.wanted)

    def test_a_small_feature_lost_in_a_large_body_is_noticed(self):
        ops = [measured(10000.0)]
        op = dict(measured(10002.0), kind="union", inputs=[1], at="here")
        self.assertEqual(self.build.compare_step(1, op, ops, body(10002.0), 10000.0), [])
        found = self.build.compare_step(1, op, ops, body(10000.0), 10000.0)
        self.assertEqual(len(found), 1, found)
        self.assertIn("changed the volume", found[0])


class ShorterPlanTest(unittest.TestCase):
    """The plan in fewer features makes the recorded bodies at the recorded places."""

    def setUp(self):
        self.log = []
        self.build = load_build(self.log)

    def recorded_place(self, ops, number):
        """The body before its copies and moves, and the matrices of those, the first one first."""
        motions = []
        while ops[number - 1]["kind"] in ("copy", "transform"):
            motions.insert(0, ops[number - 1].get("matrix"))
            number = ops[number - 1]["inputs"][0]
        return number, [m for m in motions if m]

    @staticmethod
    def places(short, key):
        """The matrices that lead out from each place of a group."""
        if not key:
            return [[]]
        group = short["groups"][key]
        outer, = ShorterPlanTest.places(short, group["parent"])
        return [[matrix] + outer for matrix in group["places"]]

    def test_the_browser_shows_the_groups(self):
        """Every part is in the groups its record names, and each group is one occurrence with one check box."""
        for record in records():
            with self.subTest(build=record["params"]):
                plan, _ = plan_for(record["params"])
                made = design(self.log)
                drop = [{k: v for k, v in op.items() if k != "measured"} for op in plan["ops"]]
                with unittest.mock.patch.object(self.build, "chamfer", lambda component, body, op: body):
                    self.build.build(made, gen("rt.shorten").shorten(dict(plan, ops=drop)))
                found = []

                def walk(component, path):
                    for one in component.occurrences:
                        if one.component.bodies:
                            found.append((tuple(path), one.component.name))
                            self.assertFalse(one.component.occurrences)
                        else:
                            same = [o for o in component.occurrences if o.component is one.component]
                            number = " %d" % (same.index(one) + 1) if len(same) > 1 else ""
                            walk(one.component, path + [one.component.name + number])

                walk(made.rootComponent, [])
                self.assertEqual(sorted(found), sorted((tuple(e["group"]), e["part"]) for e in plan["bodies"]))

    def test_every_body_is_where_the_record_has_it(self):
        r3, shorten = gen("rt.r3"), gen("rt.shorten").shorten
        for record in records():
            with self.subTest(build=record["params"]):
                plan, _ = plan_for(record["params"])
                short = shorten(plan)
                self.assertEqual((len(short["ops"]), short["bodies"]), (len(plan["ops"]), plan["bodies"]))
                self.assertFalse([op for op in short["ops"] if op["kind"] in ("copy", "transform")])
                seen = {}
                for name, placed in short["placed"].items():
                    places = [(number, matrix, outer) for place in placed["places"]
                              for matrix in [place["matrix"]]
                              for number, outer in zip(place["bodies"], self.places(short, place["group"]))]
                    for number, matrix, outer in places:
                        seen[number] = name
                        source, motions = self.recorded_place(plan["ops"], number)
                        self.assertEqual(source, placed["source"])
                        for corner in ((0, 0, 0), (7, 0, 0), (0, 7, 0), (0, 0, 7)):
                            want = r3.Vec(*corner)
                            for m in motions:
                                want = r3.Transform(*(r3.Vec(*m[k]) for k in ("x", "y", "z", "t"))).apply(want)
                            got = r3.Transform(*(r3.Vec(*matrix[k]) for k in ("x", "y", "z", "t"))).apply(
                                r3.Vec(*corner))
                            for m in outer:
                                got = r3.Transform(*(r3.Vec(*m[k]) for k in ("x", "y", "z", "t"))).apply(got)
                            self.assertLess(got.sub(want).length(), PLAN_LIMIT)
                self.assertEqual(sorted(seen), sorted(entry["body"] for entry in plan["bodies"]))
                for entry in plan["bodies"]:
                    self.assertEqual(seen.get(entry["body"], entry["component"]), entry["component"])

    @staticmethod
    def moved(found):
        """The placed body's solid, where its occurrences put it."""
        solid = found.body.solid
        for occurrence in reversed(found.path):
            solid = gen("rt.checks").Moved(solid, occurrence.matrices[0])
        return solid

    def test_each_body_keeps_its_shape(self):
        """The stand-ins carry out the plan both ways. The solids agree at points round every sketch corner."""
        r3, shorten = gen("rt.r3"), gen("rt.shorten").shorten
        plan, _ = plan_for(records()[0]["params"])
        short, drop = shorten(plan), lambda op: {k: v for k, v in op.items() if k != "measured"}
        solids = {}
        for name, one in (("long", plan), ("short", short)):
            report = sys.modules[NAME + ".commands.constrain"].Report()
            # A chamfer needs edges that the stand-ins do not have: it passes its body on here.
            with unittest.mock.patch.object(self.build, "chamfer", lambda component, body, op: body):
                bodies = self.build.build(design(self.log), dict(one, ops=[drop(op) for op in one["ops"]]),
                                          report=report)
            self.assertEqual(report.problems, [], name)
            solids[name] = {}
            for entry in one["bodies"]:
                found = bodies[entry["body"]]
                solids[name][entry["body"]] = found.solid if name == "long" or not hasattr(found, "path") else (
                    self.moved(found))
        rng = random.Random(1)
        for number, recorded in ((e["body"], plan["ops"][e["body"] - 1]["measured"]) for e in plan["bodies"]):
            low, high = recorded["min"], recorded["max"]
            points = [r3.Vec(*(rng.uniform(a, b) for a, b in zip(low, high))) for _ in range(40)]
            self.assertEqual([solids["long"][number].inside(p) for p in points],
                             [solids["short"][number].inside(p) for p in points], "body %d" % number)

    def test_fewer_features(self):
        plan, _ = plan_for(records()[0]["params"])
        short = gen("rt.shorten").shorten(plan)
        left = [op["kind"] for op in short["ops"] if op["kind"] != "none"]
        self.assertLess(len(left), len(plan["ops"]))
        self.assertEqual(sum(len(place["bodies"]) for p in short["placed"].values() for place in p["places"]),
                         len(plan["bodies"]))


class PlacedBodyTest(unittest.TestCase):
    """A body at an occurrence is judged by the occurrence's own box, in the whole model's space."""

    def setUp(self):
        self.build = load_build([])
        self.wanted = {"component": "part", "volume": 1.0, "volume_bound": 0.0, "min": [9, 0, 0], "max": [10, 1, 1],
                       "bounds_bound": 0.0}

    def check(self, low, high):
        self.build.check(self.build.Placed(body(1.0), [body(1.0, low, high)]), self.wanted)

    def test_the_place_decides(self):
        self.check((9, 0, 0), (10, 1, 1))
        with self.assertRaisesRegex(self.build.BuildError, "min corner"):
            self.check((8, 0, 0), (10, 1, 1))

    def test_the_command_builds_the_shorter_plan(self):
        sys.modules.pop(NAME + ".commands.command", None)
        command = __import__(NAME + ".commands.command", fromlist=["command"])
        command.dialog = types.SimpleNamespace(read_values=lambda inputs: (records()[0]["params"], ""))
        command.app.activeProduct = object()
        plan, built = plan_for(records()[0]["params"])[0], []
        command.build = types.SimpleNamespace(BuildError=self.build.BuildError, check=None,
                                              build=lambda design, plan, *rest: built.append(plan) or {})
        self.assertEqual(command.run_build(None), [])
        self.assertEqual(built[0]["ops"], gen("rt.shorten").shorten(plan)["ops"])


class OwnerTest(unittest.TestCase):
    def test_a_copied_source_stays_in_its_own_component(self):
        build = load_build([])
        for record in records():
            with self.subTest(build=record["params"]):
                plan = plan_for(record["params"])[0]
                owner = build.owners(plan)
                for entry in plan["bodies"]:
                    self.assertEqual(owner[entry["body"]], entry["component"])


if __name__ == "__main__":
    unittest.main()
