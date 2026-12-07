"""Build checks: compare each built body with the pure expectations and log a few lines to Text Commands.

# Deviation: the gallery's geometry tests (mesh bounds, clearances, turns, retention, sweeps, print checks, sketch
constraints) have no Fusion counterpart. These checks use volume, bounding box, point probes, the body count and the
component tree (docs/cubepuzzle/deviations.md in decad-converter).
"""

from __future__ import annotations

import typing

import adsk.fusion

from ...lib.gen import bodies, expected
from ...lib.gen.report import within
from . import fusion

if typing.TYPE_CHECKING:
    from .build import BuildContext

_MAX_FAIL_LINES = 10


def run_all(ctx: BuildContext, built: list[tuple[str, adsk.fusion.BRepBody]], seconds: float) -> None:
    """Check each body (built = (name, body)) and log one summary line plus one line per failed check."""
    if not ctx.log.enabled:
        return
    log = ctx.log
    table = expected.part_table(ctx.p, ctx.dm)
    passed = failed = 0

    def tally(ok: bool) -> None:
        nonlocal passed, failed
        passed += ok
        failed += not ok

    for name, volume, want in ctx.raw:
        ok = within(volume, want)
        if not ok:
            log.write("volume", [("name", name), ("volume_mm3", volume), ("expected_mm3", want.value),
                                 ("tol_mm3", want.tol), ("result", "FAIL")])
        tally(ok)

    for name, body in built:
        exp = table[name]
        solid, volume, bbox = fusion.body_report(body)
        sliding_part = name in bodies.SLIDING_NAMES
        if sliding_part:
            shells = body.shells.count
            log.write("sliding_part", [("name", name), ("solid", solid), ("shells", shells),
                                       ("volume_mm3", volume), ("bounds_mm", bbox)])
            tally(shells == 1)
        vol_ok = solid and (exp.volume is None or within(volume, exp.volume))
        if not vol_ok:
            log.write("body", [("name", name), ("solid", solid), ("volume_mm3", volume),
                               ("expected_mm3", exp.volume.value if exp.volume else 0.0),
                               ("tol_mm3", exp.volume.tol if exp.volume else 0.0), ("result", "FAIL")])
        tally(vol_ok)
        if exp.box is not None:
            tol = expected.SLIDING_BOX_TOLERANCE if sliding_part else expected.BOX_TOLERANCE
            box_ok = expected.box_matches(typing.cast(expected.BoxT, bbox), exp.box, tol)
            if not box_ok:
                log.write("bounds", [("name", name), ("bounds", bbox), ("expected", exp.box), ("result", "FAIL")])
            tally(box_ok)
        failures: list[str] = []
        for what, pt, want_inside in exp.probes:
            got = fusion.inside(body, pt)
            want = "inside" if want_inside else "outside"
            if got != want:
                failures.append(f"{what}: got {got}, want {want}")
        if exp.probes:
            if failures:
                log.write("probes", [("name", name), ("total", len(exp.probes)), ("fail", len(failures)),
                                     ("result", "FAIL")])
            for line in failures[:_MAX_FAIL_LINES]:
                log.write("probe", [("name", name), ("detail", line), ("result", "FAIL")])
            tally(not failures)

    want_count = bodies.expected_body_count(ctx.p.core, ctx.p.sliding_joints)
    count = fusion.count_bodies(ctx.top)
    if count != want_count:
        log.write("count", [("bodies", count), ("expected", want_count), ("result", "FAIL")])
    tally(count == want_count)

    ok, bad = _container_checks(ctx)
    passed += ok
    failed += bad
    log.write("summary", [("bodies", len(built)), ("expected", want_count), ("pass", passed), ("fail", failed),
                          ("seconds", seconds)])


def _container_checks(ctx: BuildContext) -> tuple[int, int]:
    """Read the component tree back from Fusion; one `containers` line for the top and one `container` line per
    container, only on failure. Returns (passed, failed).

    # Deviation: stands in for the gallery's VerifyContainers (docs/cubepuzzle/deviations.md in decad-converter)."""
    top_bodies, found = fusion.component_tree(ctx.top)
    top, results = bodies.check_tree(ctx.p.core, found, top_bodies, ctx.p.sliding_joints)
    passed = failed = 0
    if not top.ok:
        ctx.log.write("containers", [("component", ctx.top.name), ("bodies", top.bodies), ("detail", top.detail),
                                     ("result", "FAIL")])
    passed += top.ok
    failed += not top.ok
    for r in results:
        if not r.ok:
            ctx.log.write("container", [("name", r.name), ("bodies", r.bodies), ("expected", r.expected),
                                        ("detail", r.detail), ("result", "FAIL")])
        passed += r.ok
        failed += not r.ok
    return passed, failed
