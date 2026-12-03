"""The cube's bodies and containers, and the check that stands in for decad VerifyContainers.

Own copy of the body and container layout of decad-gallery models/cubepuzzle assembly.go (Build, Model.file). The
gallery's bodies have no names; the add-in names each one (docs/cubepuzzle/deviations.md in decad-converter).
"""

from __future__ import annotations

import dataclasses
import re

from .params import CORE_SPHERE
from .placement import CENTER_LABELS

TOP_NAME = "Cube puzzle"  # the add-in's top component; stands for the gallery document's root container

CORNERS = "Corners"
EDGES = "Edges"
CENTERS = "Centers"
TILES = "Tiles"
SLEEVES = "Sleeves"
CORE_HALVES = "Core Halves"  # K core
KEYS = "Keys"  # K core
CORE = "Core"  # S core
BOLTS = "Bolts"
NUTS = "Nuts"

UPPER_HALF = "Upper Half"
LOWER_HALF = "Lower Half"
SPIDER = "Spider"


def containers(core: int) -> tuple[str, ...]:
    """Container names in the gallery's filing order."""
    middle = (CORE_HALVES, KEYS) if core == CORE_SPHERE else (CORE,)
    return (CORNERS, EDGES, CENTERS, TILES, SLEEVES) + middle + (BOLTS, NUTS)


# Deviation: the gallery's bodies carry no names; Fusion shows every body by name, so each gets one below
# (docs/cubepuzzle/deviations.md in decad-converter).


def corner_name(i: int) -> str:
    return f"Corner {i + 1}"


def edge_name(i: int) -> str:
    return f"Edge {i + 1}"


def center_name(i: int) -> str:
    return f"Center {CENTER_LABELS[i]}"


def tile_name(i: int) -> str:
    """Tile i in placement order (corners, then edges, then centers, each piece's pockets in turn)."""
    return f"Tile {i + 1}"


def sleeve_name(i: int) -> str:
    return f"Sleeve {CENTER_LABELS[i]}"


def bolt_name(i: int) -> str:
    return f"Bolt {CENTER_LABELS[i]}"


def nut_name(i: int) -> str:
    return f"Nut {CENTER_LABELS[i]}"


def joint_bolt_name(i: int) -> str:
    return f"Joint Bolt {i + 1}"


def joint_nut_name(i: int) -> str:
    return f"Joint Nut {i + 1}"


def key_name(i: int) -> str:
    return f"Key {i + 1}"


CORNER_COUNT, EDGE_COUNT, CENTER_COUNT = 8, 12, 6
TILE_COUNT = CORNER_COUNT * 3 + EDGE_COUNT * 2 + CENTER_COUNT  # 54


def expected_bodies(core: int) -> dict[str, list[str]]:
    """Body names per container, in container order and build order."""
    out: dict[str, list[str]] = {c: [] for c in containers(core)}
    out[CORNERS] = [corner_name(i) for i in range(CORNER_COUNT)]
    out[EDGES] = [edge_name(i) for i in range(EDGE_COUNT)]
    out[CENTERS] = [center_name(i) for i in range(CENTER_COUNT)]
    out[TILES] = [tile_name(i) for i in range(TILE_COUNT)]
    out[SLEEVES] = [sleeve_name(i) for i in range(CENTER_COUNT)]
    out[BOLTS] = [bolt_name(i) for i in range(CENTER_COUNT)]
    out[NUTS] = [nut_name(i) for i in range(CENTER_COUNT)]
    if core == CORE_SPHERE:
        out[CORE_HALVES] = [UPPER_HALF, LOWER_HALF]
        out[KEYS] = [key_name(0), key_name(1)]
        out[BOLTS] += [joint_bolt_name(0), joint_bolt_name(1)]
        out[NUTS] += [joint_nut_name(0), joint_nut_name(1)]
    else:
        out[CORE] = [SPIDER]
    return out


def expected_body_count(core: int) -> int:
    """106 for the sphere core, 99 for the spider core [instructions.md "Assembly"]."""
    return sum(len(v) for v in expected_bodies(core).values())


def container_of(core: int) -> dict[str, str]:
    """Body name -> its container."""
    return {b: c for c, names in expected_bodies(core).items() for b in names}


_NUMBERED = re.compile(r" \(\d+\)$")


def base_name(name: str) -> str:
    """A component name without the ` (n)` that Fusion appends when another component already has the name."""
    return _NUMBERED.sub("", name)


@dataclasses.dataclass(frozen=True)
class Found:
    """One descendant component of the top component, as read from Fusion."""

    name: str
    bodies: tuple[str, ...]  # body names directly in that component
    children: tuple[str, ...]  # names of the components directly inside it


@dataclasses.dataclass(frozen=True)
class ContainerResult:
    name: str  # "" for the top component
    bodies: int
    expected: int
    ok: bool
    detail: str  # "" when ok


def _names(label: str, names: list[str]) -> str:
    shown = sorted(names)[:3]
    text = label + " " + ", ".join(shown)
    if len(names) > 3:
        text += f" +{len(names) - 3}"
    return text


def check_tree(core: int, found: list[Found], top_bodies: int) -> tuple[ContainerResult, list[ContainerResult]]:
    """The top-level result, then one result per container [VerifyContainers].

    Top: no body directly in the top component, and its children are exactly the container names, once each."""
    names = containers(core)
    found = [dataclasses.replace(f, name=base_name(f.name)) for f in found]
    have = [f.name for f in found]
    parts: list[str] = []
    if top_bodies > 0:
        parts.append(f"{top_bodies} bodies outside containers")
    missing = [n for n in names if n not in have]
    extra = [n for n in have if n not in names]
    duplicate = sorted({n for n in have if have.count(n) > 1})
    if missing:
        parts.append(_names("missing container", missing))
    if extra:
        parts.append(_names("extra container", extra))
    if duplicate:
        parts.append(_names("duplicate container", duplicate))
    top = ContainerResult("", top_bodies, 0, not parts, "; ".join(parts))

    want_bodies = expected_bodies(core)
    results: list[ContainerResult] = []
    for name in names:
        want = want_bodies[name]
        hits = [f for f in found if f.name == name]
        if not hits:
            results.append(ContainerResult(name, 0, len(want), False, "no component"))
            continue
        if len(hits) > 1:
            n = sum(len(h.bodies) for h in hits)
            results.append(ContainerResult(name, n, len(want), False, f"{len(hits)} components"))
            continue
        f = hits[0]
        problems: list[str] = []
        if len(set(f.bodies)) != len(f.bodies):
            problems.append("duplicate body names")
        missing_bodies = sorted(set(want) - set(f.bodies))
        if missing_bodies:
            problems.append(_names("missing", missing_bodies))
        extra_bodies = sorted(set(f.bodies) - set(want))
        if extra_bodies:
            problems.append(_names("extra", extra_bodies))
        if f.children:
            problems.append(_names("extra child", list(f.children)))
        results.append(ContainerResult(name, len(f.bodies), len(want), not problems, "; ".join(problems)))
    return top, results
