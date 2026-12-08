import dataclasses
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


class _Sel:
    """A selection input: `entity` is the one selected entity, None for an empty input."""

    def __init__(self, input_id, entity=None):
        self.id = input_id
        self.entity = entity
        self.selectionCount = 0 if entity is None else 1
        self.hasFocus = False

    def selection(self, i):
        return types.SimpleNamespace(entity=self.entity)


class _Recorder:
    """Records the add* calls of CommandInputs."""

    def __init__(self):
        self.calls = []
        self.items = []
        self.selections = {}

    def addSelectionInput(self, input_id, label, prompt):
        self.calls.append(("selection", input_id, label))
        sel = mock.MagicMock()
        self.selections[input_id] = sel
        return sel

    def addDropDownCommandInput(self, input_id, label, style):
        self.calls.append(("drop", input_id, label))
        drop = types.SimpleNamespace(listItems=types.SimpleNamespace(add=lambda n, s: self.items.append((n, s))))
        return drop

    def addValueInput(self, input_id, label, units, value):
        self.calls.append(("value", input_id, label))

    def addBoolValueInput(self, input_id, label, checkbox, resource, value):
        self.calls.append(("bool", input_id, label))
        self.sliding_default = value

    def addTextBoxCommandInput(self, input_id, label, text, rows, read_only):
        self.calls.append(("text", input_id, text))


class DialogTest(unittest.TestCase):
    """The dialog's inputs and read_params, with adsk mocked."""

    def _dialog(self):
        adsk = mock.MagicMock()
        adsk.core.ValueCommandInput.cast = lambda x: x
        adsk.core.DropDownCommandInput.cast = lambda x: x
        adsk.core.BoolValueCommandInput.cast = lambda x: x
        adsk.core.SelectionCommandInput.cast = lambda x: x
        fakes = {"adsk": adsk, "adsk.core": adsk.core, "adsk.fusion": adsk.fusion}
        with mock.patch.dict(sys.modules, fakes), mock.patch.object(sys, "path", [_ADDINS] + sys.path):
            return importlib.import_module("Cube puzzle.commands.cubepuzzle.dialog")

    def _inputs(self, core="Sphere (K)", **overrides):
        from gen.inputs import INPUT_SPECS

        # Fusion hands back centimeters for lengths.
        items = {s.id: _Input(s.id, overrides.get(s.id, s.default) / 10.0) for s in INPUT_SPECS}
        items["core"] = _Drop(core)
        items["sliding_joints"] = _Input("sliding_joints", overrides.get("sliding_joints", False))
        items["placement_origin"] = _Sel("placement_origin")
        items["placement_axis"] = _Sel("placement_axis")
        return types.SimpleNamespace(itemById=lambda i: items.get(i)), items

    def test_support_inputs_follow_gallery_inputs(self):
        dialog = self._dialog()
        rec = _Recorder()
        dialog.add_inputs(rec, "Build: 0123456789ab")
        self.assertEqual([c[2] for c in rec.calls], [
            "Origin point", "Axis direction", "Core", "Sliding joints", "Radial clearance", "Side clearance",
            "Face round", "Inner round",
            "Center inner round", "Center radial gap", "Center axial gap", "Tile bead", "Support layer height",
            "Support side gap", "", "Build: 0123456789ab",
        ])
        self.assertEqual(rec.items, [("Sphere (K)", True), ("Spider (S)", False)])
        self.assertFalse(rec.sliding_default)
        self.assertEqual([c[1] for c in rec.calls[:2]], list(dialog.PLACEMENT_IDS))
        # Both selections are optional and take at most one entity; the origin has the focus first.
        for sel in rec.selections.values():
            sel.setSelectionLimits.assert_called_once_with(0, 1)
        self.assertIs(rec.selections[dialog.ORIGIN_ID].hasFocus, True)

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

    def test_trial_defaults_to_sliding_but_stock_is_available(self):
        dialog = self._dialog()
        rec = _Recorder()
        with mock.patch.object(dialog.config, "IS_KIT_TRIAL", True):
            dialog.add_inputs(rec, "Build: 0123456789ab")
            self.assertTrue(rec.sliding_default)
            sliding, err = dialog.read_params(self._inputs(core="Spider (S)", sliding_joints=True)[0])
            self.assertEqual(err, "")
            self.assertTrue(sliding.sliding_joints)
            stock, err = dialog.read_params(self._inputs(side_clearance=0.5)[0])
            self.assertEqual(err, "")
            self.assertFalse(stock.sliding_joints)
            _, err = dialog.read_params(self._inputs(sliding_joints=True, side_clearance=0.5)[0])
            self.assertIn("Turn off Sliding joints", err)

    def test_support_values_and_validation(self):
        dialog = self._dialog()
        p, err = dialog.read_params(self._inputs(support_layer_height=0.1, support_side_gap=0.8)[0])
        self.assertEqual(err, "")
        self.assertEqual((p.support_layer_height, p.support_side_gap), (0.1, 0.8))
        for field, label, limit, pocket in (("support_layer_height", "Support layer height", 1.95, 2.05),
                                            ("support_side_gap", "Support side gap", 5.65, 5.7)):
            _, err = dialog.read_params(self._inputs(**{field: limit})[0])
            self.assertEqual(err, "")
            for value in (0, -0.1, limit + 0.001, pocket - 1e-9, pocket, float("nan"), float("inf")):
                with self.subTest(field=field, value=value):
                    inputs, _ = self._inputs(**{field: value})
                    p, err = dialog.read_params(inputs)
                    self.assertIsNone(p)
                    self.assertEqual(err, f"{label} must be greater than 0 and at most {limit:g} mm")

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

    def test_placement_is_read_into_params(self):
        dialog = self._dialog()
        inputs, items = self._inputs()
        items["placement_origin"] = _Sel("placement_origin", "point")
        items["placement_axis"] = _Sel("placement_axis", "axis")
        with mock.patch.object(dialog, "origin_from_entity", lambda e: (10.0, 20.0, 30.0)), \
                mock.patch.object(dialog, "axis_from_entity", lambda e: (1.0, 0.0, 0.0)):
            p, err = dialog.read_params(inputs)
        self.assertEqual(err, "")
        from gen.params import placement_frame
        self.assertEqual(p.placement, placement_frame((10.0, 20.0, 30.0), (1.0, 0.0, 0.0)))
        self.assertEqual(dataclasses.replace(p, placement=None), default_params())

    def test_origin_only_and_axis_only(self):
        from gen.params import placement_frame
        dialog = self._dialog()
        inputs, items = self._inputs()
        items["placement_origin"] = _Sel("placement_origin", "point")
        with mock.patch.object(dialog, "origin_from_entity", lambda e: (0.0, 0.0, 48.0)):
            self.assertEqual(dialog.read_params(inputs)[0].placement, placement_frame((0.0, 0.0, 48.0), None))
        inputs, items = self._inputs()
        items["placement_axis"] = _Sel("placement_axis", "axis")
        with mock.patch.object(dialog, "axis_from_entity", lambda e: (0.0, -1.0, 0.0)):
            self.assertEqual(dialog.read_params(inputs)[0].placement, placement_frame(None, (0.0, -1.0, 0.0)))

    def test_placement_messages(self):
        dialog = self._dialog()
        inputs, items = self._inputs()
        items["placement_axis"] = _Sel("placement_axis", "axis")
        with mock.patch.object(dialog, "axis_from_entity", lambda e: (0.0, 0.0, 0.0)):
            self.assertEqual(dialog.read_params(inputs), (None, "placement axis must be a nonzero direction"))
        with mock.patch.object(dialog, "axis_from_entity",
                               side_effect=ValueError("axis direction: the selected face is not planar")):
            self.assertEqual(dialog.read_params(inputs), (None, "axis direction: the selected face is not planar"))

    def test_no_core_chosen(self):
        dialog = self._dialog()
        self.assertEqual(dialog.read_params(self._inputs(core="")[0]), (None, "Core: choose a core"))


