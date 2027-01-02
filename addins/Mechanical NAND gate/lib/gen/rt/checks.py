# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""What the finished bodies must look like, computed from the plan alone, in mm.

A plan's body is a tree of simple solids: prisms and solids of revolution, and cuts of one by another. Each simple
solid says whether a point is inside it, and lists its faces as surfaces with sample points on them. A finished body
must show exactly those surfaces that have material on one side only, and points just to each side of them must answer
as the tree says.
"""

import math

from .r3 import Transform, Vec

PROBE = 0.05
# A point nearer to its face than this gets no clear answer from Fusion, whose own tolerance is about 1e-5 mm.
NEAREST = 0.0005
# Angles round an axis at which a surface of revolution is sampled, away from the usual seam at zero.
ANGLES = (0.3, 2.4, 4.5)
FRACTIONS = (0.5, 0.23, 0.81)
# Where to look again for a face the samples above all missed: one that other features cut down to strips.
DENSE = tuple((i + 0.5) / 48 for i in range(48))
DENSE_ANGLES = tuple(2 * math.pi * (i + 0.3) / 24 for i in range(24))
ON = 1e-6
# Straight pieces an arc is cut into for inside tests: at 2 mm radius they are within 1e-5 mm of it.
ARC_STEPS = 720


class Surface:
    """A plane (origin, axis as normal), a cylinder (origin on the axis, radius), a cone (origin on the axis where
    the radius is zero, angle between axis and surface) or a torus (origin at its centre, the two radii)."""

    def __init__(self, kind, origin, axis, radius=0.0, angle=0.0, minor=0.0):
        self.kind, self.origin, self.axis, self.radius, self.angle = kind, origin, axis, radius, angle
        self.minor = minor

    def distance(self, p):
        d = p.sub(self.origin)
        along = d.dot(self.axis)
        if self.kind == "plane":
            return abs(along)
        across = d.sub(self.axis.scale(along)).length()
        if self.kind == "cylinder":
            return abs(across - self.radius)
        if self.kind == "torus":
            return abs(math.hypot(across - self.radius, along) - self.minor)
        return abs(across * math.cos(self.angle) - abs(along) * math.sin(self.angle))

    def key(self):
        if self.kind == "plane":
            normal = self.axis
            first = next(c for c in normal.list() if abs(c) > 1e-9)
            if first < 0:
                normal = normal.scale(-1)
            values = normal.list() + [normal.dot(self.origin)]
        else:
            axis = self.axis
            first = next(c for c in axis.list() if abs(c) > 1e-9)
            if first < 0:
                axis = axis.scale(-1)
            if self.kind == "cylinder":
                base = self.origin.sub(axis.scale(self.origin.dot(axis)))
                values = axis.list() + base.list() + [self.radius]
            elif self.kind == "torus":
                values = axis.list() + self.origin.list() + [self.radius, self.minor]
            else:
                values = axis.list() + self.origin.list() + [self.angle]
        return (self.kind,) + tuple(round(v, 6) + 0.0 for v in values)

    def data(self):
        return {"kind": self.kind, "origin": self.origin.list(), "axis": self.axis.list(), "radius": self.radius,
                "angle": self.angle, "minor": self.minor}


def _region_loops(op):
    """The curve numbers of every loop of every region."""
    return [loop for outer, holes in op["regions"] for loop in [outer] + holes]


def _loops(op):
    """The loops of all the operation's regions, which lie apart: each a list of line segments in sketch coordinates, or
    a circle. An arc is a list of short segments here; its own centre and radius are in arcs()."""
    points, curves = op["sketch"]["points"], op["sketch"]["curves"]
    out = []
    for loop in _region_loops(op):
        first = curves[loop[0]]
        if first[0] == "circle":
            out.append(("circle", tuple(points[first[1]]), first[2]))
            continue
        segments = []
        for n in loop:
            if curves[n][0] == "line":
                segments.append((tuple(points[curves[n][1]]), tuple(points[curves[n][2]])))
            else:
                along = _Arc(points, curves[n]).points(ARC_STEPS)
                segments += list(zip(along, along[1:]))
        out.append(("lines", segments))
    return out


class _Arc:
    """An arc of a sketch, counter-clockwise from its start to its end."""

    def __init__(self, points, curve):
        self.centre, start, end = (points[i] for i in curve[1:])
        self.radius = math.hypot(start[0] - self.centre[0], start[1] - self.centre[1])
        self.begin = math.atan2(start[1] - self.centre[1], start[0] - self.centre[0])
        self.sweep = (math.atan2(end[1] - self.centre[1], end[0] - self.centre[0]) - self.begin) % (2 * math.pi)

    def at(self, fraction, extra=0.0):
        angle = self.begin + self.sweep * fraction
        return (self.centre[0] + (self.radius + extra) * math.cos(angle),
                self.centre[1] + (self.radius + extra) * math.sin(angle))

    def points(self, steps):
        return [self.at(i / steps) for i in range(steps + 1)]

    def beyond_chord(self, p, steps):
        """Whether p lies between the arc and the chord of the one of its equal steps that p faces."""
        x, y = p[0] - self.centre[0], p[1] - self.centre[1]
        out, half = math.hypot(x, y), self.sweep / steps / 2
        if not self.radius * math.cos(half) <= out < self.radius:
            return False
        turned = (math.atan2(y, x) - self.begin) % (2 * math.pi)
        if turned >= self.sweep:
            return False
        return out * math.cos(turned % (2 * half) - half) >= self.radius * math.cos(half)


def _region_curves(op):
    """(lines, arcs) of the region's loops, circles left out."""
    points, curves = op["sketch"]["points"], op["sketch"]["curves"]
    lines, arcs = [], []
    for loop in _region_loops(op):
        for n in loop:
            if curves[n][0] == "line":
                lines.append((tuple(points[curves[n][1]]), tuple(points[curves[n][2]])))
            elif curves[n][0] == "arc":
                arcs.append(_Arc(points, curves[n]))
    return lines, arcs


