"""Thin wrappers over Fusion features, unit conversion, edge finders and matrices.

Pure code works in millimeters; Fusion works in centimeters. `cm` and `mm_from_cm` are the only places that convert.
"""

from __future__ import annotations

import contextlib
import math
import typing

import adsk.core
import adsk.fusion

from ...lib.gen import frames
from ...lib.gen.bodies import Found
from ...lib.gen.curves import Arc, Line, Loop, Point, arc_mid
from ...lib.gen.frames import Axes, Vec3
from ...lib.gen.profiles import EdgeSel

if typing.TYPE_CHECKING:
    from .build import BuildContext

SELECT_TOL = 1e-3  # mm: how far an edge's end may lie from a selector's point (decad EndpointAt)
PARALLEL_TOL = 1e-6  # |sin| of the angle between an edge and a selector's direction
JUNCTION_MATCH = 0.05  # mm [junctions.go junctionMatch]


class BuildError(RuntimeError):
    """A Fusion call returned nothing or a count differed from the design."""


def cm(mm: float) -> float:
    return mm / 10.0


def mm_from_cm(v: float) -> float:
    return v * 10.0


def point(x: float, y: float, z: float = 0.0) -> adsk.core.Point3D:
    """Point3D in centimeters from millimeters."""
    return adsk.core.Point3D.create(cm(x), cm(y), cm(z))


def _mm(p: adsk.core.Point3D) -> Vec3:
    return (mm_from_cm(p.x), mm_from_cm(p.y), mm_from_cm(p.z))


@contextlib.contextmanager
def _step(what: str):
    """Re-raise Fusion API errors as BuildError naming the step."""
    try:
        yield
    except BuildError:
        raise
    except Exception as e:
        raise BuildError(f"{what}: {e}") from e


def _collection(items: typing.Iterable[typing.Any]) -> adsk.core.ObjectCollection:
    coll = adsk.core.ObjectCollection.create()
    for item in items:
        coll.add(item)
    return coll


# --- components ---


def new_component(parent: adsk.fusion.Component, name: str, axes: Axes = frames.IDENTITY) -> adsk.fusion.Occurrence:
    """Sub-component of parent named `name`, its occurrence at the transform `axes` (the identity for a container)
    [container.go ChildNamed]."""
    with _step(f"component {name}"):
        occ = parent.occurrences.addNewComponent(_matrix(axes))
        if occ is None:
            raise BuildError(f"component {name}: Fusion returned no occurrence")
        occ.component.name = name
        return occ


def _read_component(comp: adsk.fusion.Component) -> Found:
    names = tuple(comp.bRepBodies.item(j).name for j in range(comp.bRepBodies.count))
    kids = tuple(comp.occurrences.item(j).component.name for j in range(comp.occurrences.count))
    return Found(comp.name, names, kids)


def component_tree(comp: adsk.fusion.Component) -> tuple[int, list[Found]]:
    """(bodies directly in comp, one Found per direct sub-component)."""
    with _step("container check"):
        found = [_read_component(comp.occurrences.item(i).component) for i in range(comp.occurrences.count)]
        return comp.bRepBodies.count, found


def count_bodies(comp: adsk.fusion.Component) -> int:
    """The bodies in comp and in every component below it."""
    return comp.bRepBodies.count + sum(count_bodies(comp.occurrences.item(j).component)
                                       for j in range(comp.occurrences.count))


# --- sketches ---

XY = "xy"  # sketch (u, v) = model (x, y, 0)
XZ = "xz"  # sketch (u, v) = model (u, 0, v), for revolves about Z


def new_sketch(ctx: BuildContext, plane: str, name: str) -> adsk.fusion.Sketch:
    comp = ctx.comp
    with _step(f"sketch {name}"):
        sk = comp.sketches.add(comp.xYConstructionPlane if plane == XY else comp.xZConstructionPlane)
        sk.name = name
        sk.isComputeDeferred = True
        return sk


def _to_model(plane: str, q: Point) -> adsk.core.Point3D:
    return point(q[0], q[1], 0.0) if plane == XY else point(q[0], 0.0, q[1])


