# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""Carries out a plan in Fusion and checks the result against it. Plan lengths are mm; Fusion's are cm."""

import math

import adsk.core
import adsk.fusion

from ..lib import addinkit as futil
from ..lib.gen.rt.r3 import Vec

SURFACE_LIMIT = 0.002  # mm
VOLUME_LIMIT = 1e-3  # relative; the measured difference is logged
EDGE_LIMIT = 0.001  # mm


class BuildError(RuntimeError):
    pass


def require(value, step):
    if not value:
        raise BuildError("%s failed" % step)
    return value


def point3d(v):
    return adsk.core.Point3D.create(v.x / 10, v.y / 10, v.z / 10)


def origin_plane(component, frame):
    """The origin plane the sketch frame lies in, or a construction plane parallel to one."""
    origin = Vec(*frame["origin"])
    normal = Vec(*frame["u"]).cross(Vec(*frame["v"]))
    for axis, plane in (((0.0, 0.0, 1.0), component.xYConstructionPlane),
                        ((0.0, 1.0, 0.0), component.xZConstructionPlane),
                        ((1.0, 0.0, 0.0), component.yZConstructionPlane)):
        if Vec(*axis).cross(normal).length() > 1e-12:
            continue
        if abs(origin.dot(Vec(*axis))) <= 1e-9:
            return plane
        # An offset goes along the plane's own normal, which Fusion chooses.
        offset = origin.dot(_vec(plane.geometry.normal))
        planes = component.constructionPlanes
        definition = require(planes.createInput(), "define a plane")
        require(definition.setByOffset(plane, adsk.core.ValueInput.createByReal(offset / 10)), "offset the plane")
        return require(planes.add(definition), "add the plane")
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


def drawn_axis(drawing, axis):
    """A construction line of the sketch along an axis that is no origin axis."""
    origin, direction = Vec(*axis["origin"]), Vec(*axis["dir"]).unit()
    ends = []
    for point in (origin, origin.add(direction.scale(10))):
        at = require(drawing.modelToSketchSpace(point3d(point)), "place the axis")
        if abs(at.z) > 1e-7:
            raise BuildError("the revolve axis is off its sketch plane")
        ends.append(at)
    line = require(drawing.sketchCurves.sketchLines.addByTwoPoints(*ends), "draw the axis")
    line.isConstruction = True
    return line


def _draw_curves(drawing, data, place, place_at, made):
    """Draws the curves that are not construction lines and returns them by their plan number."""
    lines = drawing.sketchCurves.sketchLines
    curves = {}
    for number, curve in enumerate(data["curves"]):
        if curve[0] == "circle":
            _, center, radius = curve
            drawn = require(drawing.sketchCurves.sketchCircles.addByCenterRadius(place(center), radius / 10),
                            "draw a circle")
            made.setdefault(center, drawn.centerSketchPoint)
        elif curve[0] == "arc":
            _, center, a, b = curve
            drawn = _draw_arc(drawing, data["points"], center, a, b, place, place_at, made)
        else:
            _, a, b, construction = curve
            if construction:
                continue
            drawn = require(lines.addByTwoPoints(place(a), place(b)), "draw a line")
            made.setdefault(a, drawn.startSketchPoint)
            made.setdefault(b, drawn.endSketchPoint)
        curves[number] = drawn
    return curves


def _draw_arc(drawing, points, center, a, b, place, place_at, made):
    """Draws the arc through its middle, so which way Fusion's sketch axes turn does not matter."""
    (cx, cy), (ax, ay), (bx, by) = points[center], points[a], points[b]
    begin = math.atan2(ay - cy, ax - cx)
    half = ((math.atan2(by - cy, bx - cx) - begin) % (2 * math.pi)) / 2
    radius = math.hypot(ax - cx, ay - cy)
    middle = place_at(cx + radius * math.cos(begin + half), cy + radius * math.sin(begin + half))
    drawn = require(drawing.sketchCurves.sketchArcs.addByThreePoints(place(a), middle, place(b)), "draw an arc")
    for index in (a, b):
        if index not in made:
            want = place_at(*points[index])
            made[index] = min((drawn.startSketchPoint, drawn.endSketchPoint),
                              key=lambda p: _vec(p.geometry).sub(_vec(want)).length())
    return drawn