def _segment_distance(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _crossings(segments, p):
    """Whether p is inside the closed loops made of the segments."""
    inside = False
    for (x0, y0), (x1, y1) in segments:
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < x0 + (p[1] - y0) * (x1 - x0) / (y1 - y0):
            inside = not inside
    return inside


class _Banded:
    """The same crossing test for a long outline, looking only at the segments that reach the point's height."""

    def __init__(self, segments):
        ys = [p[1] for s in segments for p in s]
        self.low = min(ys)
        self.size = (max(ys) - self.low) / 256 or 1.0
        self.bands = [[] for _ in range(257)]
        for segment in segments:
            first, last = sorted((self._band(segment[0][1]), self._band(segment[1][1])))
            for band in range(first, last + 1):
                self.bands[band].append(segment)

    def _band(self, y):
        return max(0, min(256, int((y - self.low) / self.size)))

    def inside(self, p):
        return _crossings(self.bands[self._band(p[1])], p)


class Prism:
    def __init__(self, op):
        frame = {k: Vec(*v) for k, v in op["frame"].items()}
        self.origin, self.u, self.v = frame["origin"], frame["u"], frame["v"]
        self.normal = self.u.cross(self.v)
        self.low, self.high = op["start"] - op["down"], op["start"] + op["up"]
        self.loops = _loops(op)
        self.segments = [s for loop in self.loops if loop[0] == "lines" for s in loop[1]]
        self.circles = [loop for loop in self.loops if loop[0] == "circle"]
        self.lines, self.arcs = _region_curves(op)
        self.banded = _Banded(self.segments) if self.segments else None
        flat = [p for s in self.segments for p in s]
        for _, (cx, cy), r in self.circles:
            flat += [(cx - r, cy - r), (cx + r, cy + r), (cx - r, cy + r), (cx + r, cy - r)]
        corners = [self.point(x, y, h) for x, y in flat for h in (self.low, self.high)]
        self.box = _box(corners)

    def _at(self, share):
        return self.low + (self.high - self.low) * share

    def point(self, x, y, h):
        return self.origin.add(self.u.scale(x)).add(self.v.scale(y)).add(self.normal.scale(h))

    def inside_region(self, p):
        inside = self.banded.inside(p) if self.banded else False
        # The segments cut the slivers between an arc and its chords off on one side and add them on the other.
        for arc in self.arcs:
            if arc.beyond_chord(p, ARC_STEPS):
                inside = not inside
        for _, (cx, cy), r in self.circles:
            if math.hypot(p[0] - cx, p[1] - cy) < r:
                inside = not inside
        return inside

    def inside(self, p):
        if _outside(self.box, p):
            return False
        d = p.sub(self.origin)
        return self.low < d.dot(self.normal) < self.high and self.inside_region((d.dot(self.u), d.dot(self.v)))

    def _outward(self, p, n):
        return n if not self.inside_region((p[0] + n[0] * 1e-7, p[1] + n[1] * 1e-7)) else (-n[0], -n[1])

    def patches(self, along=FRACTIONS, angles=ANGLES):
        """(surface, [(point on the face, unit normal)]) for each face."""
        out = []
        for arc in self.arcs:
            samples = []
            for f in along:
                x, y = arc.at(f)
                c, s = (x - arc.centre[0]) / arc.radius, (y - arc.centre[1]) / arc.radius
                n = self._outward((x, y), (c, s))
                normal = self.u.scale(n[0]).add(self.v.scale(n[1]))
                samples += [(self.point(x, y, self._at(g)), normal) for g in FRACTIONS]
            out.append((Surface("cylinder", self.point(arc.centre[0], arc.centre[1], 0), self.normal,
                                radius=arc.radius), samples))
        for (ax, ay), (bx, by) in self.lines:
            length = math.hypot(bx - ax, by - ay)
            n = self._outward(((ax + bx) / 2, (ay + by) / 2), ((by - ay) / length, (ax - bx) / length))
            normal = self.u.scale(n[0]).add(self.v.scale(n[1]))
            samples = [(self.point(ax + (bx - ax) * f, ay + (by - ay) * f, self._at(g)), normal)
                       for f in along for g in FRACTIONS]
            out.append((Surface("plane", self.point(ax, ay, 0), normal), samples))
        for _, (cx, cy), r in self.circles:
            samples = []
            for angle in angles:
                c, s = math.cos(angle), math.sin(angle)
                n = self._outward((cx + r * c, cy + r * s), (c, s))
                normal = self.u.scale(n[0]).add(self.v.scale(n[1]))
                samples += [(self.point(cx + r * c, cy + r * s, self._at(g)), normal) for g in FRACTIONS]
            out.append((Surface("cylinder", self.point(cx, cy, 0), self.normal, radius=r), samples))
        for h in (self.low, self.high):
            samples = [(self.point(x, y, h), self.normal) for x, y in self._cap_points(along, angles)]
            out.append((Surface("plane", self.point(0, 0, h), self.normal), samples))
        return out

    def _cap_points(self, along, angles):
        """Points of the region, a little inside each of its boundary curves."""
        out = []
        for arc in self.arcs:
            for f in along:
                near = min(PROBE, arc.radius / 4) if along is FRACTIONS else 0.01
                for extra in (-near, near):
                    if self.inside_region(arc.at(f, extra)):
                        out.append(arc.at(f, extra))
        for (ax, ay), (bx, by) in self.lines:
            length = math.hypot(bx - ax, by - ay)
            for f in along:
                # A ledge between two nearly equal tools is far narrower than PROBE.
                steps = (PROBE, length / 20) if along is FRACTIONS else (0.01, 0.002)
                for step in steps:
                    for sign in (1, -1):
                        p = (ax + (bx - ax) * f + sign * step * (by - ay) / length,
                             ay + (by - ay) * f - sign * step * (bx - ax) / length)
                        if self.inside_region(p):
                            out.append(p)
        for _, (cx, cy), r in self.circles:
            for angle in angles:
                for radius in (r - min(PROBE, r / 4), r + PROBE):
                    p = (cx + radius * math.cos(angle), cy + radius * math.sin(angle))
                    if self.inside_region(p):
                        out.append(p)
        return out


class Revolved:
    """A region of line segments turned all the way round its axis."""

    def __init__(self, op):
        frame = {k: Vec(*v) for k, v in op["frame"].items()}
        self.base = Vec(*op["axis"]["origin"])
        self.axis = Vec(*op["axis"]["dir"]).unit()
        side = frame["u"].cross(frame["v"]).cross(self.axis).unit()
        self.edges, signs = [], set()
        for loop in _loops(op):
            if loop[0] != "lines":
                raise ValueError("a revolved circle is not supported yet")
            for segment in loop[1]:
                ends = []
                for x, y in segment:
                    d = frame["origin"].add(frame["u"].scale(x)).add(frame["v"].scale(y)).sub(self.base)
                    t, r = d.dot(self.axis), d.dot(side)
                    if abs(r) > 1e-9:
                        signs.add(r > 0)
                    ends.append((t, abs(r)))
                self.edges.append(tuple(ends))
        if len(signs) > 1:
            raise ValueError("the revolved region crosses its axis")
        ends = [end for edge in self.edges for end in edge]
        reach = max(r for _, r in ends)
        self.box = _box([self.base.add(self.axis.scale(t)).add(Vec(x, y, z))
                         for t in (min(t for t, _ in ends), max(t for t, _ in ends))
                         for x in (-reach, reach) for y in (-reach, reach) for z in (-reach, reach)])
        self.side = side if signs != {False} else side.scale(-1)
        self.other = self.axis.cross(self.side)

    def radial(self, angle):
        return self.side.scale(math.cos(angle)).add(self.other.scale(math.sin(angle)))

    def section(self, p):
        d = p.sub(self.base)
        t = d.dot(self.axis)
        return t, d.sub(self.axis.scale(t)).length()

    def inside_section(self, t, r):
        return _crossings([((t0, r0), (t1, r1)) for (t0, r0), (t1, r1) in self.edges], (t, r))

    def inside(self, p):
        return self.inside_section(*self.section(p))

    def patches(self, along=FRACTIONS, angles=ANGLES):
        out = []
        for (t0, r0), (t1, r1) in self.edges:
            if r0 <= 1e-9 and r1 <= 1e-9:
                continue
            if abs(t0 - t1) <= 1e-9:
                surface = Surface("plane", self.base.add(self.axis.scale(t0)), self.axis)
            elif abs(r0 - r1) <= 1e-9:
                surface = Surface("cylinder", self.base, self.axis, radius=r0)
            else:
                apex = t0 - r0 * (t1 - t0) / (r1 - r0)
                surface = Surface("cone", self.base.add(self.axis.scale(apex)), self.axis,
                                  angle=math.atan(abs((r1 - r0) / (t1 - t0))))
            length = math.hypot(t1 - t0, r1 - r0)
            nt, nr = (r1 - r0) / length, (t0 - t1) / length
            if self.inside_section((t0 + t1) / 2 + nt * 1e-7, (r0 + r1) / 2 + nr * 1e-7):
                nt, nr = -nt, -nr
            samples = []
            for f in along:
                t, r = t0 + (t1 - t0) * f, r0 + (r1 - r0) * f
                for angle in angles:
                    radial = self.radial(angle)
                    samples.append((self.base.add(self.axis.scale(t)).add(radial.scale(r)),
                                    self.axis.scale(nt).add(radial.scale(nr))))
            out.append((surface, samples))
        return out

    def axis_distance(self, p):
        return self.section(p)[1]


def _box(points):
    low = Vec(min(p.x for p in points), min(p.y for p in points), min(p.z for p in points))
    high = Vec(max(p.x for p in points), max(p.y for p in points), max(p.z for p in points))
    return low, high


def _outside(box, p):
    low, high = box
    return not (low.x - ON <= p.x <= high.x + ON and low.y - ON <= p.y <= high.y + ON
                and low.z - ON <= p.z <= high.z + ON)


class Loft:
    """The convex solid between two polygons with matching corners in parallel planes."""

    def __init__(self, op):
        rings = [self._ring(section) for section in op["sections"]]
        if len(rings) != 2 or len(rings[0]) != len(rings[1]):
            raise ValueError("a loft needs two polygons with as many corners each")
        self._span(*rings)

    def _span(self, low, high):
        everything = low + high
        middle = Vec()
        for p in everything:
            middle = middle.add(p.scale(1.0 / len(everything)))
        faces = [[low[i], low[(i + 1) % len(low)], high[(i + 1) % len(low)], high[i]] for i in range(len(low))]
        self.faces = []
        for corners in faces + [low, high]:
            normal = corners[1].sub(corners[0]).cross(corners[-1].sub(corners[0])).unit()
            if normal.dot(corners[0].sub(middle)) < 0:
                normal = normal.scale(-1)
            if any(abs(normal.dot(p.sub(corners[0]))) > ON for p in corners):
                raise ValueError("a loft with a face that is not flat is not supported")
            if any(normal.dot(p.sub(corners[0])) > ON for p in everything):
                raise ValueError("a loft that is not convex is not supported")
            self.faces.append((normal, corners))
        self.box = _box(everything)

    @staticmethod
    def _ring(section):
        """The corners of a section, in the order of its curves."""
        frame = {k: Vec(*v) for k, v in section["frame"].items()}
        points, curves = section["sketch"]["points"], section["sketch"]["curves"]
        (outer, holes), = section["regions"]
        if holes or any(curves[n][0] != "line" for n in outer):
            raise ValueError("a loft section must be one polygon")
        ring, at = [], curves[outer[0]][1]
        left = list(outer)
        while left:
            number = next(n for n in left if at in curves[n][1:3])
            left.remove(number)
            x, y = points[at]
            ring.append(frame["origin"].add(frame["u"].scale(x)).add(frame["v"].scale(y)))
            at = curves[number][2] if curves[number][1] == at else curves[number][1]
        return ring

    def inside(self, p):
        return not _outside(self.box, p) and all(n.dot(p.sub(c[0])) < 0 for n, c in self.faces)

    def patches(self, along=FRACTIONS, angles=ANGLES):
        out = []
        for normal, corners in self.faces:
            centre = Vec()
            for p in corners:
                centre = centre.add(p.scale(1.0 / len(corners)))
            samples = []
            for i, p in enumerate(corners):
                middle = p.add(corners[(i + 1) % len(corners)]).scale(0.5)
                samples += [(centre.add(middle.sub(centre).scale(f)), normal) for f in (0.93, 0.5) + along]
            out.append((Surface("plane", corners[0], normal), samples))
        return out


class Tapered(Loft):
    """An extrude of one convex polygon to one side, whose walls lean by the same angle."""

    def __init__(self, op):
        ring = self._ring(op)
        if op["up"] and op["down"]:
            raise ValueError("a tapered extrude to both sides is not supported")
        normal = Vec(*op["frame"]["u"]).cross(Vec(*op["frame"]["v"]))
        reach, outward = op["up"] - op["down"], -abs(op["up"] - op["down"]) * math.tan(op["taper"])
        sides = [ring[(i + 1) % len(ring)].sub(p).unit().cross(normal) for i, p in enumerate(ring)]
        if sides[0].dot(ring[2].sub(ring[1])) > 0:
            sides = [side.scale(-1) for side in sides]
        near = [p.add(normal.scale(op["start"])) for p in ring]
        far = []
        for i, p in enumerate(near):
            before, after = sides[i - 1], sides[i]
            far.append(p.add(normal.scale(reach)).add(
                before.add(after).scale(outward / (1 + before.dot(after)))))
        self._span(near, far)


class Moved:
    def __init__(self, solid, matrix):
        self.solid = solid
        self.motion = Transform(*(Vec(*matrix[k]) for k in ("x", "y", "z", "t")))
        low, high = solid.box
        self.box = _box([self.motion.apply(Vec(x, y, z)) for x in (low.x, high.x) for y in (low.y, high.y)
                         for z in (low.z, high.z)])

    def inside(self, p):
        return not _outside(self.box, p) and self.solid.inside(self.motion.unapply(p))

    def patches(self, along=FRACTIONS, angles=ANGLES):
        move, turn = self.motion.apply, self.motion.apply_dir
        return [(Surface(s.kind, move(s.origin), turn(s.axis), s.radius, s.angle, s.minor),
                 [(move(p), turn(n)) for p, n in samples]) for s, samples in self.solid.patches(along, angles)]


class Mirrored(Moved):
    """A solid reflected through a plane."""

    def __init__(self, solid, origin, normal):
        n = Vec(*normal).unit()

        def turn(v):
            return v.sub(n.scale(2 * v.dot(n)))

        axes = [turn(Vec(*axis)).list() for axis in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))]
        shift = n.scale(2 * Vec(*origin).dot(n))
        super().__init__(solid, {"x": axes[0], "y": axes[1], "z": axes[2], "t": shift.list()})


