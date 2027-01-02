# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""Carries out a plan in Fusion and checks the result against it. Plan lengths are mm; Fusion's are cm."""

import math
import traceback
from copy import deepcopy

import adsk.core
import adsk.fusion

from ..lib import addinkit as futil
from ..lib.gen.rt.checks import Surface
from ..lib.gen.rt.r3 import Transform, Vec
from . import constrain

SURFACE_LIMIT = 0.002  # mm
VOLUME_LIMIT = 1e-3  # relative; the measured difference is logged
EDGE_LIMIT = 0.001  # mm
BOUNDS_LIMIT = 0.01  # mm
CHANGE_LIMIT = 0.01  # relative, of one step's change of volume
CHANGE_FLOOR = 0.05  # mm3


class BuildError(RuntimeError):
    pass


def require(value, step):
    if not value:
        raise BuildError("%s failed" % step)
    return value


def only_body(feature, what):
    """The one body of a feature that makes or changes a single body."""
    count = feature.bodies.count
    if count != 1:
        raise BuildError("find the %s body failed: Fusion lists %d bodies for it. %s" % (
            what, count, feature.errorOrWarningMessage))
    return feature.bodies.item(0)


def items(collection):
    return [collection.item(i) for i in range(collection.count)]


def point3d(v):
    return adsk.core.Point3D.create(v.x / 10, v.y / 10, v.z / 10)


def origin_plane(component, frame, report):
    """The origin plane the sketch frame lies in, or a construction plane parallel to one. Steps of one component on the
    same plane share it."""
    origin = Vec(*frame["origin"])
    normal = Vec(*frame["u"]).cross(Vec(*frame["v"]))
    for axis, plane in (((0.0, 0.0, 1.0), component.xYConstructionPlane),
                        ((0.0, 1.0, 0.0), component.xZConstructionPlane),
                        ((1.0, 0.0, 0.0), component.yZConstructionPlane)):
        if Vec(*axis).cross(normal).length() > 1e-12:
            continue
        if abs(origin.dot(Vec(*axis))) <= 1e-9:
            return plane
        key = (component.name, axis, round(origin.dot(Vec(*axis)), 9))
        if key in report.planes:
            return report.planes[key]
        # An offset goes along the plane's own normal, which Fusion chooses.
        offset = origin.dot(_vec(plane.geometry.normal))
        planes = component.constructionPlanes
        definition = require(planes.createInput(), "define a plane")
        require(definition.setByOffset(plane, adsk.core.ValueInput.createByReal(offset / 10)), "offset the plane")
        report.planes[key] = require(planes.add(definition), "add the plane")
        return report.planes[key]
    raise BuildError("the sketch plane is not parallel to an origin plane")


def origin_axis(component, axis):
    origin, direction = Vec(*axis["origin"]), Vec(*axis["dir"]).unit()
    for unit, found in (((1.0, 0.0, 0.0), component.xConstructionAxis),
                        ((0.0, 1.0, 0.0), component.yConstructionAxis),
                        ((0.0, 0.0, 1.0), component.zConstructionAxis)):
        unit = Vec(*unit)
        if unit.cross(direction).length() <= 1e-12 and origin.sub(unit.scale(origin.dot(unit))).length() <= 1e-9:
            return found
    return None


def drawn_axis(pen, frame, axis):
    """A construction line of the sketch along an axis that is no origin axis."""
    origin, direction = Vec(*axis["origin"]).sub(frame["origin"]), Vec(*axis["dir"]).unit()
    x, y, dx, dy = (v.dot(frame[k]) for v in (origin, direction) for k in ("u", "v"))
    if (frame["u"].scale(x).add(frame["v"].scale(y)).sub(origin).length() > 1e-6
            or abs(math.hypot(dx, dy) - 1) > 1e-9):
        raise BuildError("the revolve axis is off its sketch plane")
    require(pen.axis(x, y, dx, dy), "draw the axis")


def _draw_curves(pen):
    """Draws the plan's curves. Curves that meet in the plan share one Fusion sketch point."""
    sketch_curves = pen.drawing.sketchCurves
    for number, curve in enumerate(pen.data["curves"]):
        if curve[0] == "circle":
            _, center, radius = curve
            drawn = require(sketch_curves.sketchCircles.addByCenterRadius(pen.point(center), radius / 10),
                            "draw a circle")
            pen.drew(center, drawn.centerSketchPoint)
        elif curve[0] == "arc":
            drawn = _draw_arc(pen, *curve[1:])
        else:
            _, a, b, construction = curve
            drawn = require(sketch_curves.sketchLines.addByTwoPoints(pen.point(a), pen.point(b)), "draw a line")
            drawn.isConstruction = construction
            pen.drew(a, drawn.startSketchPoint)
            pen.drew(b, drawn.endSketchPoint)
        pen.curves[number] = drawn


def _draw_arc(pen, center, a, b):
    """Draws the arc through its middle, so which way Fusion's sketch axes turn does not matter."""
    points = pen.data["points"]
    (cx, cy), (ax, ay), (bx, by) = points[center], points[a], points[b]
    begin = math.atan2(ay - cy, ax - cx)
    half = ((math.atan2(by - cy, bx - cx) - begin) % (2 * math.pi)) / 2
    radius = math.hypot(ax - cx, ay - cy)
    middle = pen.place_at(cx + radius * math.cos(begin + half), cy + radius * math.sin(begin + half))
    drawn = require(pen.drawing.sketchCurves.sketchArcs.addByThreePoints(pen.point(a), middle, pen.point(b)),
                    "draw an arc")
    for index in (a, b):
        want = pen.place_at(*points[index])
        pen.drew(index, min((drawn.startSketchPoint, drawn.endSketchPoint),
                            key=lambda p: _vec(p.geometry).sub(_vec(want)).length()))
    if pen.root[center] in pen.made:
        # Three points give the arc a centre of its own. No converted model yet needs one tied to another point.
        pen.problems.append("an arc's centre is also another point, and is not tied to it")
    pen.drew(center, drawn.centerSketchPoint)
    return drawn


