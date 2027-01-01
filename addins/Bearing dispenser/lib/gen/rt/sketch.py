# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""Sketches without a solver.

Points stay where the model creates them. solve() proves that the Go solver would have left them there too, at the size
being built, and refuses any sketch it has no proof for. It has two rules.

Rule 1: the sketch is one a recorded build solved, constraint for constraint and number for number. Go accepted it.

Rule 2: every point can be placed in turn.

- the only constraints are horizontal and vertical distances from the origin, one radius for each circle, and each arc's
  own rule that its ends lie equally far from its centre;
- every point has one distance of each kind, except one end of each arc. That end has a single distance, and the arc
  gives its other coordinate once the arc's other points are placed.

Each equation then fixes one new unknown, with a factor of 1 for a distance or a radius and at least 0.7 for an arc, so
nothing is free, redundant or in conflict.
"""

import math

from . import GoError, outline
from .r3 import Frame, Vec

FULLY_CONSTRAINED = "fully constrained"
RESIDUAL_LIMIT = 1e-10
# One over the product of the sizes of the equations and their inverse never exceeds the ratio of smallest to largest
# singular value. The Go solver refuses a ratio below 4e-5.
CONDITION_LIMIT = 1e-3
CLOSE_LIMIT = 1e-6
SAME_LIMIT = 1e-12
# An arc's rule gives the larger of its end's two offsets from the centre, which is at least 0.707 of the radius.
ARC_FACTOR = 0.7
# The data() of every sketch the recorded builds solved, for rule 1. The add-in's entry sets it when it loads.
RECORDED = []


class Point:
    def __init__(self, index, x, y):
        self.index, self.x, self.y = index, x, y


class Line:
    def __init__(self, index, start, end):
        self.index, self.start, self.end = index, start, end
        self.construction = False


class Circle:
    def __init__(self, index, center, radius):
        self.index, self.center, self.radius = index, center, radius
        self.construction = False


class Arc:
    """Counter-clockwise from start to end about the centre."""

    def __init__(self, index, center, start, end):
        self.index, self.center, self.start, self.end = index, center, start, end
        self.construction = False

    def samples(self, steps=64):
        """Points along the arc, from start to end."""
        cx, cy = self.center.x, self.center.y
        radius = math.hypot(self.start.x - cx, self.start.y - cy)
        begin = math.atan2(self.start.y - cy, self.start.x - cx)
        sweep = (math.atan2(self.end.y - cy, self.end.x - cx) - begin) % (2 * math.pi)
        return [(cx + radius * math.cos(begin + sweep * i / steps), cy + radius * math.sin(begin + sweep * i / steps))
                for i in range(steps + 1)]


class Polygon:
    def __init__(self, center, vertices, sides, spokes):
        self.center, self.vertices, self.sides, self.spokes = center, vertices, sides, spokes


class Relation:
    """A constraint other than a distance from the origin. Only rule 1 accepts a sketch that has one."""

    def __init__(self, kind, items, value=None):
        self.kind, self.items, self.value = kind, items, value

    def data(self):
        return [self.kind] + [i.index for i in self.items] + ([] if self.value is None else [self.value])


def new_coincident(a, b):
    return Relation("coincident", (a, b))


def new_horizontal(line):
    return Relation("horizontal", (line,))


def new_vertical(line):
    return Relation("vertical", (line,))


def new_radius(curve, value):
    return Relation("radius", (curve,), value)


def new_point_on_line(point, line):
    return Relation("pointonline", (point, line))


def new_distance(a, b, value):
    return Relation("distance", (a, b), value)


def new_distance_point_line(point, line, value):
    return Relation("pointline", (point, line), value)


def new_diameter(circle, value):
    return Relation("diameter", (circle,), value)


def new_angle(a, b, degrees):
    return Relation("angle", (a, b), math.radians(degrees))


class Distance:
    def __init__(self, kind, start, end, value):
        self.kind, self.start, self.end, self.value = kind, start, end, value

    def data(self):
        return [self.kind, self.start.index, self.end.index, self.value]

    def residual(self):
        if self.kind == "h":
            return self.end.x - self.start.x - self.value
        return self.end.y - self.start.y - self.value


def new_horizontal_distance(start, end, value):
    return Distance("h", start, end, value)


def new_vertical_distance(start, end, value):
    return Distance("v", start, end, value)


class Plane:
    def __init__(self, frame):
        self.frame = frame


class World:
    def yz(self):
        return Plane(Frame(Vec(), Vec(0.0, 1.0, 0.0), Vec(0.0, 0.0, 1.0)))

    def create_offset_plane(self, base, distance):
        frame = base.frame
        return Plane(Frame(frame.o.add(frame.normal().scale(distance)), frame.du, frame.dv)), None

    def xy(self):
        return Plane(Frame(Vec(), Vec(1.0, 0.0, 0.0), Vec(0.0, 1.0, 0.0)))

    def xz(self):
        return Plane(Frame(Vec(), Vec(1.0, 0.0, 0.0), Vec(0.0, 0.0, 1.0)))

    def create_plane_from_frame(self, frame):
        return Plane(frame), None

    def create_sketch(self, plane):
        return Sketch(plane), None


def new_world():
    return World()


class Profile:
    def __init__(self, outer, holes, area, valid=True):
        self.outer, self.holes, self.area, self.valid = outer, holes, area, valid
        # The curves of the outer loop. Sketch.profiles fills it in.
        self.entities = []


class VerificationReport:
    def __init__(self, status, problem):
        self.status, self.problem = status, problem
        self.dof = 0
        self.redundant = []
        self.conflicts = []

    def check(self):
        return None if self.status == FULLY_CONSTRAINED else GoError(self.problem)


class Sketch:
    def __init__(self, plane):
        self.plane = plane
        self.points = [Point(0, 0.0, 0.0)]
        self.curves = []
        self.constraints = []

    def origin(self):
        return self.points[0]

    def create_point(self, x, y):
        point = Point(len(self.points), x, y)
        self.points.append(point)
        return point

    def create_line(self, start, end):
        line = Line(len(self.curves), start, end)
        self.curves.append(line)
        return line

    def create_arc(self, center, start, end):
        arc = Arc(len(self.curves), center, start, end)
        self.curves.append(arc)
        # The sketch itself holds the ends at one distance from the centre.
        self.constraints.append(Relation("arc", ()))
        return arc

    def create_circle(self, center, radius):
        circle = Circle(len(self.curves), center, radius)
        self.curves.append(circle)
        return circle

    def create_polygon(self, cx, cy, n, r):
        """The same points, lines and constraints, in the same order, as the Go sketch makes."""
        if n < 3:
            return None, GoError("sketch: invalid shape")
        center = self.create_point(cx, cy)
        vertices = [self.create_point(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n))
                    for i in range(n)]
        sides, spokes = [], []
        for i in range(n):
            sides.append(self.create_line(vertices[i], vertices[(i + 1) % n]))
            spoke = self.create_line(center, vertices[i])
            spoke.construction = True
            spokes.append(spoke)
        for i in range(1, n):
            self.add_constraint(Relation("equal", (sides[0], sides[i])), Relation("equal", (spokes[0], spokes[i])))
        return Polygon(center, vertices, sides, spokes), None

    def recorded(self):
        return self._match() is not None

    def _match(self):
        """The recorded sketch with exactly this one's points, constraints and curves, or None."""
        core = self._core()
        return next((known for known in RECORDED
                     if _same(core, {k: v for k, v in known.items() if k != "regions"})), None)

    def add_constraint(self, *constraints):
        self.constraints.extend(constraints)

    def problem(self):
        """Why the no-solver rule does not hold for this sketch, or an empty string."""
        for point in self.points:
            if not (math.isfinite(point.x) and math.isfinite(point.y)):
                return "a point is not finite"
        if self.recorded():
            return ""
        given, radii = {}, {}
        for c in self.constraints:
            if isinstance(c, Relation) and c.kind == "arc":
                continue
            if isinstance(c, Relation) and c.kind == "radius" and isinstance(c.items[0], Circle):
                if c.items[0].index in radii:
                    return "a circle with two radii"
                radii[c.items[0].index] = c
                continue
            if not isinstance(c, Distance) or c.start is not self.origin() or c.end is self.origin():
                return "a distance that does not run from the origin to a point"
            key = (c.kind, c.end.index)
            if key in given:
                return "a point with two distances in one direction"
            given[key] = c
        for point in self.points[1:]:
            if ("h", point.index) not in given and ("v", point.index) not in given:
                return "a point without a horizontal and a vertical distance"
        arcs = [c for c in self.curves if isinstance(c, Arc)]
        if len(arcs) != sum(1 for c in self.constraints if isinstance(c, Relation) and c.kind == "arc"):
            return "an arc without its own rule"
        if any(isinstance(c, Circle) and c.index not in radii for c in self.curves):
            return "a circle without a radius"
        problem, size, inverse = self._place(given, arcs)
        if problem:
            return problem
        # A radius holds its own unknown and no other: one more equation of size 1, with an inverse of 1.
        size, inverse = size + len(radii), inverse + len(radii)
        residual = math.sqrt(sum(c.residual() ** 2 for c in given.values()) + sum(_uneven(a) ** 2 for a in arcs)
                             + sum((c.items[0].radius - c.value) ** 2 for c in radii.values()))
        if not residual <= RESIDUAL_LIMIT:
            return "a distance does not match its point (residual %g)" % residual
        if size and 1.0 / math.sqrt(size * inverse) < CONDITION_LIMIT:
            return "too close to losing a constraint"
        return self.shape_problem()

    def _place(self, given, arcs):
        """Places every point in turn: (why it cannot, sum of squares of the equations, and of their inverse)."""
        # What each placed coordinate takes from each equation, as {equation: factor}.
        placed = {key: {key: 1.0} for key in given}
        placed[("h", 0)] = placed[("v", 0)] = {}
        size, waiting = float(len(given)), list(arcs)

        def missing(point):
            return [kind for kind in "hv" if (kind, point.index) not in placed]

        while waiting:
            later = []
            for arc in waiting:
                free = [(end, kind) for end in (arc.start, arc.end) for kind in missing(end)]
                if not free:
                    return "an arc whose points all have both distances", 0.0, 0.0
                if len(free) > 1 or missing(arc.center):
                    later.append(arc)
                    continue
                (end, kind), other = free[0], arc.end if free[0][0] is arc.start else arc.start
                radius = math.hypot(other.x - arc.center.x, other.y - arc.center.y)
                if not radius > CLOSE_LIMIT:
                    return "an arc without a radius", 0.0, 0.0
                # The far end moves the radius by the first pair, the placed end by the second.
                far = {"h": (end.x - arc.center.x) / radius, "v": (end.y - arc.center.y) / radius}
                near = {"h": (other.x - arc.center.x) / radius, "v": (other.y - arc.center.y) / radius}
                if not abs(far[kind]) >= ARC_FACTOR:
                    return "an arc's end held in the wrong direction", 0.0, 0.0
                fixed = "v" if kind == "h" else "h"
                taken = {("arc", arc.index): -1.0 / far[kind]}
                for factor, key in ((near["h"], ("h", other.index)), (near["v"], ("v", other.index)),
                                    (far["h"] - near["h"], ("h", arc.center.index)),
                                    (far["v"] - near["v"], ("v", arc.center.index)),
                                    (-far[fixed], (fixed, end.index))):
                    for equation, share in placed[key].items():
                        taken[equation] = taken.get(equation, 0.0) + factor * share / far[kind]
                placed[(kind, end.index)] = taken
                size += 2.0 + (far["h"] - near["h"]) ** 2 + (far["v"] - near["v"]) ** 2
            if len(later) == len(waiting):
                return "arcs without a horizontal and a vertical distance to start from", 0.0, 0.0
            waiting = later
        for point in self.points:
            if missing(point):
                return "a point without a horizontal and a vertical distance", 0.0, 0.0
        return "", size, sum(share ** 2 for taken in placed.values() for share in taken.values())

    def shape_problem(self):
        """Refuses points or curves that almost coincide, and curves that cross."""
        for i, a in enumerate(self.points):
            for b in self.points[i + 1:]:
                if math.hypot(a.x - b.x, a.y - b.y) < CLOSE_LIMIT and (a.index or self._uses(a)):
                    return "two points closer than %g mm" % CLOSE_LIMIT
        if any(isinstance(c, Circle) and not c.radius > CLOSE_LIMIT for c in self.curves):
            return "a circle without a size"
        return outline.problem(self.curves, CLOSE_LIMIT)

    def _uses(self, point):
        return any(isinstance(c, (Line, Arc)) and (point is c.start or point is c.end) for c in self.curves)

    def solve(self, ctx):
        problem = self.problem()
        if problem:
            return None, GoError("unsupported sketch at this size: " + problem)
        return None, None

    def verify(self, ctx):
        problem = self.problem()
        return VerificationReport("unverified" if problem else FULLY_CONSTRAINED, problem)

    def profiles(self):
        regions = self._regions()
        for region in regions:
            region.entities = [self.curves[n] for n in region.outer]
        return regions

    def _regions(self):
        """The closed regions of the line graph, each with its outer loop and holes as curve numbers. With an arc in
        it, or with a circle in a sketch no record has, the regions are the ones Go found in the same recorded sketch,
        or the insides of outlines that lie apart."""
        arcs = any(isinstance(c, Arc) for c in self.curves)
        if arcs or any(isinstance(c, Circle) for c in self.curves):
            known = self._match()
            if known is None:
                return self._outlines()
        if arcs:
            return [Profile(list(outer), [list(h) for h in holes], 0.0) for outer, holes in known["regions"]]
        leaving = {}
        bounding = [c for c in self.curves if isinstance(c, Line) and not c.construction]
        for c in bounding:
            for a, b in ((c.start, c.end), (c.end, c.start)):
                leaving.setdefault(a.index, []).append((math.atan2(b.y - a.y, b.x - a.x), b.index, c.index))
        for out in leaving.values():
            out.sort()
        seen, loops = set(), []
        for c in bounding:
            for start in ((c.start.index, c.end.index, c.index), (c.end.index, c.start.index, c.index)):
                if start in seen:
                    continue
                edge, curves, corners = start, [], []
                while edge not in seen:
                    seen.add(edge)
                    a, b, number = edge
                    curves.append(number)
                    corners.append(self.points[a])
                    out = leaving[b]
                    back = next(i for i, e in enumerate(out) if e[1] == a and e[2] == number)
                    _, after, following = out[(back - 1) % len(out)]
                    edge = (b, after, following)
                loops.append((curves, corners, _area(corners)))
        regions = [Profile(curves, [], area) for curves, _, area in loops if area > 0]
        shapes = [corners for _, corners, area in loops if area > 0]
        # A negative loop is the outside of a connected part; it is a hole of the smallest region around it.
        for curves, corners, area in loops:
            if area >= 0:
                continue
            around = [i for i, shape in enumerate(shapes)
                      if not set(p.index for p in shape) & set(p.index for p in corners)
                      and _contains(shape, corners[0])]
            if around:
                host = min(around, key=lambda i: regions[i].area)
                regions[host].holes.append(curves)
        # A circle bounds a disc, and is a hole of the smallest polygon region around its centre.
        for circle in (c for c in self.curves if isinstance(c, Circle) and not c.construction):
            area = math.pi * circle.radius ** 2
            around = [i for i, shape in enumerate(shapes) if _contains(shape, circle.center)]
            if around:
                regions[min(around, key=lambda i: regions[i].area)].holes.append([circle.index])
            regions.append(Profile([circle.index], [], area))
        return regions

    def _outlines(self):
        """The region inside each loop of lines and arcs and then each circle, in Go's order. They must all lie apart.
        solve() has refused curves that meet anywhere but at their shared ends."""
        curves = sorted((c for c in self.curves if not c.construction), key=lambda c: isinstance(c, Circle))
        joined = {}
        for c in curves:
            if isinstance(c, Circle):
                continue
            for a, b in ((c.start, c.end), (c.end, c.start)):
                joined.setdefault(a.index, []).append((c, b))
        if any(len(out) != 2 for out in joined.values()):
            raise GoError("unsupported sketch at this size: curves that are not closed outlines")
        out, loops, taken = [], [], set()
        for c in curves:
            if c.index in taken:
                continue
            region = (Profile([c.index], [], math.pi * c.radius ** 2) if isinstance(c, Circle)
                      else self._outline(c, joined))
            taken.update(region.outer)
            out.append(region)
            loops.append([self.curves[n] for n in region.outer])
        for a in loops:
            at = a[0].center if isinstance(a[0], Circle) else a[0].start
            for b in loops:
                # The outlines do not cross, so one point of a tells for all of it. A circle's centre can lie in an
                # outline inside the circle, which the circle's own turn refuses.
                if a is not b and outline.within(b, (at.x, at.y)):
                    raise GoError("unsupported sketch at this size: an outline inside another")
        return out

    def _outline(self, first, joined):
        """The region inside the loop of lines and arcs that the first one is part of."""
        order, area, at, through = [], 0.0, first.start, first
        while not order or through is not first:
            order.append(through.index)
            after = through.end if at is through.start else through.start
            area += (at.x * after.y - after.x * at.y) / 2
            if isinstance(through, Arc):
                area += outline.Bow(through).bulge() * (1 if at is through.start else -1)
            at, through = after, next(c for c, _ in joined[after.index] if c is not through)
        return Profile(order, [], abs(area))

    def data(self, frame=None):
        """The sketch as plain numbers, in the shape the records use."""
        return dict(self._core(), regions=sorted(region_key(r.outer, r.holes) for r in self.profiles()))

    def _core(self):
        return {
            "points": [[p.x, p.y] for p in self.points],
            "constraints": [c.data() for c in self.constraints],
            "curves": [["circle", c.center.index, c.radius] if isinstance(c, Circle)
                       else ["arc", c.center.index, c.start.index, c.end.index] if isinstance(c, Arc)
                       else ["line", c.start.index, c.end.index, c.construction] for c in self.curves],
        }