def draw_loop(sk: adsk.fusion.Sketch, plane: str, loop: Loop) -> None:
    """Draw a closed loop with one SketchPoint per distinct Point, so the curves share their ends. Each arc is drawn
    through its start, its middle and its end, so the sketch's own orientation cannot flip it.

    # Deviation: no dimensions or geometric constraints; curves sit at computed coordinates
    # (docs/cubepuzzle/deviations.md in decad-converter)."""
    points: dict[Point, adsk.fusion.SketchPoint] = {}

    def to_sketch(q: Point) -> adsk.core.Point3D:
        return sk.modelToSketchSpace(_to_model(plane, q))

    def sp(q: Point) -> adsk.fusion.SketchPoint:
        if q not in points:
            points[q] = sk.sketchPoints.add(to_sketch(q))
        return points[q]

    curves = sk.sketchCurves
    with _step(f"sketch {sk.name} ({len(loop)} curves)"):
        for c in loop:
            if isinstance(c, Line):
                curves.sketchLines.addByTwoPoints(sp(c.start), sp(c.end))
            elif isinstance(c, Arc):
                curves.sketchArcs.addByThreePoints(sp(c.start), to_sketch(arc_mid(c)), sp(c.end))


def profile(ctx: BuildContext, plane: str, loop: Loop, what: str,
            holes: tuple[tuple[Point, float], ...] = ()) -> adsk.fusion.Profile:
    """A new sketch holding loop and the circles `holes` ((center, radius) inside the loop), and the one profile with
    1 + len(holes) loops: the loop with the circles as holes."""
    sk = new_sketch(ctx, plane, what)
    draw_loop(sk, plane, loop)
    for center, radius in holes:
        with _step(f"sketch {what} circle"):
            sk.sketchCurves.sketchCircles.addByCenterRadius(sk.modelToSketchSpace(_to_model(plane, center)),
                                                            cm(radius))
    sk.isComputeDeferred = False
    profiles = sk.profiles
    want = 1 + len(holes)
    found = [profiles.item(i) for i in range(profiles.count) if profiles.item(i).profileLoops.count == want]
    if len(found) != 1 or (not holes and profiles.count != 1):
        counts = [profiles.item(i).profileLoops.count for i in range(profiles.count)]
        raise BuildError(f"{what}: expected one profile with {want} loops, sketch has loop counts {counts}")
    return found[0]


def hide_sketch(pr: adsk.fusion.Profile) -> None:
    """Hide the sketch of a profile a feature has used, so the finished model shows no construction sketches."""
    pr.parentSketch.isLightBulbOn = False


# --- features ---


def _distance(length: float) -> adsk.fusion.DistanceExtentDefinition:
    return adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByReal(cm(length)))