def draw(component, op):
    """Draws the plan's sketch and returns the Fusion sketch and its curves in plan order."""
    frame = {k: Vec(*v) for k, v in op["frame"].items()}
    drawing = require(component.sketches.add(origin_plane(component, op["frame"])), "create sketch")
    data = op["sketch"]
    made = {}

    def place_at(x, y):
        world = frame["origin"].add(frame["u"].scale(x)).add(frame["v"].scale(y))
        at = require(drawing.modelToSketchSpace(point3d(world)), "place a sketch point")
        if abs(at.z) > 1e-7:
            raise BuildError("a sketch point is off its plane")
        return at

    def place(index):
        return made[index] if index in made else place_at(*data["points"][index])

    return drawing, _draw_curves(drawing, data, place, place_at, made)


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


def revolve(component, op):
    drawing, curves = draw(component, op)
    axis = origin_axis(component, op["axis"]) or drawn_axis(drawing, op["axis"])
    profile = find_profile(drawing, curves, op["region"])
    features = component.features.revolveFeatures
    definition = require(features.createInput(profile, axis,
                                              adsk.fusion.FeatureOperations.NewBodyFeatureOperation),
                         "define revolve")
    require(definition.setAngleExtent(False, adsk.core.ValueInput.createByReal(2 * math.pi)), "set the angle")
    feature = require(features.add(definition), "revolve")
    require(feature.bodies.count == 1, "find the revolved body")
    drawing.isLightBulbOn = False
    return feature.bodies.item(0)


def extrude(component, op, target=None):
    """Extrudes a new body, or with a target, cuts the extrusion from it."""
    drawing, curves = draw(component, op)
    profile = find_profile(drawing, curves, op["region"])
    features = component.features.extrudeFeatures
    operation = (adsk.fusion.FeatureOperations.CutFeatureOperation if target
                 else adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    definition = require(features.createInput(profile, operation), "define extrude")
    if target:
        definition.participantBodies = [target]
    distance = adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByReal(op["distance"] / 10))
    require(definition.setOneSideExtent(distance, adsk.fusion.ExtentDirections.PositiveExtentDirection),
            "set the distance")
    feature = require(features.add(definition), "extrude")
    require(feature.bodies.count == 1, "find the extruded body")
    drawing.isLightBulbOn = False
    return feature.bodies.item(0)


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
    require(feature.bodies.count == 1, "find the %s body" % kind)
    return feature.bodies.item(0)


def loft(component, op):
    features = component.features.loftFeatures
    definition = require(features.createInput(adsk.fusion.FeatureOperations.NewBodyFeatureOperation), "define loft")
    drawings = []
    for section in op["sections"]:
        drawing, curves = draw(component, section)
        require(definition.loftSections.add(find_profile(drawing, curves, section["region"])), "add a loft section")
        drawings.append(drawing)
    feature = require(features.add(definition), "loft")
    require(feature.bodies.count == 1, "find the lofted body")
    for drawing in drawings:
        drawing.isLightBulbOn = False
    return feature.bodies.item(0)


def copy(component, source):
    feature = require(component.features.copyPasteBodies.add(source), "copy")
    require(feature.bodies.count == 1, "find the copy")
    return feature.bodies.item(0)


def move(component, body, matrix):
    """Moves a body by the plan's matrix. A free move applies it in the top-level frame, which is the component's own
    only because every component sits at the origin."""
    transform = adsk.core.Matrix3D.create()
    origin = adsk.core.Point3D.create(*(c / 10 for c in matrix["t"]))
    axes = [adsk.core.Vector3D.create(*matrix[k]) for k in ("x", "y", "z")]
    require(transform.setWithCoordinateSystem(origin, *axes), "define the motion")
    bodies = adsk.core.ObjectCollection.create()
    require(bodies.add(body), "collect the body")
    features = component.features.moveFeatures
    definition = require(features.createInput2(bodies), "define move")
    require(definition.defineAsFreeMove(transform), "set the motion")
    feature = require(features.add(definition), "move")
    require(feature.bodies.count == 1, "find the moved body")
    return feature.bodies.item(0)


