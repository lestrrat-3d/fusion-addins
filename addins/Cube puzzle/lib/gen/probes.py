"""Points the build checks test against each canonical body: inside the material, or in a region a cut removed.

Each point is chosen at least 0.3 mm from every surface at any valid input, and the reason is the comment beside it.
"""

from __future__ import annotations

from .frames import Vec3
from .params import CORE_SPHERE

Probe = tuple[str, Vec3, bool]  # (what, point, inside the material)

CORNER: tuple[Probe, ...] = (
    ("block", (-20.0, -20.0, -20.0), True),
    ("foot", (-6.0, -6.0, -21.0), True),  # r 22.6, in the octant, inside the R2 vertex rounds
    ("inner sphere", (-11.0, -11.0, -11.0), False),  # r 19.1 < Rin
    ("pocket", (-27.5, -19.25, -19.25), False),  # 1.0 inside the -X pocket's face
)

EDGE: tuple[Probe, ...] = (
    ("block", (0.0, -20.0, -20.0), True),
    ("tongue", (0.0, -6.0, -21.5), True),  # outside the block, in the slab and the arm, r 22.3
    ("shell cut", (5.3, -6.0, -21.5), False),  # in the arm box and Rout, outside the slab: S removes it
    ("inner sphere", (0.0, -12.0, -12.0), False),
    ("pocket", (0.0, -19.125, -27.5), False),
)

CENTER: tuple[Probe, ...] = (
    ("block", (8.0, 0.0, -25.0), True),  # a > 22, outside the pocket
    ("tube", (3.5, 0.0, -17.0), True),  # between the bore and the tube wall
    ("cutter", (8.0, 0.0, -12.0), False),
    ("bore", (0.0, 0.0, -20.0), False),
    ("pocket", (0.0, 0.0, -27.5), False),
)

TILE: tuple[Probe, ...] = (
    ("body", (0.0, 0.0, 1.0), True),
    ("past the round corner", (5.6, 5.6, 1.0), False),
)

SLEEVE: tuple[Probe, ...] = (  # on -Z
    ("journal", (1.8, 0.0, -18.0), True),
    ("bore", (0.0, 0.0, -18.0), False),
    ("head pocket", (1.8, 0.0, -25.0), False),
)

UPPER: tuple[Probe, ...] = (
    ("dome", (-10.0, 8.0, 8.0), True),  # r 15.0, away from every bore, joint and key
    ("own bore", (0.0, 0.0, 18.0), False),
)

LOWER: tuple[Probe, ...] = (
    ("dome", (-10.0, 8.0, -8.0), True),
    ("own bore", (0.0, 0.0, -18.0), False),
)

KEYS: tuple[tuple[Probe, ...], ...] = (
    (("body", (7.5, -7.5, 0.0), True), ("above", (7.5, -7.5, 2.5), False)),
    (("body", (-7.5, 7.5, 0.0), True), ("above", (-7.5, 7.5, 2.5), False)),
)

SPIDER: tuple[Probe, ...] = (
    ("body", (10.0, 5.0, 0.0), True),
    ("side cut", (15.5, 0.0, 0.0), False),
    # In the +Z center's keyhole slot (11 to 13 from the origin), 5.66 out along its corner: clear of the bolt hole.
    ("keyhole", (4.0, 4.0, 12.0), False),
)


def core_probes(core: int) -> dict[str, tuple[Probe, ...]]:
    """Body name -> probes, for the core's bodies."""
    from . import bodies

    if core == CORE_SPHERE:
        return {bodies.UPPER_HALF: UPPER, bodies.LOWER_HALF: LOWER,
                bodies.key_name(0): KEYS[0], bodies.key_name(1): KEYS[1]}
    return {bodies.SPIDER: SPIDER}