def draw(component, op, report):
    """Draws the plan's sketch, constrains it, and returns the Fusion sketch and its curves by plan number. A revolve
    about no origin axis also gets its axis, as the curve "axis"."""
    frame = {k: Vec(*v) for k, v in op["frame"].items()}
    drawing = require(component.sketches.add(origin_plane(component, op["frame"], report)), "create sketch")

    def place_at(x, y):
        world = frame["origin"].add(frame["u"].scale(x)).add(frame["v"].scale(y))
        at = require(drawing.modelToSketchSpace(point3d(world)), "place a sketch point")
        if abs(at.z) > 1e-7:
            raise BuildError("a sketch point is off its plane")
        return at

    pen = constrain.Pen(drawing, op["sketch"], place_at, op.get("at", "a loft section"))
    _draw_curves(pen)
    if "axis" in op and not origin_axis(component, op["axis"]):
        drawn_axis(pen, frame, op["axis"])
    constrain.timed(report, pen.constrain)
    report.add(pen)
    return drawing, pen.curves


def drawn(component, op, report):
    """The plan's sketch as draw gives it. A sketch that several extrudes of one component share is drawn once.

    The model may change a sketch between two steps, so the one drawn is used again only when its plane, points, curves
    and constraints are all the same. Otherwise the step gets a sketch of its own, which draw also checks."""
    if "axis" in op:
        return draw(component, op, report)
    key, content = (component.name, op["drawing"]), (op["frame"], op["sketch"])
    if key not in report.drawn or report.drawn[key][0] != content:
        # A copy, so that a later change of the plan's own lists cannot make two sketches look the same.
        report.drawn[key] = deepcopy(content), draw(component, op, report)
    return report.drawn[key][1]


def find_profiles(drawing, curves, regions):
    """One planned region's profile, or a collection of several."""
    found = [find_profile(drawing, curves, region) for region in regions]
    if len(found) == 1:
        return found[0]
    together = adsk.core.ObjectCollection.create()
    for profile in found:
        require(together.add(profile), "collect a profile")
    return together


def find_profile(drawing, curves, region):
    """The profile whose loops use exactly the region's curves."""
    wanted = [region[0]] + region[1]
    found = []
    for i in range(drawing.profiles.count):
        profile = drawing.profiles.item(i)
        loops = []
        for j in range(profile.profileLoops.count):
            loop = profile.profileLoops.item(j)
            numbers = set()
            for k in range(loop.profileCurves.count):
                entity = loop.profileCurves.item(k).sketchEntity
                number = next((n for n, curve in curves.items() if curve == entity), None)
                if number is None:
                    raise BuildError("a profile uses a curve the plan did not draw")
                numbers.add(number)
            loops.append((loop.isOuter, sorted(numbers)))
        outer = [numbers for is_outer, numbers in loops if is_outer]
        holes = sorted(numbers for is_outer, numbers in loops if not is_outer)
        if len(outer) == 1 and [outer[0]] + holes == wanted:
            found.append(profile)
    if len(found) != 1:
        raise BuildError("found %d profiles for the planned region" % len(found))
    return found[0]


def revolve(component, op, report, target=None, join=False):
    """Revolves a new body, or with a target, cuts the revolution from it or joins it to it."""
    drawing, curves = drawn(component, op, report)
    axis = origin_axis(component, op["axis"]) or curves["axis"]
    features = component.features.revolveFeatures
    definition = require(features.createInput(find_profiles(drawing, curves, op["regions"]), axis,
                                              _operation(target, join)), "define revolve")
    _take_part(component, definition, target, join)
    require(definition.setAngleExtent(False, adsk.core.ValueInput.createByReal(2 * math.pi)), "set the angle")
    feature = require(features.add(definition), "revolve")
    body = only_body(feature, "revolved")
    drawing.isLightBulbOn = False
    return body


def _operation(target, join):
    kinds = adsk.fusion.FeatureOperations
    if not target:
        return kinds.NewBodyFeatureOperation
    return kinds.JoinFeatureOperation if join else kinds.CutFeatureOperation


def _take_part(component, definition, target, join):
    """Keeps a cut or a join to its target. The reference gives participantBodies for a cut only, so a join is made only
    where its target is the component's one body."""
    if target and not join:
        definition.participantBodies = [target]
    elif target and component.bRepBodies.count != 1:
        raise BuildError("the component holds %d bodies, and a join needs its target alone" % component.bRepBodies.count)


def _reach(drawing, op):
    """Where the extrude starts on the Fusion sketch's normal, and how far it goes along that normal and against it, in
    mm. That normal can be the opposite of the plan's: Fusion chooses which way a sketch's axes run."""
    frame = {k: Vec(*v) for k, v in op["frame"].items()}
    above = frame["origin"].add(frame["u"].cross(frame["v"]).unit())
    up = require(drawing.modelToSketchSpace(point3d(above)), "find the sketch's normal").z > 0
    return (op["start"], op["up"], op["down"]) if up else (-op["start"], op["down"], op["up"])


def _set_extent(definition, start, along, against, taper=0.0):
    def side(distance):
        return adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByReal(distance / 10))

    if taper and along and against:
        raise BuildError("a tapered extrude to both sides is not supported")
    if start and along and against:
        # One side from the lower end, so a start offset never meets an extent to both sides.
        start, along, against = start - against, along + against, 0.0
    if start:
        definition.startExtent = adsk.fusion.OffsetStartDefinition.create(
            adsk.core.ValueInput.createByReal(start / 10))
    if along and against:
        require(definition.setTwoSidesExtent(side(along), side(against)), "set the distances")
        return
    directions = adsk.fusion.ExtentDirections
    # Fusion widens the section where the plan's angle narrows it.
    lean = [adsk.core.ValueInput.createByReal(-taper)] if taper else []
    require(definition.setOneSideExtent(side(along or against), directions.PositiveExtentDirection if along
                                        else directions.NegativeExtentDirection, *lean), "set the distance")