class Chamfered:
    """A solid with its corners along the edges of one plane cut with equal setbacks: size along the face in the plane
    and along the wall, which is 45 degrees where the wall is square to the face. depth, when given, is a different
    setback along the walls, for a test of a wrong shape. A line's "slope" says how its wall leans."""

    def __init__(self, solid, op):
        self.solid, self.box = solid, solid.box
        self.normal = Vec(*op["normal"])
        self.offset, self.size = op["offset"], op["size"]
        self.depth = op.get("depth", self.size)
        self.edges = op["edges"]

    def _wall(self, edge):
        """(the wall's lean, how deep its setback reaches)."""
        lean = edge.get("slope", 0.0)
        return lean, self.depth / math.hypot(1.0, lean)

    def _reach(self, edge, q, below):
        """Whether the point below q, in the rim plane, lies in the piece cut away along the edge."""
        lean, depth = self._wall(edge)
        if below >= depth:
            return False
        # The cut's far side runs from size on the face to the wall at its full depth.
        width = self.size - (self.size / depth - lean) * below
        a = Vec(*edge["a"])
        if "inward" in edge:
            inward = Vec(*edge["inward"])
            along = Vec(*edge["b"]).sub(a)
            length = along.length()
            along = along.scale(1 / length)
            d = q.sub(a)
            t, s = d.dot(along), d.dot(inward)
            before, after = (width if reflex else ON for reflex in edge["reflex"])
            return lean * below - ON <= s < width and -before <= t <= length + after
        centre = Vec(*edge["centre"])
        d = q.sub(centre)
        s = abs(d.length() - edge["radius"])
        if s >= width:
            return False
        # Within the arc's sweep, seen from its centre.
        start, end = a.sub(centre), Vec(*edge["b"]).sub(centre)
        swept = self._angle(start, end, edge["turn"]) or 2 * math.pi
        return self._angle(start, d, edge["turn"]) <= swept + 1e-9

    def _angle(self, a, b, turn):
        return (math.atan2(a.cross(b).dot(self.normal), a.dot(b)) * turn) % (2 * math.pi)

    def inside(self, p):
        if not self.solid.inside(p):
            return False
        below = self.offset - p.dot(self.normal)
        if not -ON <= below < self.depth:
            return True
        q = p.add(self.normal.scale(below))
        return not any(self._reach(edge, q, below) for edge in self.edges)

    def patches(self, along=FRACTIONS, angles=ANGLES):
        out = []
        n = self.normal
        for edge in self.edges:
            samples = []
            a, b = Vec(*edge["a"]), Vec(*edge["b"])
            if "inward" in edge:
                inward = Vec(*edge["inward"])
                lean, depth = self._wall(edge)
                normal = n.scale(self.size - lean * depth).sub(inward.scale(depth)).unit()
                for f in along:
                    for g in FRACTIONS:
                        at = a.add(b.sub(a).scale(f))
                        across = self.size * (1 - g) + lean * depth * g
                        samples.append((at.sub(n.scale(depth * g)).add(inward.scale(across)), normal))
                out.append((Surface("plane", a.add(inward.scale(self.size)), normal), samples))
                continue
            centre, radius = Vec(*edge["centre"]), edge["radius"]
            start = a.sub(centre).unit()
            across = n.cross(start)
            swept = self._angle(start, b.sub(centre), edge["turn"]) or 2 * math.pi
            # The material is inside the circle when the arc runs counter-clockwise.
            side = edge["turn"]
            rim = radius - side * self.size
            for f in along:
                angle = swept * f * edge["turn"]
                radial = start.scale(math.cos(angle)).add(across.scale(math.sin(angle)))
                normal = n.scale(self.size).add(radial.scale(side * self.depth)).unit()
                for g in FRACTIONS:
                    r = rim + side * self.size * g
                    samples.append((centre.add(radial.scale(r)).sub(n.scale(self.depth * g)), normal))
            apex = centre.add(n.scale(side * rim * self.depth / self.size))
            out.append((Surface("cone", apex, n, angle=math.atan(self.size / self.depth)), samples))
        return out