def extrude(ctx: BuildContext, pr: adsk.fusion.Profile, z: float, length: float, what: str
            ) -> adsk.fusion.ExtrudeFeature:
    """Extrude pr into a new body from z (mm) along +Z for length (mm). Returns the feature."""
    with _step(what):
        feats = ctx.comp.features.extrudeFeatures
        inp = feats.createInput(pr, adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
        if z != 0:
            inp.startExtent = adsk.fusion.OffsetStartDefinition.create(adsk.core.ValueInput.createByReal(cm(z)))
        inp.setOneSideExtent(_distance(length), adsk.fusion.ExtentDirections.PositiveExtentDirection)
        feat = feats.add(inp)
        if feat is None or feat.bodies.count != 1:
            raise BuildError(f"{what}: extrude produced {0 if feat is None else feat.bodies.count} bodies, expected 1")
        hide_sketch(pr)
        return feat


def prism(ctx: BuildContext, loop: Loop, z: float, length: float, what: str,
          holes: tuple[tuple[Point, float], ...] = ()) -> adsk.fusion.BRepBody:
    """The XY loop, less the circles `holes`, extruded from z for length, as a new body."""
    return extrude(ctx, profile(ctx, XY, loop, f"{what} sketch", holes), z, length, what).bodies.item(0)


def cut_extrude(ctx: BuildContext, loop: Loop, target: adsk.fusion.BRepBody, z: float, length: float, what: str
                ) -> adsk.fusion.BRepBody:
    """Cut target with the XY loop extruded from z for length, in one feature (knowledge/sketch-and-features.md
    "Cut")."""
    pr = profile(ctx, XY, loop, f"{what} sketch")
    with _step(what):
        before = target.volume
        feats = ctx.comp.features.extrudeFeatures
        inp = feats.createInput(pr, adsk.fusion.FeatureOperations.CutFeatureOperation)
        if z != 0:
            inp.startExtent = adsk.fusion.OffsetStartDefinition.create(adsk.core.ValueInput.createByReal(cm(z)))
        inp.setOneSideExtent(_distance(length), adsk.fusion.ExtentDirections.PositiveExtentDirection)
        inp.participantBodies = [target]
        feat = feats.add(inp)
        hide_sketch(pr)
        return _cut_result(ctx, target, feat, before, what)


def _axis(ctx: BuildContext, plane: str) -> adsk.fusion.ConstructionAxis:
    """X for a profile on XY ((x, rho) about X), Z for a profile on XZ ((rho, z) about Z)."""
    return ctx.comp.xConstructionAxis if plane == XY else ctx.comp.zConstructionAxis


def revolve(ctx: BuildContext, plane: str, loop: Loop, what: str) -> adsk.fusion.BRepBody:
    """Full turn of loop into a new body: about X for an XY loop, about Z for an XZ loop."""
    pr = profile(ctx, plane, loop, f"{what} sketch")
    with _step(what):
        feats = ctx.comp.features.revolveFeatures
        inp = feats.createInput(pr, _axis(ctx, plane), adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
        if not inp.setAngleExtent(False, adsk.core.ValueInput.createByString("360 deg")):
            raise BuildError(f"{what}: Fusion rejected the revolve angle")
        feat = feats.add(inp)
        count = 0 if feat is None else feat.bodies.count
        if count != 1:
            raise BuildError(f"{what}: revolve produced {count} bodies, expected 1")
        hide_sketch(pr)
        return feat.bodies.item(0)


def _cut_result(ctx: BuildContext, target: adsk.fusion.BRepBody, feat: typing.Any, before: float, what: str
                ) -> adsk.fusion.BRepBody:
    """The target as the cut feature reports it, else the target itself. A cut that removes no material is logged as a
    `cut` FAIL line, because Fusion accepts such a cut without an error."""
    result = feat.bodies.item(0) if feat is not None and feat.bodies.count == 1 else target
    removed = (before - result.volume) * 1000.0  # cm^3 -> mm^3
    if removed < 1e-3:
        ctx.log.write("cut", [("step", what), ("removed_mm3", removed), ("target_bounds", bounds_mm(result)),
                              ("result", "FAIL")])
    return result


def cut_revolve(ctx: BuildContext, plane: str, loop: Loop, target: adsk.fusion.BRepBody, what: str
                ) -> adsk.fusion.BRepBody:
    """Cut target with a full turn of loop (about X for XY, about Z for XZ), in one feature
    (knowledge/sketch-and-features.md "Cut").

    # Deviation: the gallery builds a revolved tool body and cuts it; a plain profile is cut straight from its sketch
    # here, the same geometry in fewer timeline items (docs/cubepuzzle/deviations.md in decad-converter)."""
    pr = profile(ctx, plane, loop, f"{what} sketch")
    with _step(what):
        before = target.volume
        feats = ctx.comp.features.revolveFeatures
        inp = feats.createInput(pr, _axis(ctx, plane), adsk.fusion.FeatureOperations.CutFeatureOperation)
        if not inp.setAngleExtent(False, adsk.core.ValueInput.createByString("360 deg")):
            raise BuildError(f"{what}: Fusion rejected the revolve angle")
        inp.participantBodies = [target]
        feat = feats.add(inp)
        hide_sketch(pr)
        return _cut_result(ctx, target, feat, before, what)


def _combine(ctx: BuildContext, operation: int, target: adsk.fusion.BRepBody, tools: list[adsk.fusion.BRepBody],
             what: str) -> adsk.fusion.BRepBody:
    with _step(what):
        inp = ctx.comp.features.combineFeatures.createInput(target, _collection(tools))
        inp.operation = operation
        inp.isKeepToolBodies = False
        feat = ctx.comp.features.combineFeatures.add(inp)
        if feat is None or feat.bodies.count != 1:
            raise BuildError(f"{what}: combine produced {0 if feat is None else feat.bodies.count} bodies, expected 1")
        return feat.bodies.item(0)


def join(ctx: BuildContext, target: adsk.fusion.BRepBody, tool: adsk.fusion.BRepBody, what: str
         ) -> adsk.fusion.BRepBody:
    return _combine(ctx, adsk.fusion.FeatureOperations.JoinFeatureOperation, target, [tool], what)


def intersect(ctx: BuildContext, target: adsk.fusion.BRepBody, tool: adsk.fusion.BRepBody, what: str
              ) -> adsk.fusion.BRepBody:
    return _combine(ctx, adsk.fusion.FeatureOperations.IntersectFeatureOperation, target, [tool], what)


def cut(ctx: BuildContext, target: adsk.fusion.BRepBody, tool: adsk.fusion.BRepBody, what: str
        ) -> adsk.fusion.BRepBody:
    """Cut tool from target. A cut that removes no material is logged as a `cut` FAIL line with the tool's bounds."""
    before = target.volume
    tool_box = bounds_mm(tool)
    result = _combine(ctx, adsk.fusion.FeatureOperations.CutFeatureOperation, target, [tool], what)
    removed = (before - result.volume) * 1000.0
    if removed < 1e-3:
        ctx.log.write("cut", [("step", what), ("removed_mm3", removed), ("tool_bounds", tool_box),
                              ("target_bounds", bounds_mm(result)), ("result", "FAIL")])
    return result


def fillet(ctx: BuildContext, edges: list[adsk.fusion.BRepEdge], radius: float, what: str
           ) -> adsk.fusion.FilletFeature:
    with _step(what):
        inp = ctx.comp.features.filletFeatures.createInput()
        inp.isRollingBallCorner = True
        inp.edgeSetInputs.addConstantRadiusEdgeSet(_collection(edges), adsk.core.ValueInput.createByReal(cm(radius)),
                                                   False)
        feat = ctx.comp.features.filletFeatures.add(inp)
        if feat is None:
            raise BuildError(f"{what}: Fusion created no fillet")
        return feat


def chamfer(ctx: BuildContext, edges: list[adsk.fusion.BRepEdge], distance: float, what: str
            ) -> adsk.fusion.ChamferFeature:
    """Equal-distance chamfer of exactly `edges` (no tangent chain)."""
    with _step(what):
        inp = ctx.comp.features.chamferFeatures.createInput2()
        if not inp.chamferEdgeSets.addEqualDistanceChamferEdgeSet(
                _collection(edges), adsk.core.ValueInput.createByReal(cm(distance)), False):
            raise BuildError(f"{what}: Fusion rejected the chamfer edge set")
        feat = ctx.comp.features.chamferFeatures.add(inp)
        if feat is None:
            raise BuildError(f"{what}: Fusion created no chamfer")
        return feat


def chamfer_two(ctx: BuildContext, edge: adsk.fusion.BRepEdge, one: float, two: float, flipped: bool, what: str
                ) -> adsk.fusion.ChamferFeature:
    """Two-distance chamfer of one edge; `flipped` swaps which face takes which distance."""
    with _step(what):
        inp = ctx.comp.features.chamferFeatures.createInput2()
        if not inp.chamferEdgeSets.addTwoDistancesChamferEdgeSet(
                _collection([edge]), adsk.core.ValueInput.createByReal(cm(one)),
                adsk.core.ValueInput.createByReal(cm(two)), flipped, False):
            raise BuildError(f"{what}: Fusion rejected the chamfer edge set")
        feat = ctx.comp.features.chamferFeatures.add(inp)
        if feat is None:
            raise BuildError(f"{what}: Fusion created no chamfer")
        return feat


def delete_feature(feat: typing.Any, what: str) -> None:
    with _step(f"{what} delete"):
        if not feat.deleteMe():
            raise BuildError(f"{what}: Fusion did not delete the feature")


def _matrix(axes: Axes) -> adsk.core.Matrix3D:
    origin, x, y, z = axes
    m = adsk.core.Matrix3D.create()
    m.setWithCoordinateSystem(point(*origin), adsk.core.Vector3D.create(*x), adsk.core.Vector3D.create(*y),
                              adsk.core.Vector3D.create(*z))
    return m


def move(ctx: BuildContext, body: adsk.fusion.BRepBody, axes: Axes, what: str) -> adsk.fusion.BRepBody:
    """Free move of body from the origin frame onto `axes` (origin, x, y, z) of its component; skipped for the
    identity.

    Fusion applies the transform in the top-level frame (knowledge/sketch-and-features.md "Move body"), so it is
    conjugated by the Cube puzzle component's placement (frames.conjugate). Every container sits at the identity inside
    that component. Returns the moved body as the move feature reports it.

    # Deviation: the gallery places each part in one frame; here the cube's placement is the top component's
    # occurrence transform, so each move is conjugated by it (docs/cubepuzzle/deviations.md in decad-converter)."""
    if axes == frames.IDENTITY:
        return body
    with _step(what):
        inp = ctx.comp.features.moveFeatures.createInput2(_collection([body]))
        if not inp.defineAsFreeMove(_matrix(frames.conjugate(axes, ctx.placement_axes))):
            raise BuildError(f"{what}: Fusion rejected the move transform")
        feat = ctx.comp.features.moveFeatures.add(inp)
        if feat is not None and feat.bodies.count == 1:
            return feat.bodies.item(0)
        return body


def copy_body(ctx: BuildContext, body: adsk.fusion.BRepBody, what: str) -> adsk.fusion.BRepBody:
    """Copy `body` into the current component as one copy/paste feature, in the same place
    (knowledge/sketch-and-features.md "Copy of a body")."""
    with _step(what):
        feat = ctx.comp.features.copyPasteBodies.add(body)
        if feat is None or feat.bodies.count != 1:
            raise BuildError(f"{what}: copy produced {0 if feat is None else feat.bodies.count} bodies, expected 1")
        return feat.bodies.item(0)


# --- edge and face searches ---


def _edges(body: adsk.fusion.BRepBody) -> list[adsk.fusion.BRepEdge]:
    """The body's edges that have curve geometry (a revolve's degenerate edges have none,
    knowledge/revolve-and-edges.md)."""
    return [e for e in (body.edges.item(i) for i in range(body.edges.count)) if e.geometry is not None]


def _ends(edge: adsk.fusion.BRepEdge) -> tuple[Vec3, Vec3]:
    return _mm(edge.startVertex.geometry), _mm(edge.endVertex.geometry)


def _is_circular(edge: adsk.fusion.BRepEdge) -> bool:
    return edge.geometry.curveType in (adsk.core.Curve3DTypes.Circle3DCurveType,
                                       adsk.core.Curve3DTypes.Arc3DCurveType)


def _is_line_along(edge: adsk.fusion.BRepEdge, d: Vec3) -> bool:
    if edge.geometry.curveType != adsk.core.Curve3DTypes.Line3DCurveType:
        return False
    a, b = _ends(edge)
    v = frames.sub(b, a)
    n = frames.norm(v)
    return n > 0 and frames.norm(frames.cross(v, d)) <= PARALLEL_TOL * n * frames.norm(d)


def _matches(edge: adsk.fusion.BRepEdge, sel: EdgeSel) -> bool:
    if not any(math.dist(e, sel.point) <= SELECT_TOL for e in _ends(edge)):
        return False
    return _is_circular(edge) if sel.circular else _is_line_along(edge, typing.cast(Vec3, sel.dir))


def edges_matching(body: adsk.fusion.BRepBody, sels: list[EdgeSel], what: str) -> list[adsk.fusion.BRepEdge]:
    """The union of the edges each selector matches [decad Edges(...).Or(...)]. A selector that matches no edge stops
    the build."""
    with _step(f"{what} edges"):
        edges = _edges(body)
        out: list[adsk.fusion.BRepEdge] = []
        for sel in sels:
            hits = [e for e in edges if _matches(e, sel)]
            if not hits:
                raise BuildError(f"{what}: no edge at {sel.point} ({'arc' if sel.circular else 'line'})")
            out += [e for e in hits if e not in out]
        return out


def held_edges(body: adsk.fusion.BRepBody, ends: list[tuple[Vec3, Vec3]], what: str) -> list[adsk.fusion.BRepEdge]:
    """One edge per closed-form end pair, both ends within JUNCTION_MATCH, in either order [junctions.go heldEdges].
    Any other count stops the build."""
    with _step(f"{what} edges"):
        edges = _edges(body)
        out: list[adsk.fusion.BRepEdge] = []
        for a, b in ends:
            hits = []
            for e in edges:
                p, q = _ends(e)
                if ((math.dist(p, a) <= JUNCTION_MATCH and math.dist(q, b) <= JUNCTION_MATCH)
                        or (math.dist(p, b) <= JUNCTION_MATCH and math.dist(q, a) <= JUNCTION_MATCH)):
                    hits.append(e)
            if len(hits) != 1:
                raise BuildError(f"{what}: {len(hits)} edges from {a} to {b}, expected 1")
            out.append(hits[0])
        return out


def _planar_faces_at(body: adsk.fusion.BRepBody, z: float, tol: float = 1e-3) -> list[adsk.fusion.BRepFace]:
    """The planar faces of body normal to Z at height z (mm)."""
    out = []
    for i in range(body.faces.count):
        face = body.faces.item(i)
        g = face.geometry
        if g is None or g.surfaceType != adsk.core.SurfaceTypes.PlaneSurfaceType:
            continue
        plane = adsk.core.Plane.cast(g)
        nrm = plane.normal
        if abs(nrm.z) < (1 - 1e-9) * nrm.length or abs(mm_from_cm(plane.origin.z) - z) > tol:
            continue
        out.append(face)
    return out


def cap_loop(body: adsk.fusion.BRepBody, z: float, what: str) -> list[adsk.fusion.BRepEdge]:
    """The outer loop of the one planar face normal to Z at height z [decad OuterLoopOf(CapStart/CapEnd)]."""
    with _step(f"{what} cap loop"):
        faces = _planar_faces_at(body, z)
        if len(faces) != 1:
            raise BuildError(f"{what}: {len(faces)} cap faces at z {z:g}, expected 1")
        face = faces[0]
        for j in range(face.loops.count):
            loop = face.loops.item(j)
            if loop.isOuter:
                return [e for e in (loop.edges.item(k) for k in range(loop.edges.count)) if e.geometry is not None]
        raise BuildError(f"{what}: cap face at z {z:g} has no outer loop")


def cap_area(body: adsk.fusion.BRepBody, z: float, what: str) -> float:
    """Area (mm^2) of the one planar face normal to Z at height z."""
    with _step(f"{what} cap area"):
        faces = _planar_faces_at(body, z)
        if len(faces) != 1:
            raise BuildError(f"{what}: {len(faces)} cap faces at z {z:g}, expected 1")
        return faces[0].area * 100.0


def circular_edges_at(body: adsk.fusion.BRepBody, radius: float, z: float, tol: float = 1e-3
                      ) -> list[adsk.fusion.BRepEdge]:
    """Circle or arc edges centered on the Z axis at height z (mm) with the given radius (mm)."""
    found = []
    for e in _edges(body):
        if not _is_circular(e):
            continue
        g = adsk.core.Circle3D.cast(e.geometry) or adsk.core.Arc3D.cast(e.geometry)
        c = _mm(g.center)
        if abs(c[0]) <= tol and abs(c[1]) <= tol and abs(c[2] - z) <= tol and abs(mm_from_cm(g.radius) - radius) <= tol:
            found.append(e)
    return found


def lines_along(edges: list[adsk.fusion.BRepEdge], dirs: list[Vec3]) -> list[adsk.fusion.BRepEdge]:
    """The line edges among `edges` that run along one of `dirs` [decad Edges(loop, ParallelTo(...))]."""
    return [e for e in edges if any(_is_line_along(e, d) for d in dirs)]


def edge_along(edges: list[adsk.fusion.BRepEdge], a: Vec3, b: Vec3, what: str) -> adsk.fusion.BRepEdge:
    """The one edge from a to b (either order) within SELECT_TOL."""
    hits = [e for e in edges if {tuple(round(v, 3) for v in p) for p in _ends(e)} ==
            {tuple(round(v, 3) for v in a), tuple(round(v, 3) for v in b)}]
    if len(hits) != 1:
        raise BuildError(f"{what}: {len(hits)} edges from {a} to {b}, expected 1")
    return hits[0]


# --- read back ---


def bounds_mm(body: adsk.fusion.BRepBody) -> tuple[float, ...]:
    box = body.preciseBoundingBox
    lo, hi = box.minPoint, box.maxPoint
    return tuple(round(mm_from_cm(v), 3) for v in (lo.x, lo.y, lo.z, hi.x, hi.y, hi.z))


def body_report(body: adsk.fusion.BRepBody) -> tuple[bool, float, tuple[float, ...]]:
    """isSolid, volume in mm^3, bounding box (min xyz, max xyz) in mm."""
    box = body.preciseBoundingBox
    lo, hi = box.minPoint, box.maxPoint
    bbox = tuple(mm_from_cm(v) for v in (lo.x, lo.y, lo.z, hi.x, hi.y, hi.z))
    return body.isSolid, body.volume * 1000.0, bbox


def volume_mm3(body: adsk.fusion.BRepBody) -> float:
    return body.volume * 1000.0


def centre_mm(body: adsk.fusion.BRepBody) -> Vec3:
    return _mm(body.physicalProperties.centerOfMass)


def inside(body: adsk.fusion.BRepBody, p: Vec3) -> str:
    """"inside", "outside", "on" or "unknown" for the point p (mm)."""
    got = body.pointContainment(point(*p))
    pc = adsk.fusion.PointContainment
    return {pc.PointInsidePointContainment: "inside", pc.PointOutsidePointContainment: "outside",
            pc.PointOnPointContainment: "on"}.get(got, "unknown")