def extrude(component, op, report, target=None, join=False):
    """Extrudes a new body, or with a target, cuts the extrusion from it or joins it to it."""
    drawing, curves = drawn(component, op, report)
    features = component.features.extrudeFeatures
    definition = require(features.createInput(find_profiles(drawing, curves, op["regions"]),
                                              _operation(target, join)), "define extrude")
    _take_part(component, definition, target, join)
    _set_extent(definition, *_reach(drawing, op), op.get("taper", 0.0))
    feature = require(features.add(definition), "extrude")
    body = only_body(feature, "extruded")
    drawing.isLightBulbOn = False
    return body


def combine(component, kind, target, *others):
    """Cuts the other bodies from the target, or joins them to it."""
    features = component.features.combineFeatures
    tools = adsk.core.ObjectCollection.create()
    for tool in others:
        require(tools.add(tool), "collect the tool")
    definition = require(features.createInput(target, tools), "define %s" % kind)
    definition.operation = {"cut": adsk.fusion.FeatureOperations.CutFeatureOperation,
                            "union": adsk.fusion.FeatureOperations.JoinFeatureOperation,
                            "intersect": adsk.fusion.FeatureOperations.IntersectFeatureOperation}[kind]
    feature = require(features.add(definition), kind)
    return only_body(feature, kind)


def loft(component, op, report):
    features = component.features.loftFeatures
    definition = require(features.createInput(adsk.fusion.FeatureOperations.NewBodyFeatureOperation), "define loft")
    drawings = []
    for section in op["sections"]:
        drawing, curves = draw(component, section, report)
        require(definition.loftSections.add(find_profiles(drawing, curves, section["regions"])), "add a loft section")
        drawings.append(drawing)
    feature = require(features.add(definition), "loft")
    body = only_body(feature, "lofted")
    for drawing in drawings:
        drawing.isLightBulbOn = False
    return body


def copy(component, source):
    feature = require(component.features.copyPasteBodies.add(source), "copy")
    return only_body(feature, "copied")


def _motion(matrix):
    """The plan's matrix as Fusion's."""
    transform = adsk.core.Matrix3D.create()
    origin = adsk.core.Point3D.create(*(c / 10 for c in matrix["t"]))
    axes = [adsk.core.Vector3D.create(*matrix[k]) for k in ("x", "y", "z")]
    require(transform.setWithCoordinateSystem(origin, *axes), "define the motion")
    return transform


def move(component, body, matrix):
    """Moves a body by the plan's matrix. A free move applies it in the top-level frame, which is the component's own
    only because every component sits at the origin. A motion that moves nothing makes no feature: the reference does
    not say whether Fusion accepts one."""
    if (matrix["x"], matrix["y"], matrix["z"], matrix["t"]) == ([1, 0, 0], [0, 1, 0], [0, 0, 1], [0, 0, 0]):
        return body
    transform = _motion(matrix)
    bodies = adsk.core.ObjectCollection.create()
    require(bodies.add(body), "collect the body")
    features = component.features.moveFeatures
    definition = require(features.createInput2(bodies), "define move")
    require(definition.defineAsFreeMove(transform), "set the motion")
    feature = require(features.add(definition), "move")
    return only_body(feature, "moved")


def _corners(body):
    """The points where three or more edges meet. A full circle's vertex is left out: Fusion chooses its place."""
    return [_vec(vertex.geometry, 10) for vertex in items(body.vertices) if vertex.edges.count >= 3]


def _marks(body):
    """What tells a body from others in its place, as (point, radius) pairs: its corners, or for a body of revolution,
    which has none, the centres and radii of its round edges."""
    corners = _corners(body)
    if corners:
        return [(p, 0.0) for p in corners]
    circles = [_round(edge.geometry) for edge in items(body.edges)]
    return [(_vec(c.center, 10), c.radius * 10) for c in circles if c]


def _same_marks(found, wanted):
    def among(mark, others):
        return any(mark[0].sub(p).length() <= EDGE_LIMIT and abs(mark[1] - r) <= EDGE_LIMIT for p, r in others)

    return (len(found) == len(wanted) and all(among(mark, wanted) for mark in found)
            and all(among(mark, found) for mark in wanted))


def mirror(component, source, frame, report):
    """A second body, the source reflected through the frame's plane.

    The feature's own body list is not used to find it: a run showed that it does not hold exactly the new body. The new
    body is the one in the component whose corners, or round edges, are the source's, reflected.
    """
    normal, origin = Vec(*frame["u"]).cross(Vec(*frame["v"])).unit(), Vec(*frame["origin"])
    marks = require(_marks(source), "read the corners and round edges of the body to mirror")
    wanted = [(p.sub(normal.scale(2 * p.sub(origin).dot(normal))), radius) for p, radius in marks]
    if _same_marks(marks, wanted):
        raise BuildError("the body is its own mirror image, so the new one cannot be told from it")
    entities = adsk.core.ObjectCollection.create()
    require(entities.add(source), "collect the body")
    features = component.features.mirrorFeatures
    definition = require(features.createInput(entities, origin_plane(component, frame, report)), "define mirror")
    definition.isCombine = False
    feature = require(features.add(definition), "mirror")
    return _only_fit(component, wanted, "mirrored", "Fusion lists %d for the mirror. %s" % (
        feature.bodies.count, feature.errorOrWarningMessage))


