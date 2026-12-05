import importlib.util
import math
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


def load_dialog():
    root = Path(__file__).resolve().parents[1]
    names = ("adsk", "adsk.core", "dialogtest", "dialogtest.commands", "dialogtest.commands.torsionspring",
             "dialogtest.lib", "dialogtest.lib.gen")
    modules = {name: types.ModuleType(name) for name in names}
    modules["adsk"].core = modules["adsk.core"]
    for name in ("ValueCommandInput", "IntegerSpinnerCommandInput", "BoolValueCommandInput"):
        setattr(modules["adsk.core"], name, types.SimpleNamespace(cast=lambda value: value))
    spec = importlib.util.spec_from_file_location("dialogtest.lib.gen.params", root / "lib/gen/params.py")
    params = importlib.util.module_from_spec(spec)
    modules[spec.name] = params
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(params)
        spec = importlib.util.spec_from_file_location("dialogtest.commands.torsionspring.dialog",
                                                      root / "commands/torsionspring/dialog.py")
        dialog = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(dialog)
    return dialog


class Inputs:
    def __init__(self):
        self.values = {name: types.SimpleNamespace(value=value, isValidExpression=True) for name, value in
                       (("wire_diameter", 0.1), ("outer_diameter", 1.0), ("lower_leg_length", 2.8),
                        ("upper_leg_length", 2.8), ("leg_angle_degrees", math.radians(150)),
                        ("body_turns", 6), ("left_hand", True))}

    def itemById(self, name):
        return self.values[name]


class DialogTest(unittest.TestCase):
    def test_reads_fusion_units_and_default_parameters(self):
        params, error = load_dialog().read_params(Inputs())
        self.assertEqual(error, "")
        self.assertEqual(params.wire_diameter, 1)
        self.assertEqual(params.outer_diameter, 10)
        self.assertAlmostEqual(params.lower_leg_length, 28)
        self.assertAlmostEqual(params.leg_angle_degrees, 150)
        self.assertEqual(params.body_turns, 6)
        self.assertTrue(params.left_hand)

    def test_rejects_invalid_expression(self):
        inputs = Inputs()
        inputs.values["outer_diameter"].isValidExpression = False
        params, error = load_dialog().read_params(inputs)
        self.assertIsNone(params)
        self.assertIn("Outer diameter", error)