class Intersection:
    def __init__(self, a, b):
        self.a, self.b = a, b
        self.box = (Vec(*map(max, a.box[0].list(), b.box[0].list())),
                    Vec(*map(min, a.box[1].list(), b.box[1].list())))

    def inside(self, p):
        return self.a.inside(p) and self.b.inside(p)


class Wedge:
    """What rounding the inner corner between a shank and the head above it adds: the corner square, less the quarter
    disc, all round the Z axis."""

    def __init__(self, op):
        self.radius, self.shank, self.height = op["radius"], op["shank"], op["height"]
        reach = self.shank + self.radius
        self.box = (Vec(-reach, -reach, self.height - self.radius), Vec(reach, reach, self.height))

    def inside(self, p):
        r, t = math.hypot(p.x, p.y), p.z - self.height
        return (-self.radius < t < 0 and self.shank <= r < self.shank + self.radius
                and math.hypot(r - self.shank - self.radius, t + self.radius) > self.radius)

    def patches(self, along=FRACTIONS, angles=ANGLES):
        axis = Vec(0.0, 0.0, 1.0)
        centre = Vec(0.0, 0.0, self.height - self.radius)
        major = self.shank + self.radius
        samples = []
        for f in FRACTIONS:
            swept = f * math.pi / 2
            r, t = major - self.radius * math.cos(swept), self.radius * math.sin(swept)
            for angle in angles:
                radial = Vec(math.cos(angle), math.sin(angle), 0.0)
                # The normal points from the material to the middle of the tube.
                normal = radial.scale(math.cos(swept)).add(axis.scale(-math.sin(swept)))
                samples.append((centre.add(axis.scale(t)).add(radial.scale(r)), normal))
        return [(Surface("torus", centre, axis, radius=major, minor=self.radius), samples)]