def _only_fit(component, wanted, what, note):
    """The one body of the component with these corners or round edges."""
    bodies = items(component.bRepBodies)
    found = [body for body in bodies if _same_marks(_marks(body), wanted)]
    if len(found) != 1:
        raise BuildError("find the %s body failed: %d of the component's %d bodies fit. %s" % (
            what, len(found), len(bodies), note))
    return found[0]


def pattern(component, source, op):
    """One copy of a circular pattern. The plan has a step for each; the first makes the feature, with all of them."""
    motion = Transform(*(Vec(*op["matrix"][k]) for k in ("x", "y", "z", "t")))
    marks = require(_marks(source), "read the corners and round edges of the body to repeat")
    wanted = [(motion.apply(p), radius) for p, radius in marks]
    if _same_marks(marks, wanted):
        raise BuildError("the turned body looks like its source, so it cannot be told from it")
    if op["instance"] == 1:
        entities = adsk.core.ObjectCollection.create()
        require(entities.add(source), "collect the body")
        features = component.features.circularPatternFeatures
        axis = require(origin_axis(component, op["axis"]), "find an origin axis for the pattern")
        definition = require(features.createInput(entities, axis), "define pattern")
        definition.quantity = adsk.core.ValueInput.createByReal(op["count"])
        definition.totalAngle = adsk.core.ValueInput.createByReal(2 * math.pi)
        definition.isSymmetric = False
        require(features.add(definition), "pattern")
    return _only_fit(component, wanted, "repeated", "It is number %d of %d." % (op["instance"] + 1, op["count"]))


def _cast(kind, geometry):
    """The geometry as that kind, or None. A degenerate edge of a revolved body has no geometry at all."""
    return None if geometry is None else kind.cast(geometry)


def _round(geometry):
    return _cast(adsk.core.Circle3D, geometry) or _cast(adsk.core.Arc3D, geometry)


def large_edges(body, rim):
    """rim_edges in each of the step's planes, where it names several."""
    if "offsets" not in rim:
        return rim_edges(body, rim)
    return [edge for offset in rim["offsets"] for edge in rim_edges(body, dict(rim, offset=offset))]


def rim_edges(body, rim):
    """The edges the rim rule takes: every loop of min_length or more on each face of min_area or more in the plane."""
    normal = Vec(*rim["normal"])
    in_plane = []
    for i in range(body.faces.count):
        face = body.faces.item(i)
        plane = _cast(adsk.core.Plane, face.geometry)
        if (plane and abs(_vec(plane.normal).unit().dot(normal)) > 1 - 1e-9
                and abs(_vec(plane.origin, 10).dot(normal) - rim["offset"]) <= SURFACE_LIMIT):
            in_plane.append(face)
    if not rim.get("outer"):  # a rule with several planes may find faces in only one of them
        require(in_plane, "find the faces in the rim plane at %g" % rim["offset"])
    taken = []
    for face in in_plane:
        area = face.area * 100
        if abs(area - rim["min_area"]) <= 0.01 * rim["min_area"]:
            raise BuildError("a face of %.1f mm2 is too close to the limit to call" % area)
        if area < rim["min_area"]:
            continue
        for j in range(face.loops.count):
            loop = face.loops.item(j)
            if rim.get("outer") and not loop.isOuter:
                continue
            edges = [loop.edges.item(k) for k in range(loop.edges.count)]
            length = sum(edge.length for edge in edges) * 10
            if abs(length - rim["min_length"]) <= 0.01 * rim["min_length"]:
                raise BuildError("a loop of %.1f mm is too close to the limit to call" % length)
            if length >= rim["min_length"]:
                taken += edges
    return taken


def _on_piece(at, piece, normal):
    """Whether the point is on the planned line or arc, within EDGE_LIMIT."""
    a, b = Vec(*piece["a"]), Vec(*piece["b"])
    if "inward" in piece:
        along = b.sub(a)
        t = max(0.0, min(1.0, at.sub(a).dot(along) / along.dot(along)))
        return at.sub(a.add(along.scale(t))).length() <= EDGE_LIMIT
    centre = Vec(*piece["centre"])
    d = at.sub(centre)
    if abs(d.length() - piece["radius"]) > EDGE_LIMIT or abs(d.dot(normal)) > EDGE_LIMIT:
        return False

    def turned(v):
        start = a.sub(centre)
        return (math.atan2(start.cross(v).dot(normal), start.dot(v)) * piece["turn"]) % (2 * math.pi)

    slack = EDGE_LIMIT / piece["radius"]
    angle = turned(d)
    return angle <= (turned(b.sub(centre)) or 2 * math.pi) + slack or angle >= 2 * math.pi - slack


def edge_points(edge, line, circle, normal):
    """Points in mm along an edge: both ends, the point Fusion gives on it, and on a straight or round one some between.

    They come from the edge's geometry. Its evaluator refuses a parameter outside the edge's range, which one computed
    from the two ends of the range can be by rounding.
    """
    on_edge = _vec(edge.pointOnEdge, 10)
    if circle and abs(edge.length - 2 * math.pi * circle.radius) * 10 <= EDGE_LIMIT:
        begin, end, swept = on_edge, on_edge, 2 * math.pi
    else:
        begin, end, swept = _vec(edge.startVertex.geometry, 10), _vec(edge.endVertex.geometry, 10), None
    fractions = (0.03, 0.25, 0.5, 0.75, 0.97)
    if not line and not circle:
        return [begin, end, on_edge]
    if line:
        return [begin, end, on_edge] + [begin.add(end.sub(begin).scale(f)) for f in fractions]
    centre = _vec(circle.center, 10)
    start = begin.sub(centre)

    def turned(p):
        d = p.sub(centre)
        return math.atan2(start.cross(d).dot(normal), start.dot(d)) % (2 * math.pi)

    if swept is None:
        # The edge goes round the side its own point is on.
        swept = turned(end)
        if turned(on_edge) > swept:
            swept -= 2 * math.pi
    across = normal.cross(start)
    return [begin, end, on_edge] + [
        centre.add(start.scale(math.cos(swept * f))).add(across.scale(math.sin(swept * f))) for f in fractions]