class PlacementFocusTest(unittest.TestCase):
    """The placement selections hand the focus on, in dialog order, with adsk mocked."""

    def _dialog(self):
        adsk = mock.MagicMock()
        adsk.core.SelectionCommandInput.cast = lambda x: x
        fakes = {"adsk": adsk, "adsk.core": adsk.core, "adsk.fusion": adsk.fusion}
        with mock.patch.dict(sys.modules, fakes), mock.patch.object(sys, "path", [_ADDINS] + sys.path):
            return importlib.import_module("Cube puzzle.commands.cubepuzzle.dialog")

    def _inputs(self, dialog, picked=(None, None)):
        sels = {i: _Sel(i, e) for i, e in zip(dialog.PLACEMENT_IDS, picked)}
        return sels, types.SimpleNamespace(itemById=lambda i: sels.get(i))

    def test_origin_selected_moves_focus_to_axis(self):
        dialog = self._dialog()
        sels, inputs = self._inputs(dialog, ("point", None))
        dialog.advance_placement_focus(inputs, sels[dialog.ORIGIN_ID])
        self.assertTrue(sels[dialog.AXIS_ID].hasFocus)
        self.assertFalse(sels[dialog.ORIGIN_ID].hasFocus)

    def test_cleared_origin_keeps_focus(self):
        dialog = self._dialog()
        sels, inputs = self._inputs(dialog)
        dialog.advance_placement_focus(inputs, sels[dialog.ORIGIN_ID])
        self.assertFalse(sels[dialog.AXIS_ID].hasFocus)

    def test_last_selection_moves_nothing(self):
        dialog = self._dialog()
        sels, inputs = self._inputs(dialog, ("point", "axis"))
        dialog.advance_placement_focus(inputs, sels[dialog.AXIS_ID])
        self.assertFalse(sels[dialog.ORIGIN_ID].hasFocus)
        self.assertFalse(sels[dialog.AXIS_ID].hasFocus)

    def test_other_input_moves_nothing(self):
        dialog = self._dialog()
        sels, inputs = self._inputs(dialog, ("point", "axis"))
        dialog.advance_placement_focus(inputs, _Input("face_round", 0.3))
        dialog.advance_placement_focus(inputs, None)
        self.assertFalse(any(s.hasFocus for s in sels.values()))

    def test_placement_ids_are_in_dialog_order(self):
        dialog = self._dialog()
        self.assertEqual(dialog.PLACEMENT_IDS, (dialog.ORIGIN_ID, dialog.AXIS_ID))


if __name__ == "__main__":
    unittest.main()