def mirror(component, source, frame):
    """A second body, the source reflected through the frame's plane."""
    entities = adsk.core.ObjectCollection.create()
    require(entities.add(source), "collect the body")
    features = component.features.mirrorFeatures
    definition = require(features.createInput(entities, origin_plane(component, frame)), "define mirror")
    definition.isCombine = False
    feature = require(features.add(definition), "mirror")
    require(feature.bodies.count == 1, "find the mirrored body")
    return feature.bodies.item(0)


def rim_edges(body, rim):
    """The edges the rim rule takes: every loop of min_length or more on each face of min_area or more in the plane."""
    normal = Vec(*rim["normal"])
    in_plane = []
    for i in range(body.faces.count):
        face = body.faces.item(i)
        plane = adsk.core.Plane.cast(face.geometry)
        if (plane and abs(_vec(plane.normal).unit().dot(normal)) > 1 - 1e-9
                and abs(_vec(plane.origin, 10).dot(normal) - rim["offset"]) <= SURFACE_LIMIT):
            in_plane.append(face)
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


def edge_points(edge, circle, normal):
    """Points in mm along a straight or round edge: both ends, the point Fusion gives on it, and some between.

    They come from the edge's geometry. Its evaluator refuses a parameter outside the edge's range, which one computed
    from the two ends of the range can be by rounding.
    """
    on_edge = _vec(edge.pointOnEdge, 10)
    if circle and abs(edge.length - 2 * math.pi * circle.radius) * 10 <= EDGE_LIMIT:
        begin, end, swept = on_edge, on_edge, 2 * math.pi
    else:
        begin, end, swept = _vec(edge.startVertex.geometry, 10), _vec(edge.endVertex.geometry, 10), None
    fractions = (0.03, 0.25, 0.5, 0.75, 0.97)
    if not circle:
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
        circle = adsk.core.Circle3D.cast(edge.geometry) or adsk.core.Arc3D.cast(edge.geometry)
        line = adsk.core.Line3D.cast(edge.geometry)
        require(circle or line, "read an edge: it is neither straight nor round")
        points = edge_points(edge, circle, normal)
        kind = [p for p in planned
                if ("inward" in p if line else "centre" in p and abs(p["radius"] - circle.radius * 10) <= EDGE_LIMIT)]
        for at in points:
            if not any(_on_piece(at, piece, normal) for piece in kind):
                raise BuildError("the rim has an edge that is not planned, at %s" % [round(c, 4) for c in at.list()])
    found, wanted = sum(edge.length for edge in edges) * 10, sum(piece["length"] for piece in planned)
    if abs(found - wanted) > EDGE_LIMIT * len(planned):
        raise BuildError("the rim's edges are %.4f mm long, the planned ones %.4f" % (found, wanted))


def chamfer(component, body, op):
    edges = rim_edges(body, op)
    match_edges(edges, op["edges"], Vec(*op["normal"]))
    collection = adsk.core.ObjectCollection.create()
    for edge in edges:
        require(collection.add(edge), "collect an edge")
    features = component.features.chamferFeatures
    definition = require(features.createInput2(), "define chamfer")
    size = adsk.core.ValueInput.createByReal(op["size"] / 10)
    require(definition.chamferEdgeSets.addEqualDistanceChamferEdgeSet(collection, size, False), "set the setback")
    feature = require(features.add(definition), "chamfer")
    require(feature.bodies.count == 1, "find the chamfered body")
    return feature.bodies.item(0)


