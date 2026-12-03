import math
import unittest

import _support  # noqa: F401
from gen import curves, fasteners
from gen.params import default_params
from gen.validate import derive


class FastenersTest(unittest.TestCase):
    def test_m2_numbers(self):
        self.assertAlmostEqual(fasteners.HOLE_RADIUS, 1.3)
        self.assertAlmostEqual(fasteners.HEAD_POCKET_RADIUS, 2.2)
        self.assertAlmostEqual(fasteners.NUT_CAVITY_HEIGHT, 2.0)
        self.assertAlmostEqual(fasteners.NUT_CAVITY_RADIUS, 4 / math.sqrt(3) + 0.2)

    def test_rounded_hole_meridian(self):
        site = derive(default_params()).center_sites[0]
        pts = fasteners.rounded_hole_meridian(site)
        self.assertEqual(pts[0], (-1.0, 0.0))
        self.assertEqual(pts[-1], (site.tip() + 1.0, 0.0))
        self.assertEqual(len(pts), 2 + 9 + 1)
        self.assertTrue(curves.loop_is_closed(fasteners.meridian_loop(pts)))

    def test_keyhole(self):
        loop = fasteners.keyhole_loop()
        self.assertTrue(curves.loop_is_closed(loop))
        flat = fasteners.NUT_CAVITY_RADIUS * math.sqrt(3) / 2
        self.assertEqual(loop[0].start, (17.0, -flat))
        self.assertEqual(loop[2].end, (-fasteners.NUT_CAVITY_RADIUS, 0.0))

    def test_sites_validate(self):
        dm = derive(default_params())
        for s in dm.center_sites + dm.joint_sites:
            self.assertEqual(s.validate(), "")


if __name__ == "__main__":
    unittest.main()