def region_key(outer, holes):
    return [sorted(set(outer)), sorted(sorted(set(h)) for h in holes)]


# Constraints and curves whose last item is a size.
SIZED = ("h", "v", "distance", "radius", "pointline", "diameter", "angle", "circle")


def _joins(rows):
    return [list(row[:-1]) if row[0] in SIZED else list(row) for row in rows]


def _joins_at_any_size(data):
    """The joins of the constraints. An arc's end that has one distance from the origin may have either: the gallery
    takes the one across the arc, and at 45 degrees rounding decides which that is. _place refuses a wrong one."""
    joins = _joins(data["constraints"])
    ends = {end for curve in data["curves"] if curve[0] == "arc" for end in curve[2:4]}
    held = [row[2] if row[0] in ("h", "v") and row[1] == 0 else None for row in joins]
    return [["h or v", 0, end] if end in ends and held.count(end) == 1 else row for row, end in zip(joins, held)]


def structure(data):
    """What must not change with size: how points, constraints, curves and regions are joined."""
    return (len(data["points"]),
            _joins_at_any_size(data),
            _joins(data["curves"]),
            sorted(region_key(outer, holes) for outer, holes in data["regions"]))


def _same(a, b):
    if isinstance(a, dict):
        return sorted(a) == sorted(b) and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return isinstance(b, (list, tuple)) and len(a) == len(b) and all(map(_same, a, b))
    if isinstance(a, (str, bool)):
        return a == b
    return not isinstance(b, (str, list, dict)) and abs(a - b) <= SAME_LIMIT


def _area(corners):
    return sum(a.x * b.y - b.x * a.y for a, b in zip(corners, corners[1:] + corners[:1])) / 2


def _contains(shape, point):
    inside = False
    for a, b in zip(shape, shape[1:] + shape[:1]):
        if (a.y > point.y) != (b.y > point.y) and point.x < a.x + (point.y - a.y) * (b.x - a.x) / (b.y - a.y):
            inside = not inside
    return inside


def _uneven(arc):
    """How much farther an arc's start lies from its centre than its end."""
    return (math.hypot(arc.start.x - arc.center.x, arc.start.y - arc.center.y)
            - math.hypot(arc.end.x - arc.center.x, arc.end.y - arc.center.y))
