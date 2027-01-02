# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""Runs the Fusion half against stand-in adsk objects, to show the call order, the units and the checks.

The stand-ins answer from what was drawn, in cm, so a unit mistake or a wrong curve shows. They say nothing about how
Fusion itself behaves.
"""

import math
import sys
import types
import unittest
import unittest.mock

from load import NAME, gen, package, records, ROOT, plan_for


class Point3D:
    isFullyConstrained = True

    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z

    @property
    def geometry(self):
        return self

    @staticmethod
    def create(x, y, z):
        return Point3D(x, y, z)


class Cast:
    def __init__(self, kind, **values):
        self.kind = kind
        self.__dict__.update(values)


def caster(kind):
    return types.SimpleNamespace(cast=lambda g: g if g.kind == kind else None)


class Many(list):
    count = property(len)

    def item(self, i):
        return self[i]


# For each origin plane: its u and v directions in the world. A sketch's (x, y, z) is (along u, along v, off it).
PLANES = {"xy": ((1, 0, 0), (0, 1, 0)), "xz": ((1, 0, 0), (0, 0, 1)), "yz": ((0, 1, 0), (0, 0, 1))}
AXES = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}


class OriginPlane(str):
    def __new__(cls, name, normal):
        plane = super().__new__(cls, name)
        plane.geometry = types.SimpleNamespace(normal=Point3D(*normal))
        return plane


class Line:
    isConstruction = False
    isFullyConstrained = True

    def __init__(self, a, b):
        self.startSketchPoint, self.endSketchPoint = a, b


class Arc:
    isFullyConstrained = True

    def __init__(self, a, middle, b):
        self.startSketchPoint, self.middle, self.endSketchPoint = a, middle, b
        m, d = middle, 2 * (a.x * (middle.y - b.y) + middle.x * (b.y - a.y) + b.x * (a.y - middle.y))
        squares = [p.x * p.x + p.y * p.y for p in (a, m, b)]
        # Above zero when a, the middle and b run counter-clockwise.
        self.turn = d
        self.centerSketchPoint = Point3D(
            (squares[0] * (m.y - b.y) + squares[1] * (b.y - a.y) + squares[2] * (a.y - m.y)) / d,
            (squares[0] * (b.x - m.x) + squares[1] * (a.x - b.x) + squares[2] * (m.x - a.x)) / d, 0)


class Circle:
    isFullyConstrained = True

    def __init__(self, center, radius):
        self.centerSketchPoint, self.radius = center, radius


class Curves(Many):
    def addByTwoPoints(self, a, b):
        self.append(Line(a, b))
        return self[-1]

    def addByThreePoints(self, a, middle, b):
        self.append(Arc(a, middle, b))
        return self[-1]

    def addByCenterRadius(self, center, radius):
        self.append(Circle(center, radius))
        return self[-1]


class Points(Many):
    def add(self, p):
        self.append(Point3D(p.x, p.y, p.z))
        return self[-1]


def along(line):
    a, b = line.startSketchPoint, line.endSketchPoint
    return b.x - a.x, b.y - a.y


def length(line):
    return math.hypot(*along(line))


def off(line, p):
    """How far a point lies from a line, with a sign."""
    (x, y), a = along(line), line.startSketchPoint
    return (x * (p.y - a.y) - y * (p.x - a.x)) / math.hypot(x, y)


class Rules(Many):
    """Geometric constraints, each as an equation that must already hold: no constraint may have to move anything."""

    def hold(self, *equation):
        value, items = equation[0](), equation[1:]
        if abs(value) > 1e-9:
            raise RuntimeError("the constraint does not hold where the sketch was drawn: %g" % value)
        self.append((equation[0], items))
        return self[-1]

    def addHorizontal(self, line):
        return self.hold(lambda: along(line)[1], line)

    def addVertical(self, line):
        return self.hold(lambda: along(line)[0], line)

    def addHorizontalPoints(self, a, b):
        return self.hold(lambda: b.y - a.y, a, b)

    def addVerticalPoints(self, a, b):
        return self.hold(lambda: b.x - a.x, a, b)

    def addEqual(self, one, other):
        return self.hold(lambda: length(one) - length(other), one, other)

    def addCoincident(self, point, line):
        assert isinstance(line, Line), "only a point on a line is used"
        return self.hold(lambda: off(line, point), point, line)


class Sizes(Many):
    """Dimensions. Fusion measures each from the drawn sketch, and has none of zero.

    In a Fusion run of 58 sketches it refused every distance from the sketch's origin point that repeated the first one
    given in that direction, and no other. Why is not known: the refused distance was not redundant.
    """

    def __init__(self, drawing):
        super().__init__()
        self.drawing, self.first = drawing, {}
        # Distances given more than once from one point in one direction, also those Fusion takes.
        self.given, self.repeated = [], []

    def refuse_repeated(self, a, orientation, distance):
        if a is not self.drawing.originPoint or orientation == "aligned":
            return
        if orientation not in self.first:
            self.first[orientation] = distance
        elif abs(self.first[orientation] - distance) < 1e-9:
            raise RuntimeError("3 : VCS_SKETCH_OVER_CONSTRAINTS")

    def measure(self, value, *items):
        if abs(value()) < 1e-9:
            raise RuntimeError("a dimension of zero")
        self.append((value, items))
        return types.SimpleNamespace(parameter=types.SimpleNamespace(value=abs(value())))

    def addDistanceDimension(self, a, b, orientation, text):
        value = {"aligned": lambda: math.hypot(b.x - a.x, b.y - a.y), "horizontal": lambda: b.x - a.x,
                 "vertical": lambda: b.y - a.y}[orientation]
        if any(start is a and way == orientation and abs(size - value()) < 1e-9 for start, way, size in self.given):
            self.repeated.append((orientation, value()))
        self.given.append((a, orientation, value()))
        self.refuse_repeated(a, orientation, value())
        return self.measure(value, a, b)

    def addOffsetDimension(self, line, point, text):
        return self.measure(lambda: off(line, point), line, point)

    def addAngularDimension(self, one, other, text):
        # The text says which of the two angles is meant: between the lines' directions when it lies between them.
        (a, b), (c, d) = along(one), along(other)
        cross = a * d - b * c
        p, q = one.startSketchPoint, other.startSketchPoint
        t = ((q.x - p.x) * d - (q.y - p.y) * c) / cross
        x, y = text.x - p.x - t * a, text.y - p.y - t * b
        between = (x * d - y * c) / cross > 0 and (a * y - b * x) / cross > 0

        def angle():
            (a, b), (c, d) = along(one), along(other)
            turn = abs(math.atan2(a * d - b * c, a * c + b * d))
            return turn if between else math.pi - turn

        return self.measure(angle, one, other)

    def addRadialDimension(self, curve, text):
        if isinstance(curve, Circle):
            return self.measure(lambda: curve.radius, curve)
        c, a = curve.centerSketchPoint, curve.startSketchPoint
        return self.measure(lambda: math.hypot(a.x - c.x, a.y - c.y), curve)

    def addDiameterDimension(self, curve, text):
        return self.measure(lambda: 2 * curve.radius, curve)


def freedom(drawing):
    """(ways the sketch can still move, constraints that add nothing), from the slope of every equation."""
    curves = [c for kind in vars(drawing.sketchCurves).values() for c in kind]
    unknowns, seen = [], {id(drawing.originPoint)}

    def parts(item):
        if isinstance(item, Point3D):
            return [item]
        if isinstance(item, Circle):
            return [item.centerSketchPoint]
        return [item.startSketchPoint, item.endSketchPoint] + (
            [item.centerSketchPoint] if isinstance(item, Arc) else [])

    for item in curves + list(drawing.sketchPoints):
        for point in parts(item):
            if id(point) not in seen:
                seen.add(id(point))
                unknowns += [(point, "x"), (point, "y")]
        if isinstance(item, Circle):
            unknowns.append((item, "radius"))
    number = {(id(owner), name): i for i, (owner, name) in enumerate(unknowns)}

    def equal_radii(arc):
        a, b, c = arc.startSketchPoint, arc.endSketchPoint, arc.centerSketchPoint
        return lambda: math.hypot(a.x - c.x, a.y - c.y) - math.hypot(b.x - c.x, b.y - c.y)

    equations = list(drawing.geometricConstraints) + list(drawing.sketchDimensions)
    equations += [(equal_radii(c), (c,)) for c in curves if isinstance(c, Arc)]
    pivots = {}
    for value, items in equations:
        row = {}
        owners = [p for item in items for p in parts(item)] + [i for i in items if isinstance(i, Circle)]
        for owner in owners:
            for name in ("radius",) if isinstance(owner, Circle) else ("x", "y"):
                at = number.get((id(owner), name))
                if at is None:
                    continue
                here, step = getattr(owner, name), 1e-5
                setattr(owner, name, here + step)
                high = value()
                setattr(owner, name, here - step)
                low = value()
                setattr(owner, name, here)
                row[at] = (high - low) / (2 * step)
        # A pivot's row holds no earlier pivot's column, so one pass in the order they were made clears them all.
        for column, pivot in pivots.items():
            share = row.pop(column, 0.0)
            if share:
                for other, v in pivot.items():
                    row[other] = row.get(other, 0.0) - share * v
        if row:
            at = max(row, key=lambda i: abs(row[i]))
            size = row.pop(at)
            if abs(size) > 1e-6:
                pivots[at] = {i: v / size for i, v in row.items() if abs(v) > 1e-12}
    return len(unknowns) - len(pivots), len(equations) - len(pivots)


def inside_loop(lines, p):
    inside = False
    for c in lines:
        a, b = c.startSketchPoint, c.endSketchPoint
        if (a.y > p.y) != (b.y > p.y) and p.x < a.x + (p.y - a.y) * (b.x - a.x) / (b.y - a.y):
            inside = not inside
    return inside


class Sketch:
    def __init__(self, plane, height=0.0):
        self.plane, self.height = plane, height
        self.sketchCurves = types.SimpleNamespace(sketchLines=Curves(), sketchCircles=Curves(), sketchArcs=Curves())
        self.originPoint = Point3D(0.0, 0.0, 0.0)
        self.sketchPoints = Points()
        self.geometricConstraints, self.sketchDimensions = Rules(), Sizes(self)

    @property
    def isFullyConstrained(self):
        return freedom(self) == (0, 0)

    def modelToSketchSpace(self, p):
        u, v = PLANES[self.plane]
        normal = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        x, y, z = (sum(a * b for a, b in zip((p.x, p.y, p.z), axis)) for axis in (u, v, normal))
        return Point3D(x, y, z - self.height)

    @property
    def profiles(self):
        """Every region: a loop of lines or a circle, with the loops and circles inside a loop as its holes."""
        circles = list(self.sketchCurves.sketchCircles)
        lines = [line for line in self.sketchCurves.sketchLines if not line.isConstruction]
        loops, rest = [], lines + list(self.sketchCurves.sketchArcs)
        while rest:
            loop = [rest.pop(0)]
            first, last = loop[0].startSketchPoint, loop[0].endSketchPoint
            while last is not first:
                # A profile does not care which way a line was drawn.
                following = next(c for c in rest if last in (c.startSketchPoint, c.endSketchPoint))
                last = following.endSketchPoint if following.startSketchPoint is last else following.startSketchPoint
                loop.append(following)
                rest.remove(following)
            loops.append(loop)
        regions = [(loop, [[c] for c in circles if inside_loop(loop, c.centerSketchPoint)]
                    + [other for other in loops if other is not loop and inside_loop(loop, other[0].startSketchPoint)])
                   for loop in loops]
        regions += [([circle], []) for circle in circles]

        def made(curves, is_outer):
            return types.SimpleNamespace(isOuter=is_outer, profileCurves=Many(
                types.SimpleNamespace(sketchEntity=c) for c in curves))

        return Many(types.SimpleNamespace(
            sketch=self, outer=outer, holes=holes,
            profileLoops=Many([made(outer, True)] + [made(h, False) for h in holes])) for outer, holes in regions)


def operation(chosen):
    """The plan operation a drawn profile, or a collection of them, amounts to, in mm, as far as its sketch goes."""
    points, curves, numbers = [], [], {}
    profiles = chosen if isinstance(chosen, Collection) else [chosen]
    profile = profiles[0]
    assert all(p.sketch is profile.sketch for p in profiles), "profiles of several sketches"
    u, v = PLANES[profile.sketch.plane]
    third = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])

    def point(p):
        at = (round(p.x, 9), round(p.y, 9))
        if at not in numbers:
            numbers[at] = len(points)
            points.append([p.x * 10, p.y * 10])
        return numbers[at]

    def add(c):
        if isinstance(c, Arc):
            # The plan's arcs run counter-clockwise.
            ends = (c.startSketchPoint, c.endSketchPoint)[::1 if c.turn > 0 else -1]
            curves.append(["arc", point(c.centerSketchPoint)] + [point(p) for p in ends])
        elif isinstance(c, Circle):
            curves.append(["circle", point(c.centerSketchPoint), c.radius * 10])
        else:
            curves.append(["line", point(c.startSketchPoint), point(c.endSketchPoint), False])
        return len(curves) - 1

    regions = [[[add(c) for c in p.outer], [[add(c) for c in h] for h in p.holes]] for p in profiles]
    origin = [profile.sketch.height * 10 * c for c in third]
    return {"frame": {"origin": origin, "u": list(u), "v": list(v)},
            "sketch": {"points": points, "curves": curves}, "regions": regions}


def quad(surface, point):
    """Edges and corners of a small stand-in face round a point of a flat surface."""
    if surface["kind"] != "plane":
        return {"edges": Many(), "vertices": Many()}
    r3 = gen("rt.r3")
    n = r3.Vec(*surface["axis"])
    u = n.cross(r3.Vec(1.0, 0.0, 0.0) if abs(n.x) < 0.9 else r3.Vec(0.0, 1.0, 0.0)).unit()
    v = n.cross(u)

    def at(a, b):
        p = point.add(u.scale(a * 0.01)).add(v.scale(b * 0.01))
        return Point3D(p.x / 10, p.y / 10, p.z / 10)

    return {"edges": Many(types.SimpleNamespace(pointOnEdge=at(a, b)) for a, b in ((1, 0), (0, 1), (-1, 0), (0, -1))),
            "vertices": Many(at(a, b) for a, b in ((1, 1), (-1, 1), (-1, -1), (1, -1)))}


class Edge:
    """An edge of a face in a rim plane, standing for one planned piece. It has no evaluator, so reading a point by its
    parameter fails here."""

    def __init__(self, piece, normal):
        self.piece, self.normal = piece, normal
        self.length = piece["length"] / 10
        if "inward" in piece:
            self.geometry = Cast("line")
        else:
            self.geometry = Cast("arc", radius=piece["radius"] / 10,
                                 center=Point3D(*(c / 10 for c in piece["centre"])))
        self.startVertex, self.endVertex, self.pointOnEdge = (
            Point3D(*(c / 10 for c in piece[k])) for k in ("a", "b", "middle"))


def rim_faces(solid, normal, offset):
    """Stand-in faces in a rim plane, with their areas, loops and edges."""
    rim, r3 = gen("rt.rim"), gen("rt.r3")
    plane, found = rim.faces(solid, r3.Vec(*normal), offset)
    out = []
    for area, loops in found:
        made = Many(types.SimpleNamespace(edges=Many(Edge(p, normal) for p in rim.edges(solid, plane, [loop])))
                    for loop in loops)
        out.append(types.SimpleNamespace(
            geometry=Cast("plane", origin=Point3D(*(c * offset / 10 for c in normal)), normal=Point3D(*normal)),
            area=area / 100, loops=made, pointOnFace=Point3D(0, 0, 0), edges=Many(), vertices=Many()))
    return out


def chamfered_in(solid, normal, offset):
    """Whether a chamfer in that plane is part of the solid."""
    checks = gen("rt.checks")
    if isinstance(solid, checks.Chamfered):
        if solid.normal.list() == list(normal) and abs(solid.offset - offset) < 1e-9:
            return True
    parts = [getattr(solid, name) for name in ("solid", "target", "a") if hasattr(solid, name)]
    return any(chamfered_in(part, normal, offset) for part in parts + list(getattr(solid, "parts", [])))


def placed(solid, kind):
    """(a part of that kind, where its own points end up) for each such part of a solid."""
    checks = gen("rt.checks")
    for leaf in checks.leaves(solid):
        moves = []
        while isinstance(leaf, checks._MovedLeaf):
            moves.append(leaf.motion)
            leaf = leaf.leaf

        def place(p, moves=moves):
            for motion in reversed(moves):
                p = motion.apply(p)
            return p

        if isinstance(leaf, kind):
            yield leaf, place


def corners(solid):
    """The corners of the prisms in a solid, in mm."""
    return [place(prism.point(x, y, h)).list() for prism, place in placed(solid, gen("rt.checks").Prism)
            for (x, y), _ in prism.lines for h in (prism.low, prism.high)]


def circles(solid):
    """(centre, radius) in mm at every corner of every revolved section in a solid."""
    return {(tuple(round(c, 9) + 0.0 for c in place(part.base.add(part.axis.scale(t))).list()), r)
            for part, place in placed(solid, gen("rt.checks").Revolved)
            for edge in part.edges for t, r in edge if r > 1e-9}


class Body:
    """A body that answers from the solid its features amount to."""

    isSolid = True

    def __init__(self, solid, wrong_point=False, rims=()):
        self.solid, self.wrong_point = solid, wrong_point
        # Points, by their place in the order asked, that get the answer "on the surface".
        self.unclear, self.asked = set(), 0
        # The planes the plan's rim rules look in, as (normal, offset): faces there carry loops and edges.
        self.rims = rims
        # A cut's volume is not worked out here: the test sets it, in cm3.
        self.volume = None
        self._faces = self._edges = None

    @property
    def faces(self):
        if self._faces is None:
            # One face object per point where a surface shows, as face readings need; a surface's faces share geometry.
            geometry, faces = {}, Many()
            for surface, points in gen("rt.checks").shown_patches(self.solid):
                shape = geometry.setdefault(surface.key(), self._face(surface.data()))
                faces.extend(types.SimpleNamespace(geometry=shape,
                                                   pointOnFace=Point3D(*(c / 10 for c in point.list())),
                                                   **quad(surface.data(), point))
                             for point in points)
            # Every planned surface, also one too small to sample here.
            faces.extend(types.SimpleNamespace(geometry=self._face(surface), pointOnFace=Point3D(0, 0, 0),
                                               edges=Many(), vertices=Many())
                         for surface in gen("rt.checks").body_checks(self.solid)[1])
            for normal, offset in self.rims:
                # A rule never looks again in a plane it has chamfered, and the stand-in cannot read that face.
                if chamfered_in(self.solid, normal, offset):
                    continue
                flat = [f for f in faces if f.geometry.kind == "plane"
                        and abs(sum(a * b for a, b in zip((f.geometry.normal.x, f.geometry.normal.y,
                                                           f.geometry.normal.z), normal))) > 1 - 1e-9
                        and abs(sum(a * b for a, b in zip((f.geometry.origin.x, f.geometry.origin.y,
                                                           f.geometry.origin.z), normal)) * 10 - offset) < 1e-6]
                if flat:
                    faces[:] = [f for f in faces if f not in flat] + rim_faces(self.solid, normal, offset)
            self._faces = faces
        return self._faces

    @property
    def edges(self):
        """A circle edge at every corner of every revolved section."""
        if self._edges is None:
            self._edges = Many(
                types.SimpleNamespace(geometry=Cast("circle", center=Point3D(*(c / 10 for c in centre)), radius=r / 10))
                for centre, r in sorted(circles(self.solid)))
        return self._edges

    @property
    def vertices(self):
        """The corners of every prism the body is made of, and the vertex of a full circle, at a place of its own."""
        found = Many(types.SimpleNamespace(geometry=Point3D(*(c / 10 for c in p)), edges=Many([None] * 3))
                     for p in corners(self.solid))
        self.seam = getattr(self, "seam", None) or Point3D(len(found) + id(self) % 97, 0, 0)
        return Many(found + [types.SimpleNamespace(geometry=self.seam, edges=Many([None]))])

    @staticmethod
    def _face(surface):
        origin = Point3D(*(c / 10 for c in surface["origin"]))
        axis = Point3D(*surface["axis"])
        if surface["kind"] == "plane":
            return Cast("plane", origin=origin, normal=axis)
        if surface["kind"] == "torus":
            return Cast("torus", origin=origin, axis=axis, majorRadius=surface["radius"] / 10,
                        minorRadius=surface["minor"] / 10)
        if surface["kind"] == "cylinder":
            return Cast("cylinder", origin=origin, axis=axis, radius=surface["radius"] / 10)
        return Cast("cone", origin=origin, axis=axis, radius=0.0, halfAngle=surface["angle"])

    def pointContainment(self, p):
        self.asked += 1
        if self.asked - 1 in self.unclear:
            return 1
        inside = self.solid.inside(gen("rt.r3").Vec(p.x * 10, p.y * 10, p.z * 10))
        return 0 if inside != self.wrong_point else 2

    def getPhysicalProperties(self, accuracy):
        if self.volume is not None:
            return types.SimpleNamespace(volume=self.volume)
        total = 0.0
        for (t0, r0), (t1, r1) in self.solid.edges:
            total += math.pi * (r1 - r0) * (t0 * (2 * r0 + r1) + t1 * (r0 + 2 * r1)) / 3
        return types.SimpleNamespace(volume=abs(total) / 1000)


class Component:
    mirror_lists = "both"
    # The kind of feature that leaves one body too many beside its own.
    extra_from = None
    # What the component still holds.
    bRepBodies = property(lambda self: Many(self.bodies))

    def __init__(self, log, rims=()):
        self.log, self.rims = log, rims
        self.name = ""
        self.bodies = []
        self.xYConstructionPlane, self.xZConstructionPlane, self.yZConstructionPlane = (
            OriginPlane("xy", (0, 0, 1)), OriginPlane("xz", (0, -1, 0)), OriginPlane("yz", (1, 0, 0)))
        self.xConstructionAxis, self.yConstructionAxis, self.zConstructionAxis = "x", "y", "z"
        self.sketches = types.SimpleNamespace(add=self.add_sketch)
        self.constructionPlanes = types.SimpleNamespace(createInput=self.create_plane, add=self.add_plane)
        self.features = types.SimpleNamespace(
            revolveFeatures=types.SimpleNamespace(createInput=self.create_revolve, add=self.add_revolve),
            extrudeFeatures=types.SimpleNamespace(createInput=self.create_extrude, add=self.add_extrude),
            filletFeatures=types.SimpleNamespace(createInput=self.create_fillet, add=self.add_fillet),
            loftFeatures=types.SimpleNamespace(createInput=self.create_loft, add=self.add_loft),
            copyPasteBodies=types.SimpleNamespace(add=lambda source: self.made("copy", Body(source.solid))),
            moveFeatures=types.SimpleNamespace(createInput2=self.create_move, add=self.add_move),
            removeFeatures=types.SimpleNamespace(add=self.add_remove),
            combineFeatures=types.SimpleNamespace(createInput=self.create_combine, add=self.add_combine),
            circularPatternFeatures=types.SimpleNamespace(createInput=self.create_pattern, add=self.add_pattern),
            mirrorFeatures=types.SimpleNamespace(createInput=self.create_mirror, add=self.add_mirror),
            chamferFeatures=types.SimpleNamespace(createInput2=self.create_chamfer, add=self.add_chamfer))

    def add_sketch(self, plane):
        self.log.append("sketch %s" % (plane,))
        return Sketch(*plane) if isinstance(plane, tuple) else Sketch(plane)

    def add_plane(self, definition):
        self.log.append("plane %s %s %.9f" % ((self.name,) + definition.plane))
        return definition.plane

    def create_plane(self):
        definition = types.SimpleNamespace()

        def by_offset(base, offset):
            # Back to a distance along this sketch's own third axis.
            u, v = PLANES[base]
            third = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            normal = base.geometry.normal
            sign = sum(a * b for a, b in zip(third, (normal.x, normal.y, normal.z)))
            definition.plane = (str(base), offset * sign)
            return True

        definition.setByOffset = by_offset
        return definition

    def create_fillet(self):
        definition = types.SimpleNamespace()

        def edge_set(edges, radius, tangent_chain):
            definition.edge, definition.radius = edges[0], radius
            return True

        definition.edgeSetInputs = types.SimpleNamespace(addConstantRadiusEdgeSet=edge_set)
        return definition

    def add_fillet(self, definition):
        circle = definition.edge.geometry
        op = {"radius": definition.radius * 10, "shank": circle.radius * 10, "height": circle.center.z * 10}
        target = next(body for body in self.bodies if definition.edge in body.edges)
        checks = gen("rt.checks")
        return self.made("underhead", Body(checks.Union([target.solid, checks.Wedge(op)])), target)

    def create_mirror(self, entities, plane):
        return types.SimpleNamespace(body=entities[0], plane=plane)

    def add_mirror(self, definition):
        assert definition.isCombine is False
        source = definition.body
        base, distance = definition.plane if isinstance(definition.plane, tuple) else (definition.plane, 0.0)
        u, v = PLANES[base]
        normal = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        origin = [distance * 10 * c for c in normal]
        feature = self.made("mirror", Body(gen("rt.checks").Mirrored(source.solid, origin, normal)))
        # Fusion's list is not exactly the new body; the reference allows for a changed or a used one in it too.
        feature.bodies = Many({"both": [source] + feature.bodies, "none": []}[self.mirror_lists])
        return feature

    def create_pattern(self, entities, axis):
        return types.SimpleNamespace(body=entities[0], axis=axis)

    def add_pattern(self, definition):
        assert definition.isSymmetric is False and abs(definition.totalAngle - 2 * math.pi) < 1e-12
        source, count, r3 = definition.body, int(definition.quantity), gen("rt.r3")
        self.log.append("add pattern")
        for i in range(1, count):
            turn, error = r3.rotation(r3.Vec(*AXES[definition.axis]), 360 * i / count)
            assert error is None
            body = Body(gen("rt.checks").Moved(source.solid, gen("rt.decad")._matrix(turn)))
            body.rims = self.rims
            self.bodies.append(body)
        made = self.bodies[1 - count:]
        self.leave_extra("pattern", made[0])
        return types.SimpleNamespace(bodies=Many([source] + made), errorOrWarningMessage="")

    def create_chamfer(self):
        definition = types.SimpleNamespace()

        def edge_set(edges, size, tangent_chain):
            assert tangent_chain is False
            definition.edges, definition.size = list(edges), size
            return True

        definition.chamferEdgeSets = types.SimpleNamespace(addEqualDistanceChamferEdgeSet=edge_set)
        return definition

    def add_chamfer(self, definition):
        normal = definition.edges[0].normal
        pieces = [edge.piece for edge in definition.edges]
        target = next(body for body in self.bodies
                      if body._faces is not None and any(definition.edges[0] in loop.edges
                                                         for face in body._faces if hasattr(face, "loops")
                                                         for loop in face.loops))
        offset = sum(a * b for a, b in zip(pieces[0]["a"], normal))
        solid = gen("rt.checks").Chamfered(target.solid, {"normal": normal, "offset": offset,
                                                          "size": definition.size * 10, "edges": pieces})
        return self.made("chamfer", Body(solid), target)

    def made(self, kind, body, *used):
        """Files the body a feature made and takes out the ones it used up."""
        self.log.append("add %s" % kind)
        body.rims = self.rims
        self.bodies = [other for other in self.bodies if other not in used] + [body]
        self.leave_extra(kind, body)
        return types.SimpleNamespace(bodies=Many([body]), errorOrWarningMessage="")

    def leave_extra(self, kind, body):
        if kind == self.extra_from:
            self.bodies.append(Body(gen("rt.checks").Moved(body.solid, dict(UNMOVED, t=[500.0, 0.0, 0.0]))))

    def create_revolve(self, profile, axis, kind):
        self.log.append("revolve about %s" % axis)
        definition = types.SimpleNamespace(profile=profile, axis=axis, operation=kind)

        def angle(symmetric, value):
            definition.angle = value
            return True

        definition.setAngleExtent = angle
        return definition

    def add_revolve(self, definition):
        assert abs(definition.angle - 2 * math.pi) < 1e-12
        if isinstance(definition.axis, Line):
            chosen = definition.profile
            drawing = (chosen[0] if isinstance(chosen, Collection) else chosen).sketch
            u, v = PLANES[drawing.plane]
            third = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            a, b = ([(p.x * s + p.y * t + drawing.height * n) * 10 for s, t, n in zip(u, v, third)]
                    for p in (definition.axis.startSketchPoint, definition.axis.endSketchPoint))
            axis = {"origin": a, "dir": [q - p for p, q in zip(a, b)]}
        else:
            axis = {"origin": [0.0, 0.0, 0.0], "dir": AXES[definition.axis]}
        op = dict(operation(definition.profile), axis=axis)
        turned = gen("rt.checks").Revolved(op)
        if definition.operation == "cut":
            target, = definition.participantBodies
            return self.made("cutrevolve", Body(gen("rt.checks").Cut(target.solid, turned)), target)
        if definition.operation == "join":
            return self.join("joinrevolve", turned)
        return self.made("revolve", Body(turned))

    def create_extrude(self, profile, kind):
        definition = types.SimpleNamespace(profile=profile, operation=kind, startExtent=0.0, taper=0.0)

        def one_side(extent, direction, taper=0.0):
            definition.taper = taper
            definition.up, definition.down = {"positive": (extent, 0.0), "negative": (0.0, extent)}[direction]
            return True

        def two_sides(one, two):
            definition.up, definition.down = one, two
            return True

        definition.setOneSideExtent, definition.setTwoSidesExtent = one_side, two_sides
        return definition

    def add_extrude(self, definition):
        op = dict(operation(definition.profile), up=definition.up * 10, down=definition.down * 10,
                  start=definition.startExtent * 10)
        # Fusion's positive angle widens the section, the plan's narrows it.
        prism = (gen("rt.checks").Tapered(dict(op, taper=-definition.taper)) if definition.taper
                 else gen("rt.checks").Prism(op))
        if definition.operation == "cut":
            target, = definition.participantBodies
            return self.made("cutextrude", Body(gen("rt.checks").Cut(target.solid, prism)), target)
        if definition.operation == "join":
            return self.join("joinextrude", prism)
        return self.made("extrude", Body(prism))

    def join(self, kind, tool):
        """A join takes every body of the component that it meets."""
        target, = self.bodies
        return self.made(kind, Body(gen("rt.checks").Union([target.solid, tool])), target)

    def create_loft(self, kind):
        sections = Collection()
        return types.SimpleNamespace(loftSections=sections)

    def add_loft(self, definition):
        return self.made("loft", Body(gen("rt.checks").Loft(
            {"sections": [operation(profile) for profile in definition.loftSections]})))

    def create_move(self, bodies):
        definition = types.SimpleNamespace(body=bodies[0])

        def free_move(motion):
            # The reference does not say that Fusion takes a motion that moves nothing.
            assert motion.matrix != UNMOVED, "a free move that moves nothing"
            definition.matrix = motion.matrix
            return True

        definition.defineAsFreeMove = free_move
        return definition

    def add_move(self, definition):
        return self.made("transform", Body(gen("rt.checks").Moved(definition.body.solid, definition.matrix)),
                         definition.body)

    def add_remove(self, body):
        self.log.append("add remove")
        self.bodies.remove(body)
        return True

    def create_combine(self, target, tools):
        return types.SimpleNamespace(target=target, tools=tools)

    def add_combine(self, definition):
        checks, solid = gen("rt.checks"), definition.target.solid
        used = [definition.target] + list(definition.tools)
        if definition.operation == "cut":
            for tool in definition.tools:
                solid = checks.Cut(solid, tool.solid)
            return self.made("cut", Body(solid), *used)
        if definition.operation == "intersect":
            tool, = definition.tools
            return self.made("intersect", Body(checks.Intersection(solid, tool.solid)), *used)
        return self.made("union", Body(checks.Union([solid] + [tool.solid for tool in definition.tools])), *used)


UNMOVED = {"x": [1, 0, 0], "y": [0, 1, 0], "z": [0, 0, 1], "t": [0, 0, 0]}


def design(log, plan=None):
    rims = []
    if plan:
        rims = [(r["normal"], r["offset"]) for r in plan["ops"] if r["kind"] == "chamfer"]
        rims += [(r["normal"], r["offset"]) for r in plan.get("empty", [])]
    class Occurrence:
        """An occurrence as the component it stands in has it, or seen through others: matrices then runs outwards."""

        def __init__(self, component, matrices, native=True):
            self.component, self.matrices, self.native = component, matrices, native

        def createForAssemblyContext(self, outer):
            assert self.native, "only the component's own occurrence can be seen from elsewhere"
            return Occurrence(self.component, self.matrices + outer.matrices, native=False)

    class Occurrences(Many):
        def addNewComponent(self, transform):
            log.append("component")
            component = Component(log, rims)
            component.occurrences = Occurrences()
            return self.addExistingComponent(component, transform)

        def addExistingComponent(self, component, transform):
            log.append("occurrence")
            self.append(Occurrence(component, [transform.matrix or UNMOVED]))
            return self[-1]

    return types.SimpleNamespace(designType=1, rootComponent=types.SimpleNamespace(occurrences=Occurrences()))


class Collection(list):
    def add(self, item):
        self.append(item)
        return True


class Matrix3D:
    matrix = None

    def setWithCoordinateSystem(self, origin, x, y, z):
        self.matrix = {"t": [origin.x * 10, origin.y * 10, origin.z * 10], "x": [x.x, x.y, x.z],
                       "y": [y.x, y.y, y.z], "z": [z.x, z.y, z.z]}
        return True


def load_build(log):
    core = types.ModuleType("adsk.core")
    core.Point3D = Point3D
    core.Matrix3D = types.SimpleNamespace(create=Matrix3D)
    core.Vector3D = types.SimpleNamespace(create=Point3D)
    core.ValueInput = types.SimpleNamespace(createByReal=lambda v: v, createByString=lambda text: text)
    core.DropDownStyles = types.SimpleNamespace(TextListDropDownStyle=0)
    core.ObjectCollection = types.SimpleNamespace(create=Collection)
    core.Plane, core.Cylinder, core.Cone = caster("plane"), caster("cylinder"), caster("cone")
    core.Torus, core.Circle3D = caster("torus"), caster("circle")
    core.Line3D, core.Arc3D = caster("line"), caster("arc")
    fusion = types.ModuleType("adsk.fusion")
    fusion.DesignTypes = types.SimpleNamespace(ParametricDesignType=1)
    fusion.FeatureOperations = types.SimpleNamespace(NewBodyFeatureOperation=0, CutFeatureOperation="cut",
                                                    JoinFeatureOperation="join",
                                                    IntersectFeatureOperation="intersect")
    fusion.DimensionOrientations = types.SimpleNamespace(
        AlignedDimensionOrientation="aligned", HorizontalDimensionOrientation="horizontal",
        VerticalDimensionOrientation="vertical")
    fusion.PointContainment = types.SimpleNamespace(PointInsidePointContainment=0, PointOutsidePointContainment=2)
    fusion.OffsetStartDefinition = types.SimpleNamespace(create=lambda value: value)
    fusion.DistanceExtentDefinition = types.SimpleNamespace(create=lambda value: value)
    fusion.ExtentDirections = types.SimpleNamespace(PositiveExtentDirection="positive",
                                                     NegativeExtentDirection="negative")
    fusion.CalculationAccuracy = types.SimpleNamespace(VeryHighCalculationAccuracy=3)
    core.LogLevels = types.SimpleNamespace(ErrorLogLevel=2)
    core.MessageBoxButtonTypes = types.SimpleNamespace(OKButtonType=0)
    core.MessageBoxIconTypes = types.SimpleNamespace(CriticalIconType=4)
    core.BoolValueCommandInput = types.SimpleNamespace(cast=lambda item: item)
    fusion.Design = types.SimpleNamespace(cast=lambda product: product)
    ui = types.SimpleNamespace(shown=[])
    ui.messageBox = lambda text, *args: ui.shown.append(text)
    core.Application = types.SimpleNamespace(get=lambda: types.SimpleNamespace(userInterface=ui, activeProduct=None))
    adsk = types.ModuleType("adsk")
    adsk.core, adsk.fusion = core, fusion
    sys.modules.update({"adsk": adsk, "adsk.core": core, "adsk.fusion": fusion})
    gen()
    kit = types.ModuleType(NAME + ".lib.addinkit")
    kit.log = lambda message, *args, **kwargs: log.append("log " + message.split()[0])
    sys.modules[kit.__name__] = kit
    sys.modules[NAME + ".lib"].addinkit = kit
    package(NAME + ".commands", ROOT / "commands")
    return __import__(NAME + ".commands.build", fromlist=["build"])


class FusionGlueTest(unittest.TestCase):
    def setUp(self):
        self.log = []
        self.build = load_build(self.log)
        self.values = records()[0]["params"]
        self.plan, self.expected = plan_for(self.values)

    def finished_all(self, plan=None, expected=None, report=None):
        """Builds and returns every finished body, with the volume a stand-in cannot work out filled in."""
        plan, expected = plan or self.plan, expected or self.expected
        built = self.build.build(design(self.log, plan), plan, report=report)
        out = [built[entry["body"]] for entry in plan["bodies"]]
        for body, wanted in zip(out, expected):
            if not isinstance(body.solid, gen("rt.checks").Revolved) and "volume" in wanted:
                body.volume = wanted["volume"] / 1000
        return out

    def finished(self, plan=None, expected=None):
        return self.finished_all(plan, expected)[0]

    def test_builds_and_passes_its_checks(self):
        report = sys.modules[NAME + ".commands.constrain"].Report()
        for body, wanted in zip(self.finished_all(report=report), self.expected):
            self.assertIn("relative=", self.build.check(body, wanted))
        self.assertEqual(report.problems, [])
        self.assertEqual([entry[4:] for entry in self.log if entry.startswith("add ")],
                         [kind for op in self.plan["ops"] for kind in self.features_of(op)])

    @staticmethod
    def features_of(op):
        """A placed copy is a copy and a move; a move that moves nothing is no feature. One pattern makes every copy."""
        if op["kind"] == "copy":
            return ["copy"] + (["transform"] if op.get("matrix", UNMOVED) != UNMOVED else [])
        return [] if op.get("matrix") == UNMOVED or op.get("instance", 1) > 1 else [op["kind"]]

    def test_a_shared_sketch_is_drawn_once_in_each_component(self):
        owner, wanted = self.build.owners(self.plan), 0
        seen = {}
        for op in self.plan["ops"]:
            for one in op.get("sections") or ([op] if "sketch" in op else []):
                key = (owner[op["output"]], one["drawing"])
                content = (one["frame"], one["sketch"])
                wanted += seen.get(key) != content
                seen[key] = content
        self.finished_all()
        self.assertEqual(sum(entry.startswith("sketch ") for entry in self.log), wanted)

    def test_a_sketch_changed_between_two_steps_is_drawn_again(self):
        """Two steps with one sketch number. The second is the first again, or differs in one thing."""
        def step(width=3.0, held=None, height=0.0):
            points = [[0.0, 0.0], [1.0, 1.0], [width, 1.0], [width, 2.0], [1.0, 2.0]]
            at = [[kind, 0, i, points[i][k]] for i in range(1, 5) for k, kind in enumerate("hv")]
            return {"kind": "extrude", "drawing": 1, "start": 0.0, "up": 2.0, "down": 0.0, "regions": [[[0, 1, 2, 3], []]],
                    "frame": {"origin": [0.0, 0.0, height], "u": [1.0, 0.0, 0.0], "v": [0.0, 1.0, 0.0]},
                    "sketch": {"points": points, "constraints": held or at, "regions": [[[0, 1, 2, 3], []]],
                               "curves": [["line", i, i % 4 + 1, False] for i in range(1, 5)]}}

        sides = [["vertical", 1], ["vertical", 3], ["horizontal", 0], ["horizontal", 2]]
        ends = [["h", 0, 1, 1.0], ["v", 0, 1, 1.0], ["h", 0, 3, 3.0], ["v", 0, 3, 2.0]]
        for name, second, drawn, far in (("the same", step(), 1, (3.0, 2.0)), ("wider", step(4.0), 2, (4.0, 2.0)),
                                         ("other constraints", step(held=sides + ends), 2, (3.0, 2.0)),
                                         ("higher", step(height=5.0), 2, (3.0, 7.0))):
            with self.subTest(name):
                component, report = Component([]), sys.modules[NAME + ".commands.constrain"].Report()
                self.build.extrude(component, step(), report)
                body = self.build.extrude(component, second, report)
                high = body.solid.box[1]
                self.assertEqual((round(high.x, 9), round(high.z, 9)), far)
                self.assertEqual((report.sketches, report.full, report.problems), (drawn, drawn, []))

    def test_no_component_holds_one_construction_plane_twice(self):
        self.finished_all()
        planes = [entry for entry in self.log if entry.startswith("plane ")]
        self.assertEqual(len(planes), len(set(planes)))

    def test_correct_rings_near_the_limits_pass_their_checks(self):
        if gen("model").COMPONENT != "Bearing":
            self.skipTest("not a ring")
        # The stand-in body answers from a point's own radius, so a probe that crossed the axis shows here.
        for od, width, bore in ((14, 5, 0.02), (14, 5, 0.001), (22, 7, 0.12), (14, 5, 13.96), (22, 7, 8)):
            with self.subTest(od=od, width=width, bore=bore):
                plan, expected = gen().plan({"od": od, "width": width, "bore": bore})
                self.build.check(self.build.build(design(self.log), plan)[plan["bodies"][0]["body"]], expected[0])

    def test_broken_shapes_fail_the_build_check(self):
        broken = gen("features").broken(self.plan)
        if not broken:
            self.skipTest("no broken shapes")
        for name, wrong in broken.items():
            with self.subTest(shape=name):
                # The build itself may already refuse a wrong shape, at its rim edges.
                # The Fusion half only asks for equal setbacks, so an uneven one is handed to the check as a solid.
                uneven = any(op.get("depth", op.get("size")) != op.get("size") for op in wrong["ops"])
                with self.assertRaises(self.build.BuildError):
                    if uneven:
                        solids = gen("rt.checks").solids(wrong)
                        bodies = [Body(solids[entry["body"]]) for entry in wrong["bodies"]]
                        for body, wanted in zip(bodies, self.expected):
                            body.volume = wanted.get("volume", 0.0) / 1000
                    else:
                        bodies = self.finished_all(wrong)
                    for body, wanted in zip(bodies, self.expected):
                        self.build.check(body, wanted)
                # The hand-written readings must notice a lost step on their own, without the plan's points.
                if "without its" in name:
                    for number, wanted in enumerate(self.expected):
                        if wanted.get("faces"):
                            with self.assertRaisesRegex(self.build.BuildError, "no face at Y"):
                                self.build.check_faces(self.finished_all(wrong)[number], wanted["faces"])

    def test_a_body_too_many_is_reported(self):
        """Each feature makes the right bodies and one more. The planned bodies pass, so only the count can tell."""
        owner = self.build.owners(self.plan)
        self.addCleanup(setattr, Component, "extra_from", None)
        for kind in ("pattern", "mirror", self.plan["ops"][0]["kind"]):
            steps = [op for op in self.plan["ops"] if op["kind"] == kind and op.get("instance", 1) == 1]
            if not steps:
                continue
            with self.subTest(kind):
                Component.extra_from = kind
                report = sys.modules[NAME + ".commands.constrain"].Report()
                for body, wanted in zip(self.finished_all(report=report), self.expected):
                    self.assertIn("relative=", self.build.check(body, wanted))
                names, extra = [entry["component"] for entry in self.plan["bodies"]], {}
                for op in steps:
                    extra[owner[op["output"]]] = extra.get(owner[op["output"]], 0) + 1
                self.assertEqual(sorted(report.problems), sorted("%s holds %d bodies, planned %d" % (
                    name, names.count(name) + more, names.count(name)) for name, more in extra.items()))

    def test_reports_the_step_that_failed(self):
        plan = dict(self.plan, ops=[dict(self.plan["ops"][0], kind="no such step")] + self.plan["ops"][1:])
        with self.assertRaisesRegex(self.build.BuildError, "^step 1, no such step at "):
            self.build.build(design(self.log), plan)

    def test_a_failed_step_leaves_the_other_components_to_finish(self):
        names = list(dict.fromkeys(entry["component"] for entry in self.plan["bodies"]))
        if len(names) < 2:
            self.skipTest("one component")
        owner = self.build.owners(self.plan)
        number = next(i for i, op in enumerate(self.plan["ops"]) if op["output"] and owner[op["output"]] == names[1])
        plan = dict(self.plan, ops=list(self.plan["ops"]))
        plan["ops"][number] = dict(plan["ops"][number], kind="no such step")
        failures = []
        built = self.build.build(design(self.log, plan), plan, failures)
        self.assertEqual(len(failures), 1)
        self.assertIn("%s: step %d, no such step" % (names[1], number + 1), failures[0])
        for entry in plan["bodies"]:
            self.assertEqual(entry["body"] in built, entry["component"] != names[1], entry)

    def test_a_wrong_point_fails_the_check(self):
        body = self.finished()
        body.wrong_point = True
        with self.assertRaisesRegex(self.build.BuildError, "points are wrong"):
            self.build.check(body, self.expected[0])

    def test_finds_the_mirrored_body_whatever_the_feature_lists(self):
        if not any(op["kind"] == "mirror" for op in self.plan["ops"]):
            self.skipTest("no mirror")
        for lists in ("both", "none"):
            with self.subTest(lists=lists):
                Component.mirror_lists = lists
                self.addCleanup(setattr, Component, "mirror_lists", "both")
                made, mirror = [], self.build.mirror

                def watched(component, source, frame, report):
                    """A later step may use the copy up, so each is looked at when it is made."""
                    made.append((source.solid, mirror(component, source, frame, report)))
                    self.assertIsInstance(made[-1][1].solid, gen("rt.checks").Mirrored)
                    self.assertIs(made[-1][1].solid.solid, made[-1][0])
                    return made[-1][1]

                with unittest.mock.patch.object(self.build, "mirror", watched):
                    self.build.build(design(self.log, self.plan), self.plan)
                self.assertEqual(len(made), sum(op["kind"] == "mirror" for op in self.plan["ops"]))

    def test_an_unclear_point_needs_a_clear_one_on_the_same_side(self):
        body, probes = self.finished(), self.expected[0]["probes"]
        side = [i for i, p in enumerate(probes)
                if (p["surface"], p["inside"]) == (probes[0]["surface"], probes[0]["inside"])]
        self.assertGreater(len(side), 1)
        body.asked, body.unclear = 0, {side[0]}
        self.assertEqual(self.build.check_points(body, probes), 1)
        body.asked, body.unclear = 0, set(side)
        with self.assertRaisesRegex(self.build.BuildError, "%d of %d points are wrong" % (len(side), len(probes))):
            self.build.check_points(body, probes)

    def test_a_free_form_face_is_judged_by_its_points(self):
        """A flat face that comes back as a free-form one, on its plane and then 0.01 mm off it."""
        body = self.finished()
        face = next(f for f in body.faces if f.geometry.kind == "plane" and len(f.edges) == 4)
        flat = self.build._surface(face)
        planned = [s for s in self.expected[0]["surfaces"] if self.build._matches(flat, s)]
        self.assertTrue(planned)
        normal = face.geometry.normal
        face.geometry = Cast("nurbs", objectType="adsk::core::NurbsSurface")
        self.assertTrue(any(self.build._matches(self.build._surface(face), s) for s in planned))
        for p in [v for v in face.vertices]:
            p.x, p.y, p.z = p.x + normal.x * 1e-3, p.y + normal.y * 1e-3, p.z + normal.z * 1e-3
        self.assertFalse(any(self.build._matches(self.build._surface(face), s) for s in planned))

    def test_one_check_reports_everything_that_is_wrong(self):
        body = self.finished()
        body.wrong_point = True
        gone = self.expected[0]["surfaces"][-1]
        body.faces[:] = [face for face in body.faces
                         if not self.build._matches(self.build._surface(face), gone)]
        with self.assertRaisesRegex(self.build.BuildError, "(?s)points are wrong.*no face for"):
            self.build.check(body, self.expected[0])

    def test_a_missing_face_fails_the_check(self):
        body = self.finished()
        gone = self.expected[0]["surfaces"][-1]
        body.faces[:] = [face for face in body.faces
                         if not self.build._matches(self.build._surface(face), gone)]
        with self.assertRaisesRegex(self.build.BuildError, "no face"):
            self.build.check(body, self.expected[0])


def piece(a, b, middle, length, **more):
    return dict({"a": a, "b": b, "middle": middle, "length": length}, **more)


class EdgeMatchTest(unittest.TestCase):
    """A quarter circle of radius 2 about (1, 1, 5) and a straight edge that runs on from it, seen from above."""

    UP = (0.0, 0.0, 1.0)

    def setUp(self):
        self.build = load_build([])
        turn = math.sqrt(2)
        self.arc = piece([3.0, 1.0, 5.0], [1.0, 3.0, 5.0], [1 + turn, 1 + turn, 5.0], math.pi, centre=[1.0, 1.0, 5.0],
                         radius=2.0, turn=1)
        self.line = piece([1.0, 3.0, 5.0], [-4.0, 3.0, 5.0], [-1.5, 3.0, 5.0], 5.0, inward=[0.0, -1.0, 0.0])

    def match(self, edges, planned):
        self.build.match_edges(edges, planned, gen("rt.r3").Vec(*self.UP))

    def reversed(self, planned):
        return Edge(dict(planned, a=planned["b"], b=planned["a"]), self.UP)

    def test_accepts_the_planned_edges_drawn_either_way(self):
        planned = [self.arc, self.line]
        self.match([Edge(p, self.UP) for p in planned], planned)
        self.match([self.reversed(p) for p in planned], planned)

    def test_accepts_a_whole_circle_planned_as_two_halves(self):
        halves = [piece([3.0, 1.0, 5.0], [-1.0, 1.0, 5.0], [1.0, 3.0, 5.0], 2 * math.pi, centre=[1.0, 1.0, 5.0],
                        radius=2.0, turn=1),
                  piece([-1.0, 1.0, 5.0], [3.0, 1.0, 5.0], [1.0, -1.0, 5.0], 2 * math.pi, centre=[1.0, 1.0, 5.0],
                        radius=2.0, turn=1)]
        edge = types.SimpleNamespace(length=0.4 * math.pi, pointOnEdge=Point3D(0.1, 0.3, 0.5), geometry=Cast(
            "circle", radius=0.2, center=Point3D(0.1, 0.1, 0.5)))
        self.match([edge], halves)
        with self.assertRaisesRegex(self.build.BuildError, "not planned"):
            self.match([edge], halves[:1])

    def test_a_free_form_edge_is_judged_by_its_ends_and_its_point(self):
        for planned in (self.arc, self.line):
            edge = Edge(planned, self.UP)
            edge.geometry = Cast("nurbs")
            self.match([edge], [planned])
            edge.pointOnEdge = Point3D(edge.pointOnEdge.x + 0.01, edge.pointOnEdge.y + 0.01, edge.pointOnEdge.z)
            with self.assertRaisesRegex(self.build.BuildError, "not planned"):
                self.match([edge], [planned])

    def test_refuses_the_other_way_round_the_circle(self):
        turn = math.sqrt(2)
        edge = Edge(dict(self.arc, middle=[1 - turn, 1 - turn, 5.0]), self.UP)
        with self.assertRaisesRegex(self.build.BuildError, "not planned"):
            self.match([edge], [self.arc])

    def test_refuses_a_shifted_edge(self):
        for planned in (self.arc, self.line):
            moved = {k: [planned[k][0], planned[k][1], planned[k][2] + 0.01] for k in ("a", "b", "middle")}
            with self.subTest(piece=planned), self.assertRaisesRegex(self.build.BuildError, "not planned"):
                self.match([Edge(dict(planned, **moved), self.UP)], [planned])

    def test_refuses_a_missing_edge(self):
        with self.assertRaisesRegex(self.build.BuildError, "mm long"):
            self.match([Edge(self.arc, self.UP)], [self.arc, self.line])


class RoundFaceTest(unittest.TestCase):
    def test_a_hole_seen_only_between_wider_cuts_is_listed(self):
        """A hole of radius 1.3 through a block, whose wall is cut away at every height sampled by share."""
        checks = gen("rt.checks")

        def prism(low, high, points, curves, region):
            return checks.Prism({"frame": {"origin": [0, 0, low], "u": [1, 0, 0], "v": [0, 1, 0]},
                                 "start": 0.0, "up": high - low, "down": 0.0,
                                 "sketch": {"points": points, "curves": curves}, "regions": [[region, []]]})

        def box(low, high, half):
            corners = [[-half, -half], [half, -half], [half, half], [-half, half]]
            return prism(low, high, corners, [["line", i, (i + 1) % 4, False] for i in range(4)], [0, 1, 2, 3])

        hole = prism(0, 10, [[0, 0]], [["circle", 0, 1.3]], [0])
        solid = checks.Cut(box(0, 10, 9), hole)
        for middle in (2.3, 5.0, 8.1):
            solid = checks.Cut(solid, box(middle - 0.5, middle + 0.5, 3))
        listed = checks.body_checks(solid)[1]
        self.assertEqual([s["radius"] for s in listed if s["kind"] == "cylinder"], [1.3])
        for middle in (0.9, 3.6, 6.6, 9.3):
            solid = checks.Cut(solid, box(middle - 1.2, middle + 1.2, 3))
        self.assertEqual([s for s in checks.body_checks(solid)[1] if s["kind"] == "cylinder"], [])


class SketchConstraintTest(unittest.TestCase):
    """Every sketch of every recorded size, from the constraints the Fusion half adds: nothing free, nothing spare."""

    def setUp(self):
        self.build = load_build([])
        self.constrain = sys.modules[NAME + ".commands.constrain"]

    def drawn(self, op, report):
        sections = op.get("sections") or ([op] if "sketch" in op else [])
        return [self.build.draw(Component([]), section, report)[0] for section in sections]

    def check_all(self, plan):
        report, sketches = self.constrain.Report(), []
        for step, op in enumerate(plan["ops"]):
            for drawing in self.drawn(op, report):
                self.assertEqual(freedom(drawing), (0, 0), "step %d, (free, spare)" % (step + 1))
                self.assertEqual(drawing.sketchDimensions.repeated, [], "step %d" % (step + 1))
                sketches.append(drawing)
        self.assertEqual(report.problems, [])
        self.assertEqual((report.sketches, report.full), (len(sketches), len(sketches)))
        self.assertTrue(sketches)
        return sketches

    def test_every_sketch_is_fully_constrained(self):
        for record in records():
            with self.subTest(size=record["params"]):
                self.check_all(plan_for(record["params"])[0])

    def test_whichever_way_the_sketch_axes_run(self):
        plan = plan_for(records()[0]["params"])[0]
        kept = dict(PLANES)
        self.addCleanup(PLANES.update, kept)
        for name, (u, v) in kept.items():
            PLANES[name] = (v, tuple(-c for c in u))
        self.check_all(plan)

    @staticmethod
    def distance(row):
        return row[0] in ("h", "v") and abs(row[3]) > 1e-9

    def sketch_with(self, rows):
        """The plan's first sketch that has a distance, with its constraints changed by rows, drawn."""
        plan = plan_for(records()[0]["params"])[0]
        op = next(op for op in plan["ops"] if "sketch" in op and any(map(self.distance, op["sketch"]["constraints"])))
        op = dict(op, sketch=dict(op["sketch"], constraints=rows(list(op["sketch"]["constraints"]))))
        report = self.constrain.Report()
        drawing, = self.drawn(op, report)
        return drawing, report

    def test_the_stand_in_refuses_what_fusion_refused(self):
        """A rectangle with each corner held by two distances. In Fusion the second corner's vertical distance and the
        last one's horizontal distance were refused; the repeats of a later distance were not."""
        sketch, far = Sketch("xy"), Point3D(0, 0, 0)
        refused = []
        for name, (x, y) in {"1": (-7.4, -10.35), "2": (7.4, -10.35), "3": (7.4, 2.94), "4": (-7.4, 2.94)}.items():
            for way in ("horizontal", "vertical"):
                try:
                    sketch.sketchDimensions.addDistanceDimension(sketch.originPoint, Point3D(x, y, 0), way, far)
                except RuntimeError:
                    refused.append(name + way[0])
        self.assertEqual(refused, ["2v", "4h"])

    def test_a_missing_constraint_is_reported(self):
        drawing, report = self.sketch_with(lambda rows: rows[1:])
        self.assertEqual(freedom(drawing), (1, 0))
        self.assertEqual(report.full, 0)
        self.assertIn("not fully constrained", report.problems[0])

    def test_a_spare_constraint_is_noticed_here(self):
        drawing, report = self.sketch_with(lambda rows: rows + rows[:1])
        refused = [one for one in report.problems if "OVER_CONSTRAINTS" in one]
        self.assertEqual((freedom(drawing)[0], freedom(drawing)[1] + len(refused)), (0, 1))

    def test_a_refused_constraint_does_not_stop_the_build(self):
        refuse = lambda *args: (_ for _ in ()).throw(RuntimeError("3 : over constrained"))
        original, Sizes.addDistanceDimension = Sizes.addDistanceDimension, refuse
        self.addCleanup(setattr, Sizes, "addDistanceDimension", original)
        _, report = self.sketch_with(lambda rows: rows)
        self.assertIn("over constrained", report.problems[0])
        self.assertIn("not fully constrained", report.problems[-1])

    def test_a_dimension_that_measures_something_else_is_reported(self):
        def longer(rows):
            at = next(i for i, row in enumerate(rows) if self.distance(row))
            return rows[:at] + [rows[at][:-1] + [rows[at][-1] * 1.5]] + rows[at + 1:]

        _, report = self.sketch_with(longer)
        self.assertIn("measures", report.problems[0])

    def test_an_origin_point_off_the_plane_is_reported(self):
        made = Sketch.__init__

        def off_plane(drawing, *args):
            made(drawing, *args)
            drawing.originPoint = Point3D(0.0, 0.0, 1.0)

        Sketch.__init__ = off_plane
        self.addCleanup(setattr, Sketch, "__init__", made)
        _, report = self.sketch_with(lambda rows: rows)
        self.assertIn("off its plane", report.problems[0])
        self.assertIn("not fully constrained", report.problems[1])

    def refusing(self, refuse):
        """Draws the first sketch of the plan that lines points up, in a Fusion that refuses line-ups by the rule."""
        for name in ("addVerticalPoints", "addHorizontalPoints"):
            original = getattr(Rules, name)

            def add(rules, a, b, original=original):
                if refuse(a, b):
                    raise RuntimeError("3 : VCS_SKETCH_OVER_CONSTRAINTS")
                return original(rules, a, b)

            setattr(Rules, name, add)
            self.addCleanup(setattr, Rules, name, original)
        points = [[0.0, 0.0], [1.0, 1.0], [3.0, 1.0], [3.0, 2.0], [1.0, 2.0]]
        pairs = [[kind, 0, i, points[i][k]] for i in range(1, 5) for k, kind in enumerate("hv")]
        op = {"at": "here", "frame": {"origin": [0.0, 0.0, 0.0], "u": [1.0, 0.0, 0.0], "v": [0.0, 1.0, 0.0]},
              "sketch": {"points": points, "constraints": pairs,
                         "curves": [["line", i, i % 4 + 1, False] for i in range(1, 5)]}}
        report = self.constrain.Report()
        return self.build.draw(Component([]), op, report)[0], report

    def test_a_line_up_refused_once_is_made_later(self):
        asked = []

        def first_time(a, b):
            asked.append(b)
            return asked.count(b) == 1

        drawing, report = self.refusing(first_time)
        self.assertEqual((freedom(drawing), report.problems), ((0, 0), []))

    def test_a_point_that_cannot_be_lined_up_gets_a_distance_from_another(self):
        drawing, report = self.refusing(lambda a, b: True)
        self.assertEqual((freedom(drawing), report.problems), ((0, 0), []))
        self.assertEqual(drawing.sketchDimensions.repeated, [])

    def test_a_point_that_fusion_will_not_hold_at_all_is_reported(self):
        original, asked = Sizes.addDistanceDimension, []

        def from_the_origin_only(sizes, a, *rest):
            if a is not sizes.drawing.originPoint:
                asked.append(a)
                raise RuntimeError("3 : over constrained")
            return original(sizes, a, *rest)

        Sizes.addDistanceDimension = from_the_origin_only
        self.addCleanup(setattr, Sizes, "addDistanceDimension", original)
        _, report = self.refusing(lambda a, b: True)
        self.assertTrue(asked)
        self.assertIn("refused lining up two points", report.problems[0])
        self.assertIn("not fully constrained", report.problems[-1])

    def test_an_unknown_constraint_is_reported(self):
        _, report = self.sketch_with(lambda rows: rows + [["no such rule", 0]])
        self.assertIn("no Fusion call", report.problems[0])


