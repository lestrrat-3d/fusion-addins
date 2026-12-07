"""The cube's bodies and containers, and the check that stands in for decad VerifyContainers.

The add-in builds a sample of the layout in decad-gallery models/cubepuzzle assembly.go (Build, Model.file).
"""

from __future__ import annotations

import dataclasses
import re

from .params import CORE_SPHERE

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

# Deviation: the gallery's bodies carry no names. Keep the full-cube add-in names for the selected bodies
# (docs/cubepuzzle/deviations.md in decad-converter).
CORNER = "Corner 1"
EDGE = "Edge 1"
CORNER_CAP = "Corner Cap"
CORNER_CARRIER = "Corner Carrier"
EDGE_CAP = "Edge Cap"
EDGE_CARRIER = "Edge Carrier"
SLIDING_NAMES = (CORNER_CAP, CORNER_CARRIER, EDGE_CAP, EDGE_CARRIER)
CENTER = "Center -Z"
SLEEVE = "Sleeve -Z"
BOLT = "Bolt -Z"
NUT = "Nut -Z"
KEY = "Key 1"
JOINT_BOLT = "Joint Bolt 1"
TILE_NAMES = ("Tile 1", "Tile 2", "Tile 3", "Tile 25", "Tile 26", "Tile 49")
CORNER_SUPPORT = f"{CORNER} Pocket Support"
EDGE_SUPPORT = f"{EDGE} Pocket Support"
CENTER_SUPPORT = f"{CENTER} Pocket Support"
SUPPORT_NAMES = (CORNER_SUPPORT, EDGE_SUPPORT, CENTER_SUPPORT)


def containers(core: int) -> tuple[str, ...]:
    """Container names in filing order."""
    middle = (CORE_HALVES, KEYS) if core == CORE_SPHERE else (CORE,)
    return (CORNERS, EDGES, CENTERS, TILES, SLEEVES) + middle + (BOLTS, NUTS)


def expected_bodies(core: int, sliding_joints: bool = False) -> dict[str, list[str]]:
    """Body names per container, in container order and build order."""
    out: dict[str, list[str]] = {c: [] for c in containers(core)}
    out[CORNERS] = [CORNER_CAP, CORNER_CARRIER] if sliding_joints else [CORNER, CORNER_SUPPORT]
    out[EDGES] = [EDGE_CAP, EDGE_CARRIER] if sliding_joints else [EDGE, EDGE_SUPPORT]
    out[CENTERS] = [CENTER, CENTER_SUPPORT]
    out[TILES] = list(TILE_NAMES)
    out[SLEEVES] = [SLEEVE]
    out[BOLTS] = [BOLT]
    out[NUTS] = [NUT]
    if core == CORE_SPHERE:
        out[CORE_HALVES] = [UPPER_HALF, LOWER_HALF]
        out[KEYS] = [KEY]
        out[BOLTS].append(JOINT_BOLT)
    else:
        out[CORE] = [SPIDER]
    return out


def expected_body_count(core: int, sliding_joints: bool = False) -> int:
    """19 for the sphere core, 16 for the spider core."""
    return sum(len(v) for v in expected_bodies(core, sliding_joints).values())


def container_of(core: int, sliding_joints: bool = False) -> dict[str, str]:
    """Body name -> its container."""
    return {b: c for c, names in expected_bodies(core, sliding_joints).items() for b in names}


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


def check_tree(core: int, found: list[Found], top_bodies: int, sliding_joints: bool = False
               ) -> tuple[ContainerResult, list[ContainerResult]]:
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

    want_bodies = expected_bodies(core, sliding_joints)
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