def match_edges(edges, planned, normal):
    """Every chosen edge lies on a planned piece of its kind, and together they are as long as the planned pieces."""
    for edge in edges:
        line, circle = _cast(adsk.core.Line3D, edge.geometry), _round(edge.geometry)
        points = edge_points(edge, line, circle, normal)
        # Fusion can store a straight or round edge as a free-form curve. Then its points alone decide.
        kind = [p for p in planned if not (line or circle) or
                ("inward" in p if line else "centre" in p and abs(p["radius"] - circle.radius * 10) <= EDGE_LIMIT)]
        for at in points:
            if not any(_on_piece(at, piece, normal) for piece in kind):
                raise BuildError("the rim has an edge that is not planned, at %s" % [round(c, 4) for c in at.list()])
    found, wanted = sum(edge.length for edge in edges) * 10, sum(piece["length"] for piece in planned)
    if abs(found - wanted) > EDGE_LIMIT * len(planned):
        raise BuildError("the rim's edges are %.4f mm long, the planned ones %.4f" % (found, wanted))


def chamfer(component, body, op):
    edges = large_edges(body, op)
    if "edges" in op:  # a plan with no computed edges is judged by its volume
        match_edges(edges, op["edges"], Vec(*op["normal"]))
    require(edges, "find an edge to chamfer")
    collection = adsk.core.ObjectCollection.create()
    for edge in edges:
        require(collection.add(edge), "collect an edge")
    features = component.features.chamferFeatures
    definition = require(features.createInput2(), "define chamfer")
    size = adsk.core.ValueInput.createByReal(op["size"] / 10)
    require(definition.chamferEdgeSets.addEqualDistanceChamferEdgeSet(collection, size, False), "set the setback")
    feature = require(features.add(definition), "chamfer")
    return only_body(feature, "chamfered")


def underhead(component, target, op):
    """Rounds the circle edge of the shank's radius in the head's underside, whole or in arcs."""
    edges = adsk.core.ObjectCollection.create()
    found = 0
    for edge in items(target.edges):
        circle = _round(edge.geometry)
        if (circle and abs(circle.radius * 10 - op["shank"]) <= SURFACE_LIMIT
                and _vec(circle.center, 10).sub(Vec(0.0, 0.0, op["height"])).length() <= SURFACE_LIMIT):
            require(edges.add(edge), "collect the edge")
            found += 1
    require(found, "find the underhead edge")
    features = component.features.filletFeatures
    definition = require(features.createInput(), "define fillet")
    radius = adsk.core.ValueInput.createByReal(op["radius"] / 10)
    require(definition.edgeSetInputs.addConstantRadiusEdgeSet(edges, radius, False), "set the radius")
    feature = require(features.add(definition), "fillet")
    return only_body(feature, "filleted")


def _volume(bodies, number):
    """A body's volume in mm3."""
    accuracy = adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy
    return bodies[number].getPhysicalProperties(accuracy).volume * 1000


def compare_step(step, op, ops, body, before):
    """What differs from decad after one step of a measured plan: the body's volume, and how much the step changed the
    volume of its first input. The second catches a small feature that the first would lose in a large body."""
    measured, after = op["measured"], _volume({0: body}, 0)
    found = []
    limit = measured["volume_bound"] + VOLUME_LIMIT * measured["volume"]
    text = "step %d, %s at %s" % (step + 1, op["kind"], op["at"])
    futil.log("%s: volume_mm3=%.6f decad_mm3=%.6f" % (text, after, measured["volume"]), force_console=True)
    if abs(after - measured["volume"]) > limit:
        found.append("%s: volume %.4f mm3, decad %.4f" % (text, after, measured["volume"]))
    elif before is not None:
        given = ops[op["inputs"][0] - 1]["measured"]
        wanted = measured["volume"] - given["volume"]
        limit = measured["volume_bound"] + given["volume_bound"] + max(CHANGE_FLOOR, CHANGE_LIMIT * abs(wanted))
        if abs(after - before - wanted) > limit:
            found.append("%s: changed the volume by %.4f mm3, decad by %.4f" % (text, after - before, wanted))
    return found


def check_measured(body, expected, label):
    """Compares a finished body's volume and bounding box with decad's."""
    volume = _volume({0: body}, 0)
    box = body.preciseBoundingBox
    wrong = []
    if abs(volume - expected["volume"]) > expected["volume_bound"] + VOLUME_LIMIT * expected["volume"]:
        wrong.append("%s: volume %.4f mm3, decad %.4f" % (label, volume, expected["volume"]))
    for name, found in (("min", _vec(box.minPoint, 10)), ("max", _vec(box.maxPoint, 10))):
        off = max(abs(a - b) for a, b in zip(found.list(), expected[name]))
        if off > expected["bounds_bound"] + BOUNDS_LIMIT:
            wrong.append("%s: the %s corner of its bounding box is %.4f mm from decad's" % (label, name, off))
    line = "%s volume_mm3=%.6f decad_mm3=%.6f faces=%d" % (label, volume, expected["volume"], body.faces.count)
    futil.log(line, force_console=True)
    if wrong:
        raise BuildError("\n".join(wrong))
    return line


