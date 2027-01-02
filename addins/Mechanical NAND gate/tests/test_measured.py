# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""The tests of an add-in that is judged against decad's measures: the plan equals the recorded builds, every sketch
is fully constrained, and the checks notice a body that differs from decad's."""

import math
import sys
import types
import unittest

from load import gen, plan_for, records, validate_cases
from standins import NAME, PLANES, Component, freedom, load_build

PLAN_LIMIT = 1e-9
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
