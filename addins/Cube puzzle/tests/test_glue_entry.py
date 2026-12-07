"""The execute handler with adsk mocked: a failed build sets the failure message and logs one `error` line."""

import contextlib
import importlib
import sys
import types
import unittest
from unittest import mock

import _support  # noqa: F401
from gen.params import default_params

_ADDINS = _support.ADDINS
_PKG = "Cube puzzle.commands.cubepuzzle"


class FakeLog:
    enabled = True

    def __init__(self):
        self.records = []

    def write(self, event, fields):
        self.records.append((event, dict(fields)))


@contextlib.contextmanager
def _glue():
    """adsk mocked and the glue importable for the whole block, so a lazy import inside a handler works."""
    adsk = mock.MagicMock()
    fakes = {"adsk": adsk, "adsk.core": adsk.core, "adsk.fusion": adsk.fusion}
    with mock.patch.dict(sys.modules, fakes), mock.patch.object(sys, "path", [_ADDINS] + sys.path):
        for name in list(sys.modules):
            if name.startswith(_PKG):
                sys.modules.pop(name)
        yield importlib.import_module(f"{_PKG}.entry"), importlib.import_module(f"{_PKG}.build")


class EntryTest(unittest.TestCase):
    def test_failed_build_logs_error(self):
        log = FakeLog()
        args = types.SimpleNamespace(command=mock.MagicMock(), executeFailed=False, executeFailedMessage="")
        with _glue() as (entry, build):
            entry._log = log
            entry.futil = mock.MagicMock()
            with mock.patch.object(entry.dialog, "read_params", return_value=(default_params(), "")), \
                    mock.patch.object(build, "build_cube", side_effect=RuntimeError("cubepuzzle: not built yet")):
                entry.command_execute(args)
        self.assertTrue(args.executeFailed)
        self.assertEqual(args.executeFailedMessage, "cubepuzzle: not built yet")
        self.assertEqual(log.records, [("error", {"message": "cubepuzzle: not built yet"})])

    def test_input_changed_hands_the_placement_focus_on(self):
        args = types.SimpleNamespace(inputs=mock.MagicMock(), input=mock.MagicMock())
        with _glue() as (entry, _):
            with mock.patch.object(entry.dialog, "advance_placement_focus") as focus, \
                    mock.patch.object(entry.dialog, "read_params", return_value=(default_params(), "")), \
                    mock.patch.object(entry.dialog, "show_status"):
                entry.command_input_changed(args)
        focus.assert_called_once_with(args.inputs, args.input)

    def test_kit_trial_refuses_a_saved_or_nonblank_document(self):
        with _glue() as (entry, build):
            document = mock.Mock()
            entry.app.activeDocument = document
            design = entry.adsk.fusion.Design.cast.return_value
            design.parentDocument = document
            design.designType = entry.adsk.fusion.DesignTypes.ParametricDesignType
            design.rootComponent.bRepBodies.count = 0
            design.rootComponent.occurrences.count = 0
            design.rootComponent.sketches.count = 0
            with (mock.patch.object(entry.config, "IS_KIT_TRIAL", True),
                  mock.patch.object(entry.dialog, "read_params", return_value=(default_params(), "")),
                  mock.patch.object(build, "build_cube") as build_cube):
                for saved, history in ((True, 0), (False, 1), (False, 0)):
                    with self.subTest(saved=saved, history=history):
                        document.isSaved = saved
                        design.timeline.count = history
                        args = types.SimpleNamespace(command=mock.Mock(), executeFailed=False, executeFailedMessage="")
                        entry.command_execute(args)
                        self.assertEqual(args.executeFailed, bool(saved or history))
                build_cube.assert_called_once()


if __name__ == "__main__":
    unittest.main()