def typed(mm):
    """The value in cm that Fusion holds for a length typed in mm. A Fusion run showed that it multiplies by 0.1, which
    makes 14 mm 1.4000000000000001 cm, where dividing by 10 makes it 1.4."""
    return mm * 0.1


class DialogTest(unittest.TestCase):
    """The dialog shows the model's own settings and nothing else."""

    def test_only_the_settings_of_the_model(self):
        load_build([])
        sys.modules.pop(NAME + ".commands.dialog", None)
        dialog = __import__(NAME + ".commands.dialog", fromlist=["dialog"])
        added = []

        class Inputs:
            def __getattr__(self, call):
                if not call.startswith("add"):
                    raise AttributeError(call)

                def add(name, *rest):
                    added.append(name)
                    return types.SimpleNamespace(listItems=types.SimpleNamespace(add=lambda *item: None))
                return add

        dialog.add_inputs(Inputs(), "Build: 0123456789ab")
        model = gen("model")
        presets = ["preset_values"] if model.PRESETS else []
        self.assertEqual(added, presets + [field["name"] for field in model.FIELDS] + ["status", "build"])
        for preset in model.PRESETS:
            self.assertEqual(sorted(preset["values"]), sorted(field["name"] for field in model.FIELDS))

    def test_what_the_dialog_reads(self):
        """With a preset's values in its fields, the plan's input check passes and the recorded volumes are found."""
        load_build([])
        sys.modules.pop(NAME + ".commands.dialog", None)
        dialog = __import__(NAME + ".commands.dialog", fromlist=["dialog"])
        model, core = gen("model"), sys.modules["adsk.core"]
        for name in ("ValueCommandInput", "DropDownCommandInput"):
            if not hasattr(core, name):
                setattr(core, name, types.SimpleNamespace())
            if not hasattr(getattr(core, name), "cast"):
                getattr(core, name).cast = lambda item: item
        def read(chosen, in_cm):
            fields = {name: types.SimpleNamespace(isValidExpression=True, value=None if isinstance(value, str) else
                                                  in_cm(value), selectedItem=types.SimpleNamespace(name=value))
                      for name, value in chosen.items()}
            return dialog.read_values(types.SimpleNamespace(itemById=fields.get))

        for preset in model.PRESETS:
            # A picked preset sets the value in cm; the dialog's first values and typed ones go through Fusion's units.
            for in_cm in (lambda mm: mm / 10, typed):
                values, error = read(preset["values"], in_cm)
                self.assertEqual(error, "")
                with self.subTest(preset["label"]):
                    self.assertEqual({name: values[name] for name in preset["values"]}, preset["values"])
                    self.assertEqual(len(gen()._recorded_volumes(values)), len(plan_for(values)[0]["bodies"]))
        # Every recorded size the dialog can ask for, among them the limits, comes back as the number that was typed.
        for record in records():
            if model.TEST_ENTRY and record["params"].get(model.TEST_ENTRY):
                continue
            chosen = {field["name"]: record["params"][field["name"]] for field in model.FIELDS}
            with self.subTest(size=chosen):
                values, error = read(chosen, typed)
                self.assertEqual(error, "")
                self.assertEqual({name: values[name] for name in chosen}, chosen)


