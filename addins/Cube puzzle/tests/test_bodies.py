import dataclasses
import unittest

import _support  # noqa: F401
from gen import bodies, expected, probes
from gen.bodies import Found, check_tree
from gen.params import CORE_SPHERE, CORE_SPIDER, default_params
from gen.validate import derive


class BodiesTest(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(bodies.expected_body_count(CORE_SPHERE), 19)
        self.assertEqual(bodies.expected_body_count(CORE_SPIDER), 16)
        self.assertEqual(len(bodies.containers(CORE_SPHERE)), 10)
        self.assertEqual(len(bodies.containers(CORE_SPIDER)), 9)
        self.assertEqual(len(bodies.TILE_NAMES), 6)

    def test_container_order(self):
        self.assertEqual(bodies.containers(CORE_SPHERE), (
            "Corners", "Edges", "Centers", "Tiles", "Sleeves", "Core Halves", "Keys", "Bolts", "Nuts",
            "Pocket Supports"))
        self.assertEqual(bodies.containers(CORE_SPIDER)[5], "Core")

    def test_names_unique(self):
        for core in (CORE_SPHERE, CORE_SPIDER):
            names = [n for v in bodies.expected_bodies(core).values() for n in v]
            self.assertEqual(len(names), len(set(names)))
            p = dataclasses.replace(default_params(), core=core)
            self.assertEqual(set(expected.part_table(p, derive(p))), set(names))

    def _found(self, core):
        return [Found(c, tuple(n), ()) for c, n in bodies.expected_bodies(core).items()]

    def test_check_tree_passes(self):
        top, results = check_tree(CORE_SPHERE, self._found(CORE_SPHERE), 0)
        self.assertTrue(top.ok)
        self.assertTrue(all(r.ok for r in results))

    def test_check_tree_ignores_fusion_suffix(self):
        found = self._found(CORE_SPIDER)
        found[0] = Found("Corners (1)", found[0].bodies, ())
        top, results = check_tree(CORE_SPIDER, found, 0)
        self.assertTrue(top.ok and all(r.ok for r in results))

    def test_check_tree_reports(self):
        found = self._found(CORE_SPHERE)[:-1]
        found[0] = Found("Corners", ("Corner 2",), ("Extra",))
        top, results = check_tree(CORE_SPHERE, found, 2)
        self.assertEqual(top.detail, "2 bodies outside containers; missing container Pocket Supports")
        self.assertEqual(results[0].detail, "missing Corner 1; extra Corner 2; extra child Extra")
        self.assertEqual(results[-1].detail, "no component")


class ExpectedTest(unittest.TestCase):
    def test_pins(self):
        self.assertAlmostEqual(expected.CORNER_PIN.expect().tol, 0.522101)
        self.assertTrue(expected.at_defaults(default_params()))
        self.assertTrue(expected.at_defaults(dataclasses.replace(default_params(), support_layer_height=0.1,
                                                                 support_side_gap=0.8)))

    def test_boxes(self):
        p = default_params()
        self.assertEqual(expected.center_box(p)[5], -15.25)
        self.assertAlmostEqual(expected.tile_box(p)[0], -5.77)
        self.assertAlmostEqual(expected.key_box(0)[3], 7.5 + 2.6 / 2 ** 0.5 + 0.95)
        dm = derive(p)
        b = expected.bolt_box(dm.center_sites[0])
        self.assertEqual((b[2], b[5]), (-25.8, -25.8 + 20.0))
        n = expected.nut_box(dm.center_sites[0])
        self.assertAlmostEqual(n[2], -25.8 + 13.0)

    def test_probes_named(self):
        self.assertEqual(set(probes.core_probes(CORE_SPHERE)), {"Upper Half", "Lower Half", "Key 1"})
        self.assertEqual(set(probes.core_probes(CORE_SPIDER)), {"Spider"})


if __name__ == "__main__":
    unittest.main()
