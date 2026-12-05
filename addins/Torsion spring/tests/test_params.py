import importlib.util
import math
from pathlib import Path
import sys
import unittest
from dataclasses import replace

path = Path(__file__).resolve().parents[1] / "lib" / "gen" / "params.py"
spec = importlib.util.spec_from_file_location("spring_params", path)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
Params = module.Params


class ParamsTest(unittest.TestCase):
    def test_default_geometry(self):
        p = Params()
        p.validate()
        self.assertAlmostEqual(p.radius, 4.5)
        self.assertAlmostEqual(p.pitch, 1.001)
        self.assertAlmostEqual(p.turns, 6 + 1 / 12)

    def test_boundaries(self):
        for p in (Params(wire_diameter=0.01, outer_diameter=0.04, body_turns=1, leg_angle_degrees=0),
                  Params(wire_diameter=3, outer_diameter=100, body_turns=10, leg_angle_degrees=180),
                  Params(wire_diameter=0.1, outer_diameter=math.nextafter(12.0, math.inf))):
            with self.subTest(p=p):
                p.validate()

    def test_rejections(self):
        for change in ({"wire_diameter": 0}, {"wire_diameter": math.nan}, {"outer_diameter": 101},
                       {"outer_diameter": 3.9}, {"outer_diameter": 121}, {"body_turns": 1.5},
                       {"body_turns": 11}, {"lower_leg_length": 0}, {"upper_leg_length": math.inf},
                       {"leg_angle_degrees": -1}, {"leg_angle_degrees": 181}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(Params(), **change).validate()
