"""Builds the cube in the active design. The Fusion builders land in the next tasks."""

from __future__ import annotations

import typing

import adsk.fusion

from ...lib.gen.params import Params


class Log(typing.Protocol):
    def write(self, event: str, fields: list[tuple[str, object]]) -> None: ...


def build_cube(design: adsk.fusion.Design, p: Params, log: Log) -> None:
    """Stops with an error until the builders exist."""
    raise RuntimeError("cubepuzzle: not built yet")