class FailureMessageTest(unittest.TestCase):
    """A failed command must show its error in a message box and tell Fusion to undo it."""

    def setUp(self):
        self.log = []
        load_build(self.log)
        # The kit and the stand-in Application are new each time, so the command must be loaded again too.
        sys.modules.pop(NAME + ".commands.command", None)
        self.command = __import__(NAME + ".commands.command", fromlist=["command"])
        self.command.build_label = "Build: 0123456789ab"
        self.command.dialog = types.SimpleNamespace(read_values=lambda inputs: ({}, ""))
        self.command.entry = types.SimpleNamespace(plan=lambda values: ({"bodies": []}, []))
        self.command.app.activeProduct = object()
        self.args = types.SimpleNamespace(executeFailed=False, executeFailedMessage="", command=types.SimpleNamespace(
            commandInputs=None))

    def failed_with(self, message):
        self.command.execute(self.args)
        self.assertTrue(self.args.executeFailed)
        self.assertEqual(self.args.executeFailedMessage, message)
        shown, = self.command.ui.shown
        self.assertIn(message, shown)
        self.assertIn("Build: 0123456789ab", shown)
        self.assertIn("log Traceback", self.log)

    def test_a_failed_step(self):
        def fail(*args):
            raise self.command.build.BuildError("step 73, chamfer at edgefinish.Chamfer: invalid")

        self.command.build = types.SimpleNamespace(build=fail, BuildError=self.command.build.BuildError)
        self.failed_with("step 73, chamfer at edgefinish.Chamfer: invalid")

    def test_a_wrong_input(self):
        self.command.dialog.read_values = lambda inputs: (None, "Width: invalid value")
        self.failed_with("Width: invalid value")

    def test_no_design(self):
        self.command.app.activeProduct = None
        self.failed_with("Open a Fusion design first.")

    def test_a_loose_sketch_is_shown(self):
        def build(design, plan, failures, sketches):
            sketches.problems.append("sketch 1 for x.go:1: not fully constrained, free: point 2")
            return {}

        self.command.build = types.SimpleNamespace(build=build, check=None, BuildError=self.command.build.BuildError)
        self.command.execute(self.args)
        self.assertFalse(self.args.executeFailed)
        shown, = self.command.ui.shown
        self.assertIn("sketch 1 for x.go:1: not fully constrained", shown)

    def test_a_body_too_many_is_shown(self):
        """The whole build, where the last component ends up with one body more than planned."""
        plan, expected = plan_for(records()[0]["params"])
        name = plan["bodies"][-1]["component"]
        planned = sum(entry["component"] == name for entry in plan["bodies"])
        self.command.entry = types.SimpleNamespace(plan=lambda values: (plan, expected))
        self.enterContext(unittest.mock.patch.object(self.command.build, "check"))
        self.command.app.activeProduct = design(self.log, plan)
        self.command.execute(self.args)
        self.assertEqual(self.command.ui.shown, [])
        made, step = [], self.command.build._step

        def one_more(tree, bodies, owner, op, report):
            step(tree, bodies, owner, op, report)
            if owner == name and not made:
                made.append(Body(bodies[op["output"]].solid))
                tree.parts[owner].component.bodies.append(made[0])

        self.command.app.activeProduct = design(self.log, plan)
        with unittest.mock.patch.object(self.command.build, "_step", one_more):
            self.command.execute(self.args)
        self.assertFalse(self.args.executeFailed)
        shown, = self.command.ui.shown
        self.assertIn("built and kept", shown)
        self.assertIn("%s holds %d bodies, planned %d" % (name, planned + 1, planned), shown)

    def test_every_wrong_body_is_named(self):
        def check(body, wanted, label):
            raise self.command.build.BuildError("%s: first\n%s: second" % (label, label))

        bodies = [{"body": 1, "component": "Levers"}, {"body": 2, "component": "Levers"}]
        self.command.entry = types.SimpleNamespace(plan=lambda values: ({"bodies": bodies}, ["Levers", "Nuts"]))
        self.command.build = types.SimpleNamespace(build=lambda *args: {1: None, 2: None}, check=check,
                                                   BuildError=self.command.build.BuildError)
        self.command.execute(self.args)
        # The model is there, so it stays.
        self.assertFalse(self.args.executeFailed)
        shown, = self.command.ui.shown
        for line in ("built and kept", "Levers body 1 of 2: first", "Levers body 1 of 2: second",
                     "Levers body 2 of 2: second", "Build: 0123456789ab"):
            self.assertIn(line, shown)

    def test_a_failed_step_and_a_wrong_body_undo_the_build(self):
        def build(design, plan, failures, sketches):
            failures.append("Nuts: step 9 failed")
            return {1: None}

        def check(body, wanted, label):
            raise self.command.build.BuildError("%s: a face" % label)

        bodies = [{"body": 1, "component": "Levers"}, {"body": 2, "component": "Nuts"}]
        self.command.entry = types.SimpleNamespace(plan=lambda values: ({"bodies": bodies}, [None, None]))
        self.command.build = types.SimpleNamespace(build=build, check=check, BuildError=self.command.build.BuildError)
        self.failed_with("Nuts: step 9 failed\nLevers body 1 of 1: a face")

    def test_a_long_list_is_cut_in_the_box_and_whole_in_the_log(self):
        self.command.show("Wrong.", ["line %d" % n for n in range(100)])
        shown, = self.command.ui.shown
        self.assertIn("line 29\n... and 70 more", shown)
        self.assertNotIn("line 30", shown)

    def test_a_finished_build_shows_nothing(self):
        self.command.build = types.SimpleNamespace(build=lambda *args: {}, check=None,
                                                   BuildError=self.command.build.BuildError)
        self.command.execute(self.args)
        self.assertFalse(self.args.executeFailed)
        self.assertEqual(self.command.ui.shown, [])


if __name__ == "__main__":
    unittest.main()
