import importlib.util
import math
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


def load_build():
    modules = {name: types.ModuleType(name) for name in
               ("adsk", "adsk.core", "adsk.fusion", "springtest", "springtest.commands",
                "springtest.commands.torsionspring", "springtest.lib", "springtest.lib.addinkit")}
    modules["adsk"].core = modules["adsk.core"]
    modules["adsk"].fusion = modules["adsk.fusion"]
    path = Path(__file__).resolve().parents[1] / "commands" / "torsionspring" / "build.py"
    spec = importlib.util.spec_from_file_location("springtest.commands.torsionspring.build", path)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module


class Vector:
    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z

    def scaleBy(self, scale):
        self.x *= scale
        self.y *= scale
        self.z *= scale

    def normalize(self):
        length = math.sqrt(self.x ** 2 + self.y ** 2 + self.z ** 2)
        if not length:
            return False
        self.scaleBy(1 / length)
        return True


class Evaluator:
    def getParameterExtents(self):
        return True, 0, 1

    def getPointAtParameter(self, parameter):
        return True, Vector(1, 0, 1 - parameter)

    def getFirstDerivative(self, parameter):
        return True, Vector(0, 2, -1)


class BuildMathTest(unittest.TestCase):
    def test_reversed_edge_is_read_from_low_to_high_z(self):
        build = load_build()
        start, end, first, last = build.sample(types.SimpleNamespace(evaluator=Evaluator()))
        self.assertEqual((start.z, end.z), (0, 1))
        self.assertLess(first.y, 0)
        self.assertGreater(first.z, 0)
        self.assertAlmostEqual(first.y, last.y)
        self.assertAlmostEqual(math.hypot(first.y, first.z), 1)

    def test_missing_parameter_range_reports_step(self):
        build = load_build()
        evaluator = types.SimpleNamespace(getParameterExtents=lambda: (False, 0, 0))
        with self.assertRaisesRegex(RuntimeError, "read helix parameter range"):
            build.sample(types.SimpleNamespace(evaluator=evaluator))