class Cut:
    def __init__(self, target, tool):
        self.target, self.tool = target, tool
        self.box = target.box

    def inside(self, p):
        return self.target.inside(p) and not self.tool.inside(p)


class Union:
    def __init__(self, parts):
        self.parts = parts
        self.box = _box([corner for part in parts for corner in part.box])

    def inside(self, p):
        return not _outside(self.box, p) and any(part.inside(p) for part in self.parts)


class _MovedLeaf:
    def __init__(self, leaf, motion):
        self.leaf, self.motion = leaf, motion

    def patches(self, along=FRACTIONS, angles=ANGLES):
        return Moved.patches(self, along, angles)

    @property
    def solid(self):
        return self.leaf


class _Faces:
    """The new faces of a chamfer, as a part of their own."""

    def __init__(self, chamfer):
        self.chamfer = chamfer

    def patches(self, along=FRACTIONS, angles=ANGLES):
        return self.chamfer.patches(along, angles)


def leaves(solid):
    """The simple solids a solid is made of, for their faces."""
    if isinstance(solid, Moved):
        return [_MovedLeaf(leaf, solid.motion) for leaf in leaves(solid.solid)]
    if isinstance(solid, Chamfered):
        return leaves(solid.solid) + [_Faces(solid)]
    if isinstance(solid, Intersection):
        return leaves(solid.a) + leaves(solid.b)
    if isinstance(solid, Cut):
        return leaves(solid.target) + leaves(solid.tool)
    if isinstance(solid, Union):
        return [leaf for part in solid.parts for leaf in leaves(part)]
    return [solid]