def owners(plan):
    """The component of each body number: a body that a step uses up belongs to its result's component."""
    out = {b["body"]: b["component"] for b in plan["bodies"]}
    out.update((placed["source"], name) for name, placed in plan.get("placed", {}).items())
    for op in reversed(plan["ops"]):
        if op["kind"] == "remove":
            continue
        for number in op["inputs"]:
            if op["kind"] in ("copy", "mirror", "pattern"):
                # The source stays, in its own component where it has one.
                out.setdefault(number, out[op["output"]])
            else:
                out[number] = out[op["output"]]
    return out


class Placed:
    """One occurrence of a component that holds one body, as a body at the occurrence's place. path holds the occurrences
    it is reached through, the outermost first, each as its own component has it."""

    def __init__(self, body, path):
        self.body, self.path = body, path

    @property
    def faces(self):
        return self.body.faces

    def getPhysicalProperties(self, accuracy):
        return self.body.getPhysicalProperties(accuracy)

    @property
    def preciseBoundingBox(self):
        """The box in the whole model's coordinates, which Fusion gives for an occurrence seen from the root."""
        seen = self.path[0]
        for occurrence in self.path[1:]:
            seen = require(occurrence.createForAssemblyContext(seen), "see an occurrence from the root")
        return seen.preciseBoundingBox


class Tree:
    """The occurrences of the build: the plan's groups, each made when a part first needs it, and the parts in them."""

    def __init__(self, design, plan):
        self.root = design.rootComponent
        self.groups, self.placed = plan.get("groups", {}), plan.get("placed", {})
        # The first occurrence of each group, and of each component by its name.
        self.made, self.parts = {}, {}

    def component(self, name):
        """The component of that name, made at its first place."""
        if name not in self.parts:
            placed = self.placed.get(name)
            first = placed["places"][0] if placed else None
            self.parts[name] = self._add(self._inside(first["group"] if first else ()),
                                         placed["name"] if placed else name,
                                         _motion(first["matrix"]) if first else adsk.core.Matrix3D.create())
        return self.parts[name].component

    def _inside(self, key):
        """The component a group's members go in."""
        if not key:
            return self.root
        if key not in self.made:
            group = self.groups[key]
            self.made[key] = self._add(self._inside(group["parent"]), group["name"], _motion(group["places"][0]))
        return self.made[key].component

    @staticmethod
    def _add(where, name, matrix):
        occurrence = require(where.occurrences.addNewComponent(matrix), "create component")
        occurrence.component.name = name
        return occurrence

    def place(self, name, bodies):
        """Adds the component's other occurrences, and returns its planned bodies, each with the group it stands in and
        the occurrence there."""
        placed, first = self.placed[name], self.parts[name]
        out = []
        for count, place in enumerate(placed["places"]):
            occurrence = first if count == 0 else require(self._inside(
                place["group"]).occurrences.addExistingComponent(first.component, _motion(place["matrix"])),
                "add an occurrence")
            out.append((place, occurrence, bodies[placed["source"]]))
        return out

    def repeat(self):
        """Adds each group's other occurrences, once its members are all in the first, and returns every occurrence of
        each group."""
        out = {}
        for key, group in self.groups.items():
            if key in self.made:
                first = self.made[key]
                out[key] = [first] + [require(self._inside(group["parent"]).occurrences.addExistingComponent(
                    first.component, _motion(matrix)), "add a group") for matrix in group["places"][1:]]
        return out


def _paths(groups, made, key):
    """The occurrences that lead to each place of a group."""
    if not key:
        return [[]]
    # Only the innermost group is repeated, so there is one way to its parent.
    parent, = _paths(groups, made, groups[key]["parent"])
    return [parent + [occurrence] for occurrence in made[key]]


def place(tree, bodies, stopped, failures):
    """Places every part and group again where the plan wants it, and files each planned body."""
    found = []
    for name in tree.placed:
        if name in stopped or name not in tree.parts:
            continue
        try:
            found += tree.place(name, bodies)
        except Exception as exc:
            _failed("placing %s: %s" % (name, exc), exc, failures)
            stopped.add(name)
    try:
        made = tree.repeat()
    except Exception as exc:
        _failed("placing the groups: %s" % exc, exc, failures)
        return
    for where, occurrence, body in found:
        for number, path in zip(where["bodies"], _paths(tree.groups, made, where["group"])):
            bodies[number] = Placed(body, path + [occurrence])


def _failed(text, exc, failures):
    """Ends the build with what went wrong, or with a list for failures, files it there."""
    if failures is None:
        raise BuildError(text) from exc
    futil.log(traceback.format_exc(), adsk.core.LogLevels.ErrorLogLevel, force_console=True)
    failures.append(text)


def build(design, plan, failures=None, report=None):
    """Runs the plan and returns the body of each finished body number.

    A step that fails ends the build. With a list for failures it goes there instead, and only the rest of its component
    is left out, so that one run shows what is wrong in every component. report is a constrain.Report to fill. A finished
    component with more or fewer bodies than planned is one of its problems: a feature such as a pattern may leave a body
    that no step uses, and the checks of the planned bodies cannot see it.

    A plan from shorten.py also has steps that are left out, and components to place again when their body is done.
    """
    report = report or constrain.Report()
    if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        raise BuildError("enable design history before building")
    tree, bodies, stopped = Tree(design, plan), {}, set()
    owner = owners(plan)
    for step, op in enumerate(plan["ops"]):
        if op["kind"] == "none":
            continue
        name = owner[op["inputs"][0] if op["kind"] == "remove" else op["output"]]
        if name in stopped:
            continue
        try:
            before = _volume(bodies, op["inputs"][0]) if "measured" in op and op["inputs"] else None
            _step(tree, bodies, name, op, report)
            if "measured" in op:
                report.problems += compare_step(step, op, plan["ops"], bodies[op["output"]], before)
            for rim in plan.get("empty", []):
                if rim["after"] == step + 1:
                    taken = rim_edges(bodies[rim["body"]], rim)
                    require(not taken, "leave the plane at %g sharp: the rule takes %d edges" % (
                        rim["offset"], len(taken)))
        except Exception as exc:
            text = "step %d, %s at %s: %s" % (step + 1, op["kind"], op["at"], exc)
            _failed(text if failures is None else "%s: %s" % (name, text), exc, failures)
            stopped.add(name)
    place(tree, bodies, stopped, failures)
    report.finish()
    for name, occurrence in tree.parts.items():
        held = occurrence.component.bRepBodies.count
        planned = 1 if name in tree.placed else sum(b["component"] == name for b in plan["bodies"])
        text = "%s holds %d bodies, planned %d" % (name, held, planned)
        futil.log(text, force_console=True)
        if held != planned and name not in stopped:
            report.problems.append(text)
    return bodies


