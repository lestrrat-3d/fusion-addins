# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""Loads the add-in's pure half as a package, without Fusion and without putting lib/ on sys.path."""

import importlib
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "addin_under_test"


def package(name, path):
    module = types.ModuleType(name)
    module.__path__ = [str(path)]
    sys.modules[name] = module
    return module


def gen(name="entry"):
    if NAME not in sys.modules:
        package(NAME, ROOT)
    return importlib.import_module("%s.lib.gen.%s" % (NAME, name))


_planned = {}


def plan_for(values):
    """entry.plan(values), made once: a large model takes many seconds to plan. Do not change what it returns."""
    key = tuple(sorted(values.items()))
    if key not in _planned:
        _planned[key] = gen().plan(values)
    return _planned[key]


def records():
    return [json.loads(p.read_text()) for p in sorted((ROOT / "tests" / "records").glob("size*.json"))]


def validate_cases():
    return json.loads((ROOT / "tests" / "records" / "validate.json").read_text())