def solids(plan):
    """The solid of each body number."""
    out = {}
    for op in plan["ops"]:
        if op["kind"] == "revolve":
            out[op["output"]] = Revolved(op)
        elif op["kind"] == "extrude":
            out[op["output"]] = Tapered(op) if "taper" in op else Prism(op)
        elif op["kind"] == "cut":
            out[op["output"]] = Cut(out[op["inputs"][0]], out[op["inputs"][1]])
        elif op["kind"] == "loft":
            out[op["output"]] = Loft(op)
        elif op["kind"] == "copy":
            source = out[op["inputs"][0]]
            out[op["output"]] = Moved(source, op["matrix"]) if "matrix" in op else source
        elif op["kind"] in ("transform", "pattern"):
            out[op["output"]] = Moved(out[op["inputs"][0]], op["matrix"])
        elif op["kind"] == "intersect":
            out[op["output"]] = Intersection(*(out[n] for n in op["inputs"]))
        elif op["kind"] == "remove":
            continue
        elif op["kind"] == "mirror":
            frame = op["frame"]
            normal = Vec(*frame["u"]).cross(Vec(*frame["v"]))
            out[op["output"]] = Mirrored(out[op["inputs"][0]], frame["origin"], normal.list())
        elif op["kind"] == "chamfer":
            out[op["output"]] = Chamfered(out[op["inputs"][0]], op)
        elif op["kind"] == "cutextrude":
            out[op["output"]] = Cut(out[op["inputs"][0]], Prism(op))
        elif op["kind"] == "cutrevolve":
            out[op["output"]] = Cut(out[op["inputs"][0]], Revolved(op))
        elif op["kind"] == "underhead":
            out[op["output"]] = Union([out[op["inputs"][0]], Wedge(op)])
        elif op["kind"] == "union":
            out[op["output"]] = Union([out[n] for n in op["inputs"]])
        else:
            raise ValueError("no check for %s" % op["kind"])
    return out