def _step(tree, bodies, name, op, report):
    """Carries out one step in the component of that name and files its body under the step's output number."""
    component = tree.component(name)
    if op["kind"] == "revolve":
        body = revolve(component, op, report)
    elif op["kind"] == "extrude":
        body = extrude(component, op, report)
    elif op["kind"] == "cutextrude":
        body = extrude(component, op, report, bodies.pop(op["inputs"][0]))
    elif op["kind"] == "joinextrude":
        body = extrude(component, op, report, bodies.pop(op["inputs"][0]), join=True)
    elif op["kind"] == "joinrevolve":
        body = revolve(component, op, report, bodies.pop(op["inputs"][0]), join=True)
    elif op["kind"] == "cutrevolve":
        body = revolve(component, op, report, bodies.pop(op["inputs"][0]))
    elif op["kind"] == "underhead":
        body = underhead(component, bodies.pop(op["inputs"][0]), op)
    elif op["kind"] in ("cut", "union", "intersect"):
        body = combine(component, op["kind"], *[bodies.pop(number) for number in op["inputs"]])
    elif op["kind"] == "loft":
        body = loft(component, op, report)
    elif op["kind"] == "copy":
        body = copy(component, bodies[op["inputs"][0]])
        if "matrix" in op:
            body = move(component, body, op["matrix"])
    elif op["kind"] == "mirror":
        body = mirror(component, bodies[op["inputs"][0]], op["frame"], report)
    elif op["kind"] == "pattern":
        body = pattern(component, bodies[op["inputs"][0]], op)
    elif op["kind"] == "chamfer":
        body = chamfer(component, bodies.pop(op["inputs"][0]), op)
    elif op["kind"] == "transform":
        body = move(component, bodies.pop(op["inputs"][0]), op["matrix"])
    elif op["kind"] == "remove":
        require(component.features.removeFeatures.add(bodies.pop(op["inputs"][0])), "remove")
        return
    else:
        raise BuildError("no Fusion calls for %s" % op["kind"])
    require(body.isSolid, "solid check")
    body.name = name
    bodies[op["output"]] = body


def _vec(point, scale=1.0):
    return Vec(point.x * scale, point.y * scale, point.z * scale)


def _surface(face):
    """(kind, origin in mm, unit axis, radius in mm, half angle) of a face, and points on a flat or free-form one."""
    geometry = face.geometry
    plane = _cast(adsk.core.Plane, geometry)
    if plane:
        return "plane", _vec(plane.origin, 10), _vec(plane.normal).unit(), 0.0, 0.0, _face_points(face)
    cylinder = _cast(adsk.core.Cylinder, geometry)
    if cylinder:
        return "cylinder", _vec(cylinder.origin, 10), _vec(cylinder.axis).unit(), cylinder.radius * 10, 0.0, []
    cone = _cast(adsk.core.Cone, geometry)
    if cone:
        return "cone", _vec(cone.origin, 10), _vec(cone.axis).unit(), cone.radius * 10, cone.halfAngle, []
    torus = _cast(adsk.core.Torus, geometry)
    if torus:
        # The last number is the tube's radius here.
        return ("torus", _vec(torus.origin, 10), _vec(torus.axis).unit(), torus.majorRadius * 10,
                torus.minorRadius * 10, [])
    kind = "face without geometry" if geometry is None else geometry.objectType
    return kind, None, None, 0.0, 0.0, _face_points(face)


def _face_points(face):
    """Points of a face in mm: one inside it, its corners, and one on each of its edges."""
    points = [face.pointOnFace] + [vertex.geometry for vertex in items(face.vertices)]
    return [_vec(p, 10) for p in points + [edge.pointOnEdge for edge in items(face.edges)]]


def _lies_on(points, surface):
    """Whether a face with these points lies on the surface. Seven is what a triangle gives."""
    if len(points) < 7:
        return False
    planned = Surface(surface["kind"], Vec(*surface["origin"]), Vec(*surface["axis"]), surface["radius"],
                      surface["angle"], surface["minor"])
    return all(planned.distance(p) <= SURFACE_LIMIT for p in points)


def _matches(face, surface):
    """Whether a face read by _surface lies on the planned surface. A loft's flat side can come back as a free-form
    face, or as a plane turned by rounding, and then the face's own points decide."""
    kind, origin, axis, radius, angle, points = face
    if origin is None:
        return _lies_on(points, surface)
    if kind != surface["kind"]:
        return False
    direction = Vec(*surface["axis"])
    if axis.cross(direction).length() > 1e-6:
        return kind == "plane" and _lies_on(points, surface)
    offset = origin.sub(Vec(*surface["origin"]))
    along = offset.dot(direction)
    if kind == "plane":
        return abs(along) <= SURFACE_LIMIT
    if kind == "torus":
        return (offset.length() <= SURFACE_LIMIT and abs(radius - surface["radius"]) <= SURFACE_LIMIT
                and abs(angle - surface["minor"]) <= SURFACE_LIMIT)
    across = offset.sub(direction.scale(along)).length()
    if across > SURFACE_LIMIT:
        return False
    if kind == "cylinder":
        return abs(radius - surface["radius"]) <= SURFACE_LIMIT
    # A cone: the face's own circle must lie on the planned cone, at the planned angle.
    expected = abs(along) * math.tan(surface["angle"])
    return abs(radius - expected) <= SURFACE_LIMIT and abs(abs(angle) - surface["angle"]) <= 1e-6


