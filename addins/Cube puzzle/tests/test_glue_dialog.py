import importlib
import sys
import types
import unittest
from unittest import mock

import _support  # noqa: F401
from gen.params import CORE_SPIDER, default_params

_ADDINS = _support.ADDINS


class _Input:
    def __init__(self, input_id, value=0.0, valid=True):
        self.id = input_id
        self.value = value
        self.isValidExpression = valid


class _Drop:
    def __init__(self, label):
        self.id = "core"
        self.selectedItem = types.SimpleNamespace(name=label) if label else None


class _Recorder:
    """Records the add* calls of CommandInputs."""

    def __init__(self):
        self.calls = []
        self.items = []

    def addDropDownCommandInput(self, input_id, label, style):
        self.calls.append(("drop", input_id, label))
        drop = types.SimpleNamespace(listItems=types.SimpleNamespace(add=lambda n, s: self.items.append((n, s))))
        return drop

    def addValueInput(self, input_id, label, units, value):
        self.calls.append(("value", input_id, label))

    def addTextBoxCommandInput(self, input_id, label, text, rows, read_only):
        self.calls.append(("text", input_id, text))


class DialogTest(unittest.TestCase):
    """The dialog's inputs and read_params, with adsk mocked."""

    def _dialog(self):
        adsk = mock.MagicMock()
        adsk.core.ValueCommandInput.cast = lambda x: x
        adsk.core.DropDownCommandInput.cast = lambda x: x
        fakes = {"adsk": adsk, "adsk.core": adsk.core, "adsk.fusion": adsk.fusion}
        with mock.patch.dict(sys.modules, fakes), mock.patch.object(sys, "path", [_ADDINS] + sys.path):
            return importlib.import_module("Cube puzzle.commands.cubepuzzle.dialog")

    def _inputs(self, core="Sphere (K)", **overrides):
        from gen.inputs import INPUT_SPECS

        # Fusion hands back centimeters for lengths.
        items = {s.id: _Input(s.id, overrides.get(s.id, s.default) / 10.0) for s in INPUT_SPECS}
        items["core"] = _Drop(core)
        return types.SimpleNamespace(itemById=lambda i: items.get(i)), items

    def test_inputs_in_gallery_order(self):
        dialog = self._dialog()
        rec = _Recorder()
        dialog.add_inputs(rec, "Build: 0123456789ab")
        self.assertEqual([c[2] for c in rec.calls], [
            "Core", "Radial clearance", "Side clearance", "Face round", "Inner round", "Center inner round",
            "Center radial gap", "Center axial gap", "Tile bead", "", "Build: 0123456789ab",
        ])
        self.assertEqual(rec.items, [("Sphere (K)", True), ("Spider (S)", False)])

    def test_defaults_give_default_params(self):
        dialog = self._dialog()
        p, err = dialog.read_params(self._inputs()[0])
        self.assertEqual(err, "")
        self.assertEqual(p, default_params())

    def test_spider(self):
        dialog = self._dialog()
        p, err = dialog.read_params(self._inputs("Spider (S)")[0])
        self.assertEqual(err, "")
        self.assertEqual(p.core, CORE_SPIDER)

    def test_gallery_messages(self):
        dialog = self._dialog()
        p, err = dialog.read_params(self._inputs(radial_clearance=0.7)[0])
        self.assertIsNone(p)
        self.assertEqual(err, "cubepuzzle: RadialClearance must be from 0.45 to 0.6 mm, got 0.7")
        # The edge of the JunctionMargin check (margin 0.15) passes.
        p, err = dialog.read_params(self._inputs(inner_round=5.0, side_clearance=0.6)[0])
        self.assertEqual(err, "")
        # A Derive message reaches the dialog whole, prefix kept.
        with mock.patch.object(dialog, "derive", side_effect=dialog.ValidationError("cubepuzzle: pocket margin must "
                                                                                     "be at least 0.5 mm, got 0.25")):
            p, err = dialog.read_params(self._inputs()[0])
        self.assertEqual((p, err), (None, "cubepuzzle: pocket margin must be at least 0.5 mm, got 0.25"))
        inputs, items = self._inputs()
        items["tile_bead"].isValidExpression = False
        self.assertEqual(dialog.read_params(inputs), (None, "Tile bead: invalid value"))

    def test_no_core_chosen(self):
        dialog = self._dialog()
        self.assertEqual(dialog.read_params(self._inputs(core="")[0]), (None, "Core: choose a core"))


if __name__ == "__main__":
    unittest.main()