def _shows(solid, point, normal, step):
    return solid.inside(point.add(normal.scale(step))) != solid.inside(point.sub(normal.scale(step)))


def shown_patches(solid):
    """(surface, points on it that have material on one side only) for each face of the parts that shows. A surface
    the usual samples all miss is sampled densely."""
    out, found = [], set()
    parts = leaves(solid)
    for part in parts:
        for surface, samples in part.patches():
            shown = [point for point, normal in samples if _shows(solid, point, normal, 0.003)]
            if shown:
                out.append((surface, shown))
                found.add(surface.key())
    for part in parts:
        for surface, samples in part.patches(DENSE, DENSE_ANGLES):
            if surface.key() in found:
                continue
            shown = next(([point] for point, normal in samples if _shows(solid, point, normal, 0.003)), None)
            if shown:
                out.append((surface, shown))
                found.add(surface.key())
    # A hole's wall can show only between two wider cuts, at heights that no share of the tool's own length hits.
    carriers = {surface.key(): surface for part in parts for surface, _ in part.patches()}
    for key, surface in carriers.items():
        if key not in found and surface.kind in ("cylinder", "cone"):
            point = _shown_point(solid, parts, surface, [c for k, c in carriers.items() if k != key])
            if point:
                out.append((surface, [point]))
    return out