def underhead(component, target, op):
    """Rounds the circle edge of the shank's radius in the head's underside."""
    found = []
    for i in range(target.edges.count):
        circle = adsk.core.Circle3D.cast(target.edges.item(i).geometry)
        if (circle and abs(circle.radius * 10 - op["shank"]) <= SURFACE_LIMIT
                and _vec(circle.center, 10).sub(Vec(0.0, 0.0, op["height"])).length() <= SURFACE_LIMIT):
            found.append(target.edges.item(i))
    require(len(found) == 1, "find the underhead edge: %d edges match, one" % len(found))
    edges = adsk.core.ObjectCollection.create()
    require(edges.add(found[0]), "collect the edge")
    features = component.features.filletFeatures
    definition = require(features.createInput(), "define fillet")
    radius = adsk.core.ValueInput.createByReal(op["radius"] / 10)
    require(definition.edgeSetInputs.addConstantRadiusEdgeSet(edges, radius, False), "set the radius")
    feature = require(features.add(definition), "fillet")
    require(feature.bodies.count == 1, "find the filleted body")
    return feature.bodies.item(0)


def owners(plan):
    """The component of each body number: a body that a step uses up belongs to its result's component."""
    out = {b["body"]: b["component"] for b in plan["bodies"]}
    for op in reversed(plan["ops"]):
        if op["kind"] == "remove":
            continue
        for number in op["inputs"]:
            out[number] = out[op["output"]]
    return out


def build(design, plan, halfway=None):
    """Runs the plan and returns the body of each finished body number. halfway is called after the first step."""
    if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        raise BuildError("enable design history before building")
    components = {}
    owner = owners(plan)
    bodies = {}
    for step, op in enumerate(plan["ops"]):
        where = "step %d, %s at %s" % (step + 1, op["kind"], op["at"])
        try:
            name = owner[op["inputs"][0] if op["kind"] == "remove" else op["output"]]
            if name not in components:
                occurrence = require(design.rootComponent.occurrences.addNewComponent(adsk.core.Matrix3D.create()),
                                     "create component")
                occurrence.component.name = name
                components[name] = occurrence.component
            if op["kind"] == "revolve":
                body = revolve(components[name], op)
            elif op["kind"] == "extrude":
                body = extrude(components[name], op)
            elif op["kind"] == "cutextrude":
                body = extrude(components[name], op, bodies.pop(op["inputs"][0]))
            elif op["kind"] == "underhead":
                body = underhead(components[name], bodies.pop(op["inputs"][0]), op)
            elif op["kind"] in ("cut", "union", "intersect"):
                body = combine(components[name], op["kind"], *[bodies.pop(number) for number in op["inputs"]])
            elif op["kind"] == "loft":
                body = loft(components[name], op)
            elif op["kind"] == "copy":
                body = copy(components[name], bodies[op["inputs"][0]])
            elif op["kind"] == "mirror":
                body = mirror(components[name], bodies[op["inputs"][0]], op["frame"])
            elif op["kind"] == "chamfer":
                body = chamfer(components[name], bodies.pop(op["inputs"][0]), op)
            elif op["kind"] == "transform":
                body = move(components[name], bodies.pop(op["inputs"][0]), op["matrix"])
            elif op["kind"] == "remove":
                require(components[name].features.removeFeatures.add(bodies.pop(op["inputs"][0])), "remove")
                continue
            else:
                raise BuildError("no Fusion calls for %s" % op["kind"])
            require(body.isSolid, "solid check")
            body.name = name
            bodies[op["output"]] = body
        except Exception as exc:
            raise BuildError("%s: %s" % (where, exc)) from exc
        for rim in plan.get("empty", []):
            if rim["after"] == step + 1:
                taken = rim_edges(bodies[rim["body"]], rim)
                require(not taken, "leave the plane at %g sharp: the rule takes %d edges" % (rim["offset"], len(taken)))
        if halfway and step == 0:
            halfway()
    return bodies


def _vec(point, scale=1.0):
    return Vec(point.x * scale, point.y * scale, point.z * scale)


def _surface(face):
    """(kind, origin in mm, unit axis, radius in mm, half angle) of a face."""
    geometry = face.geometry
    plane = adsk.core.Plane.cast(geometry)
    if plane:
        return "plane", _vec(plane.origin, 10), _vec(plane.normal).unit(), 0.0, 0.0
    cylinder = adsk.core.Cylinder.cast(geometry)
    if cylinder:
        return "cylinder", _vec(cylinder.origin, 10), _vec(cylinder.axis).unit(), cylinder.radius * 10, 0.0
    cone = adsk.core.Cone.cast(geometry)
    if cone:
        return "cone", _vec(cone.origin, 10), _vec(cone.axis).unit(), cone.radius * 10, cone.halfAngle
    torus = adsk.core.Torus.cast(geometry)
    if torus:
        # The last number is the tube's radius here.
        return "torus", _vec(torus.origin, 10), _vec(torus.axis).unit(), torus.majorRadius * 10, torus.minorRadius * 10
    return geometry.objectType, None, None, 0.0, 0.0