def check_named(body, features):
    """Each named feature: the first clear answer about its points decides."""
    wrong = []
    inside = adsk.fusion.PointContainment.PointInsidePointContainment
    outside = adsk.fusion.PointContainment.PointOutsidePointContainment
    for feature in features:
        for point in feature["points"]:
            found = body.pointContainment(point3d(Vec(*point)))
            if found in (inside, outside):
                if found != (inside if feature["inside"] else outside):
                    wrong.append("%s: expected %s at %s" % (
                        feature["name"], "solid" if feature["inside"] else "empty", [round(c, 4) for c in point]))
                break
        else:
            wrong.append("%s: no point gives a clear answer" % feature["name"])
    if wrong:
        raise BuildError("\n".join(wrong))


def check_faces(body, readings):
    """Each face reading: a flat face of the body facing along Y at the level, on that side of that knob."""
    found = []
    for i in range(body.faces.count):
        face = body.faces.item(i)
        plane = _cast(adsk.core.Plane, face.geometry)
        if not plane or abs(abs(_vec(plane.normal).unit().y) - 1) > 1e-9:
            continue
        found.append(_vec(face.pointOnFace, 10))
    wrong = []
    for reading in readings:
        x, z = reading["centre"]
        if not any(abs(p.y - reading["level"]) <= SURFACE_LIMIT and 6 < math.hypot(p.x - x, p.z - z) < 11
                   and round((math.degrees(math.atan2(p.z - z, x - p.x)) - 90) / 60) % 6 == reading["face"]
                   for p in found):
            wrong.append("%s: no face at Y %.3f" % (reading["name"], reading["level"]))
    if wrong:
        raise BuildError("\n".join(wrong))


def check_points(body, probes):
    """Each probe point answers as planned. Fusion can also say "on the surface" or "unknown". That is no pass: another
    point on the same side of the same face must then give the planned answer."""
    inside = adsk.fusion.PointContainment.PointInsidePointContainment
    outside = adsk.fusion.PointContainment.PointOutsidePointContainment
    wrong, unclear, passed = [], [], set()
    for probe in probes:
        side = (probe["surface"], probe["inside"])
        found = body.pointContainment(point3d(Vec(*probe["point"])))
        if found == (inside if probe["inside"] else outside):
            passed.add(side)
            continue
        text = "point %s expected %s, got %d" % ([round(c, 4) for c in probe["point"]],
                                           "inside" if probe["inside"] else "outside", found)
        if found in (inside, outside):
            wrong.append(text)
        else:
            unclear.append((side, text))
    wrong += [text for side, text in unclear if side not in passed]
    if wrong:
        raise BuildError("%d of %d points are wrong\n%s" % (len(wrong), len(probes), "\n".join(wrong)))
    return len(unclear)


def check_surfaces(faces, surfaces):
    """Every planned surface has a face, and every face a planned surface."""
    missing = [s for s in surfaces if not any(_matches(face, s) for face in faces)]
    extra = [face for face in faces if not any(_matches(face, s) for s in surfaces)]
    wrong = ["no face for the planned %s" % _described(
        s["kind"], Vec(*s["origin"]), Vec(*s["axis"]), s["radius"], s["minor"] if s["kind"] == "torus" else s["angle"])
        for s in missing]
    wrong += ["unplanned face: %s" % _described(*face[:5]) for face in extra]
    if wrong:
        raise BuildError("\n".join(wrong))


def _described(kind, origin, axis, radius, angle):
    text = kind
    if origin:
        text += " at %s along %s" % ([round(c, 4) for c in origin.list()], [round(c, 4) for c in axis.list()])
    if radius:
        text += " radius %.4f" % radius
    if angle:
        text += (" tube radius %.4f" if kind == "torus" else " half angle %.4f") % angle
    return text


def check(body, expected, label=None):
    """Compares a finished body with what the plan says it must be. Returns the log line, or raises with everything that
    is wrong, so that one run shows it all."""
    name = label or expected["component"]
    if "surfaces" not in expected:
        return check_measured(body, expected, name)
    faces = [_surface(face) for face in items(body.faces)]
    wrong, unclear = [], 0
    try:
        unclear = check_points(body, expected["probes"])
    except BuildError as exc:
        wrong.append(str(exc))
    for test, *args in ((check_surfaces, faces, expected["surfaces"]), (check_named, body, expected.get("named", [])),
                        (check_faces, body, expected.get("faces", []))):
        try:
            test(*args)
        except BuildError as exc:
            wrong.append(str(exc))
    freeform = sum(face[1] is None for face in faces)
    line = "%s points=%d unclear=%d faces=%d freeform=%d named=%d readings=%d" % (
        name, len(expected["probes"]), unclear, len(faces), freeform, len(expected.get("named", [])),
        len(expected.get("faces", [])))
    if "volume" in expected:
        properties = body.getPhysicalProperties(adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy)
        volume = properties.volume * 1000
        error = (volume - expected["volume"]) / expected["volume"]
        line += " volume_mm3=%.6f decad_mm3=%.6f relative=%.3g" % (volume, expected["volume"], error)
        if abs(error) > VOLUME_LIMIT:
            wrong.append("the volume differs from decad by %.3g" % error)
    futil.log(line, force_console=True)
    if wrong:
        raise BuildError("\n".join("%s: %s" % (name, one) for text in wrong for one in text.split("\n")))
    return line