def _corners(part):
    """The corners of a part's box, in the finished body's frame."""
    if isinstance(part, _MovedLeaf):
        return [part.motion.apply(p) for p in _corners(part.leaf)]
    if isinstance(part, _Faces):
        part = part.chamfer
    low, high = part.box
    return [Vec(x, y, z) for x in (low.x, high.x) for y in (low.y, high.y) for z in (low.z, high.z)]


def _shown_point(solid, parts, surface, others):
    """A point of a round surface where the body shows it, or None. It looks at a height between every two levels at
    which some part starts or ends, and at evenly spread ones."""
    axis, origin = surface.axis, surface.origin
    levels = sorted({round(p.sub(origin).dot(axis), 6) for part in parts for p in _corners(part)})
    heights = [(a + b) / 2 for a, b in zip(levels, levels[1:]) if b - a > 0.01]
    heights += [levels[0] + (levels[-1] - levels[0]) * f for f in DENSE]
    u = axis.cross(Vec(1.0, 0.0, 0.0) if abs(axis.x) < 0.9 else Vec(0.0, 1.0, 0.0)).unit()
    v = axis.cross(u)
    for t in heights:
        radius = surface.radius if surface.kind == "cylinder" else abs(t) * math.tan(surface.angle)
        for i in range(72):
            angle = 2 * math.pi * (i + 0.37) / 72
            out = u.scale(math.cos(angle)).add(v.scale(math.sin(angle)))
            point = origin.add(axis.scale(t)).add(out.scale(radius))
            # Close to another surface, the change from solid to empty can be that one's.
            if _shows(solid, point, out, 0.003) and all(c.distance(point) > 0.01 for c in others):
                return point
    return None


def body_checks(solid):
    """Probe points and the surfaces the finished body must show."""
    parts = leaves(solid)
    patches = [patch for part in parts for patch in part.patches()]
    carriers = {surface.key(): surface for surface, _ in patches}
    revolved = [part for part in parts if isinstance(part, Revolved)]
    probes, shown = [], {}
    for number, (surface, samples) in enumerate(patches):
        taken = 0
        for point, normal in samples:
            if taken == len(ANGLES):
                break
            others = [c.distance(point) for k, c in carriers.items() if k != surface.key()]
            # A sample on another surface is on an edge of the face, where neither side is clear.
            gaps = others + [part.axis_distance(point) for part in revolved]
            gap = min(gaps) if gaps else math.inf
            if gap <= ON:
                continue
            step = PROBE if gap >= 2 * PROBE else gap / 4
            if step < NEAREST:
                continue
            sides = [(point.add(normal.scale(sign * step))) for sign in (1, -1)]
            answers = [solid.inside(p) for p in sides]
            if answers[0] == answers[1]:
                continue  # this part of the operand's face is not on the finished body
            taken += 1
            shown[surface.key()] = surface
            for p, answer in zip(sides, answers):
                probes.append({"point": p.list(), "inside": answer, "surface": number})
    for surface, _ in shown_patches(solid):
        shown.setdefault(surface.key(), surface)
    return probes, [s.data() for s in shown.values()]


def checks(plan):
    """For each finished body: its component, probe points and surfaces."""
    made = solids(plan)
    out = []
    for entry in plan["bodies"]:
        probes, surfaces = body_checks(made[entry["body"]])
        out.append({"component": entry["component"], "probes": probes, "surfaces": surfaces})
    return out


def part_checks(plan, expected):
    """What is asked about besides the first finished body: each body that goes into a finished body's last join,
    checked before the join, and each other finished body. Each entry has the body's number, its probes and its named
    features."""
    made = solids(plan)
    finished = {entry["body"]: number for number, entry in enumerate(plan["bodies"])}
    out = []
    for op in plan["ops"]:
        if op["kind"] == "union" and op["output"] in finished:
            # The parts are the knobs of that join, in order; its first input is what they stand on.
            named = expected[finished[op["output"]]].get("named", [])
            out += [{"body": number, "probes": body_checks(made[number])[0],
                     "features": [f for f in named if f.get("knob") == place - 1]}
                    for place, number in enumerate(op["inputs"])]
    return out + [{"body": body["body"], "probes": wanted["probes"], "features": wanted.get("named", [])}
                  for body, wanted in zip(plan["bodies"][1:], expected[1:])]
