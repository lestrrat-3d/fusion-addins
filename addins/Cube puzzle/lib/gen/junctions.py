"""Closed-form ends of the junction edges J1 (corner), J2 and J3 (edge), and the J2 radius [junctions.go].

The Fusion glue fillets an edge only when both its end points lie within JUNCTION_MATCH of these points.
"""

from __future__ import annotations

import math

from .constants import (
    CORNER_INNER,
    EDGE_HALF_LENGTH,
    LAYER_INNER,
    LOBE_ROOT_ROUND,
    LOBE_ROOT_ROUND_WIDE,
    LOBE_TIE_MARGIN,
    RU,
)
from .frames import Vec3

EdgeEnds = tuple[Vec3, Vec3]


def j1_loop(inner_round: float, rout: float) -> list[EdgeEnds] | None:
    """The six edges of the corner's J1 loop on Rout, in loop order, or None when the column's plan-round cylinders lie
    wholly outside Rout (J1 is then one closed edge, which the model keeps sharp) [junctions.go j1Loop]."""
    ri = inner_round
    c = CORNER_INNER + ri
    s = (ri * ri + 3 * c * c - rout * rout) / (2 * c)
    disc = 2 * ri * ri - s * s
    if not disc > 0:
        return None
    far, near = -c + (s + math.sqrt(disc)) / 2, -c + (s - math.sqrt(disc)) / 2

    def v(i: int, j: int) -> Vec3:
        q = [-c, -c, -c]
        q[i], q[j] = far, near
        return (q[0], q[1], q[2])

    return [
        (v(0, 1), v(1, 0)),  # sphere-cylinder, plane z = -c
        (v(1, 0), v(1, 2)),  # sphere-sphere, pole on the y = -CornerInner flat
        (v(1, 2), v(2, 1)),  # sphere-cylinder, plane x = -c
        (v(2, 1), v(2, 0)),  # sphere-sphere, pole on the z = -CornerInner flat
        (v(2, 0), v(0, 2)),  # sphere-cylinder, plane y = -c
        (v(0, 2), v(0, 1)),  # sphere-sphere, pole on the x = -CornerInner flat
    ]


def neck_landing(inner_round: float, w: float) -> float:
    """Where the slab face |x| = w lands on the edge block's plan round, across the neck [junctions.go neckLanding]."""
    ri = inner_round
    dx = w - (EDGE_HALF_LENGTH - ri)
    return -(LAYER_INNER + ri) + math.sqrt(ri * ri - dx * dx)


def _on_sphere(x: float, a: float, r: float, along_y: bool) -> Vec3:
    b = -math.sqrt(r * r - x * x - a * a)
    return (x, a, b) if along_y else (x, b, a)


def j2_ends(inner_round: float, w: float) -> list[EdgeEnds]:
    """The edge piece's two J2 arcs, x = -w then x = +w, where the slab face meets the Ru sphere [junctions.go
    j2Ends]."""
    land = neck_landing(inner_round, w)
    return [(_on_sphere(x, land, RU, True), _on_sphere(x, land, RU, False)) for x in (-w, w)]


def j3_ends(inner_round: float, w: float, rout: float) -> list[EdgeEnds]:
    """The edge piece's six J3 edges on Rout, three for the neck face y = -LayerInner, then three for z = -LayerInner
    [junctions.go j3Ends]. Each chain is the sphere-cylinder edge from the slab face x = -w to the plan round's tangent
    line x = -(EdgeHalfLength - InnerRound), the plane-sphere edge across the neck face, and the sphere-cylinder edge on
    to x = +w."""
    e = EDGE_HALF_LENGTH - inner_round
    land = neck_landing(inner_round, w)
    out: list[EdgeEnds] = []
    for along_y in (True, False):
        end_l = _on_sphere(-w, land, rout, along_y)
        round_l = _on_sphere(-e, -LAYER_INNER, rout, along_y)
        round_r = _on_sphere(e, -LAYER_INNER, rout, along_y)
        end_r = _on_sphere(w, land, rout, along_y)
        out += [(end_l, round_l), (round_l, round_r), (round_r, end_r)]
    return out


def lobe_setback(inner_round: float, w: float, rout: float, r: float) -> float:
    """How far the J2 round of radius r ends past the arm corner W [junctions.go lobeSetback]."""
    land = neck_landing(inner_round, w)
    contact = math.sqrt((RU - r) * (RU - r) - (w + r) * (w + r) - land * land)
    corner = math.sqrt(rout * rout - w * w - land * land)
    return corner - contact


def lobe_round(inner_round: float, w: float, rout: float) -> float | None:
    """LOBE_ROOT_ROUND, or LOBE_ROOT_ROUND_WIDE where the first would end less than LOBE_TIE_MARGIN past W, or None
    when neither does [junctions.go lobeRound]."""
    for r in (LOBE_ROOT_ROUND, LOBE_ROOT_ROUND_WIDE):
        if lobe_setback(inner_round, w, rout, r) >= LOBE_TIE_MARGIN:
            return r
    return None