def _matches(face, surface):
    kind, origin, axis, radius, angle = face
    if kind != surface["kind"]:
        return False
    direction = Vec(*surface["axis"])
    if axis.cross(direction).length() > 1e-6:
        return False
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
    inside = adsk.fusion.PointContainment.PointInsidePointContainment
    outside = adsk.fusion.PointContainment.PointOutsidePointContainment
    for feature in features:
        for point in feature["points"]:
            found = body.pointContainment(point3d(Vec(*point)))
            if found in (inside, outside):
                if found != (inside if feature["inside"] else outside):
                    raise BuildError("%s: expected %s at %s" % (
                        feature["name"], "solid" if feature["inside"] else "empty", [round(c, 4) for c in point]))
                break
        else:
            raise BuildError("%s: no point gives a clear answer" % feature["name"])


def check_faces(body, readings):
    """Each face reading: a flat face of the body facing along Y at the level, on that side of that knob."""
    found = []
    for i in range(body.faces.count):
        face = body.faces.item(i)
        plane = adsk.core.Plane.cast(face.geometry)
        if not plane or abs(abs(_vec(plane.normal).unit().y) - 1) > 1e-9:
            continue
        found.append(_vec(face.pointOnFace, 10))
    for reading in readings:
        x, z = reading["centre"]
        if not any(abs(p.y - reading["level"]) <= SURFACE_LIMIT and 6 < math.hypot(p.x - x, p.z - z) < 11
                   and round((math.degrees(math.atan2(p.z - z, x - p.x)) - 90) / 60) % 6 == reading["face"]
                   for p in found):
            raise BuildError("%s: no face at Y %.3f" % (reading["name"], reading["level"]))


def check(body, expected):
    """Compares a finished body with what the plan says it must be. Returns the log line."""
    name = expected["component"]
    inside = adsk.fusion.PointContainment.PointInsidePointContainment
    outside = adsk.fusion.PointContainment.PointOutsidePointContainment
    wrong = []
    for probe in expected["probes"]:
        found = body.pointContainment(point3d(Vec(*probe["point"])))
        if found != (inside if probe["inside"] else outside):
            wrong.append("%s expected %s, got %d" % (
                [round(c, 4) for c in probe["point"]], "inside" if probe["inside"] else "outside", found))
    if wrong:
        raise BuildError("%s: %d of %d points are wrong, first %s" % (name, len(wrong), len(expected["probes"]),
                                                                      wrong[0]))
    faces = [_surface(body.faces.item(i)) for i in range(body.faces.count)]
    for surface in expected["surfaces"]:
        if not any(_matches(face, surface) for face in faces):
            raise BuildError("%s: no face for the planned %s" % (name, surface))
    for face in faces:
        if not any(_matches(face, surface) for surface in expected["surfaces"]):
            raise BuildError("%s: an unplanned %s face" % (name, face[0]))
    check_named(body, expected.get("named", []))
    check_faces(body, expected.get("faces", []))
    line = "%s points=%d faces=%d named=%d readings=%d" % (
        name, len(expected["probes"]), len(faces), len(expected.get("named", [])), len(expected.get("faces", [])))
    if "volume" not in expected:
        futil.log(line, force_console=True)
        return line
    properties = body.getPhysicalProperties(adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy)
    volume = properties.volume * 1000
    error = (volume - expected["volume"]) / expected["volume"]
    line += " volume_mm3=%.6f decad_mm3=%.6f relative=%.3g" % (volume, expected["volume"], error)
    futil.log(line, force_console=True)
    if abs(error) > VOLUME_LIMIT:
        raise BuildError("%s: the volume differs from decad by %.3g" % (name, error))
    return line
