import importlib
import sys
import unittest
from unittest import mock

import _support  # noqa: F401

_ADDINS = _support.ADDINS
_MODULES = (
    "Cube puzzle.Cube puzzle",
    "Cube puzzle.commands.cubepuzzle.entry",
    "Cube puzzle.commands.cubepuzzle.dialog",
    "Cube puzzle.commands.cubepuzzle.build",
    "Cube puzzle.commands.cubepuzzle.checks",
    "Cube puzzle.commands.cubepuzzle.fusion",
    "Cube puzzle.commands.cubepuzzle.parts_core",
    "Cube puzzle.commands.cubepuzzle.parts_pieces",
    "Cube puzzle.commands.cubepuzzle.parts_stacks",
)


class GlueImportsTest(unittest.TestCase):
    """Imports the Fusion glue with adsk mocked out. Added modules leave sys.modules on cleanup."""

    def test_imports(self):
        adsk = mock.MagicMock()
        fakes = {"adsk": adsk, "adsk.core": adsk.core, "adsk.fusion": adsk.fusion}
        with mock.patch.dict(sys.modules, fakes), mock.patch.object(sys, "path", [_ADDINS] + sys.path):
            for name in _MODULES:
                with self.subTest(module=name):
                    importlib.import_module(name)


if __name__ == "__main__":
    unittest.main()
