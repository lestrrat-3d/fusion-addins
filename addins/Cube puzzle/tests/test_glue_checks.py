"""The build checks against fake bodies: each failed volume, box and probe check logs its FAIL line and counts in the
summary; passing checks log nothing."""

import types
import unittest

import _glue
from gen import bodies, expected
from gen.params import default_params
from gen.validate import derive


class FakeLog:
    enabled = True

    def __init__(self):
        self.records = []

    def write(self, event, fields):
        self.records.append((event, dict(fields)))


class ChecksTest(unittest.TestCase):
    def setUp(self):
        self.checks = _glue.load("checks")
        p = default_params()
        self.table = expected.part_table(p, derive(p))
        self.ctx = types.SimpleNamespace(p=p, dm=derive(p), log=FakeLog(), raw=[],
                                         top=types.SimpleNamespace(name="Cube puzzle"))
        f = self.checks.fusion
        f.count_bodies = lambda c: bodies.expected_body_count(0)
        found = [bodies.Found(name, tuple(names), ()) for name, names in bodies.expected_bodies(0).items()]
        f.component_tree = lambda c: (0, found)

    def run_checks(self, volume_off=0.0, box_off=0.0, flip=None):
        exp = self.table["Corner 1"]
        f = self.checks.fusion
        f.body_report = lambda b: (True, exp.volume.value + volume_off, tuple(v + box_off for v in exp.box))
        f.inside = lambda b, pt: next(("inside" if w else "outside") if what != flip else ("outside" if w else "inside")
                                      for what, q, w in exp.probes if q == pt)
        self.checks.run_all(self.ctx, [("Corner 1", object())], 1.0)
        return [r for r in self.ctx.log.records if r[1].get("result") == "FAIL"], self.ctx.log.records[-1][1]

    def test_all_pass(self):
        fails, summary = self.run_checks()
        self.assertEqual(fails, [])
        self.assertEqual(summary["fail"], 0)

    def test_volume_box_and_probe_failures(self):
        flip = self.table["Corner 1"].probes[0][0]
        fails, summary = self.run_checks(volume_off=1.0, box_off=0.1, flip=flip)
        self.assertEqual([r[0] for r in fails], ["body", "bounds", "probes", "probe"])
        self.assertEqual(fails[0][1]["name"], "Corner 1")
        self.assertIn(flip, fails[3][1]["detail"])
        self.assertEqual(summary["fail"], 3)

    def test_volume_within_tolerance_passes(self):
        tol = self.table["Corner 1"].volume.tol
        fails, _ = self.run_checks(volume_off=tol * 0.9)
        self.assertEqual(fails, [])

    def test_count_line(self):
        self.checks.fusion.count_bodies = lambda c: 5
        fails, summary = self.run_checks()
        self.assertEqual(fails, [("count", {"bodies": 5, "expected": 106, "result": "FAIL"})])
        self.assertEqual(summary["fail"], 1)


if __name__ == "__main__":
    unittest.main()
