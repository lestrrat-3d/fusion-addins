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

    def test_stub_build_stops(self):
        with _glue() as (_, build), self.assertRaisesRegex(RuntimeError, "^cubepuzzle: not built yet$"):
            build.build_cube(object(), default_params(), FakeLog())


if __name__ == "__main__":
    unittest.main()
