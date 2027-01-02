# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""Which edges a rim chamfer must find, computed from the plan alone, in mm.

Every surface that crosses the rim plane gives a line or a circle in it. These are cut where they meet, and the pieces
with material on exactly one side are the edges of the faces in that plane. The pieces are joined into loops, and the
loops into faces, so the chamfer rule's area and length limits can be applied.
"""

import math

from . import checks
from .r3 import Vec

# How far to each side of a piece material is looked for, at most. Where another line or circle runs closer by, as where
# a round meets a wall at a shallow angle, it is half the way to that.
EPS = 5e-4
# And how far under and over the rim plane: much less than EPS, or a sloped wall below the face answers for the face.
UNDER = 2e-6
# Points closer than this are one point.
SAME = 1e-6
# Lines or circles that run closer together than this are the same one. The solid's own test is exact to about 1e-14.
TOGETHER = 1e-9
# A face area or a loop length this close to its limit is refused: Fusion and decad may measure it differently.
CLOSE = 0.01


def _basis(normal):
    """Two unit vectors across the normal, so that a to b turns counter-clockwise seen from along the normal."""
    seed = Vec(1.0, 0.0, 0.0) if abs(normal.x) < 0.9 else Vec(0.0, 1.0, 0.0)
    a = seed.sub(normal.scale(seed.dot(normal))).unit()
    return a, normal.cross(a)


class Plane2:
    """The rim plane: points of it as (x, y)."""

    def __init__(self, normal, offset):
        self.normal = normal.unit()
        self.a, self.b = _basis(self.normal)
        self.origin = self.normal.scale(offset)
        self.offset = offset

    def flat(self, p):
        d = p.sub(self.origin)
        return d.dot(self.a), d.dot(self.b)

    def space(self, q):
        return self.origin.add(self.a.scale(q[0])).add(self.b.scale(q[1]))

    def direction(self, q):
        return self.a.scale(q[0]).add(self.b.scale(q[1]))


def _line(plane, normal, value):
    """The line m.q = value of the rim plane, as (point, unit direction)."""
    mx, my = normal
    size = math.hypot(mx, my)
    mx, my, value = mx / size, my / size, value / size
    return (mx * value, my * value), (-my, mx)


def carriers(solid, plane):
    """The lines and circles the solid's surfaces cut in the rim plane."""
    lines, circles = {}, {}

    def add_line(point, direction):
        dx, dy = direction
        if dx < -1e-9 or (abs(dx) <= 1e-9 and dy < 0):
            dx, dy = -dx, -dy
        offset = point[1] * dx - point[0] * dy
        key = (round(dx, 7) + 0.0, round(dy, 7) + 0.0, round(offset, 6) + 0.0)
        lines.setdefault(key, ((-dy * offset, dx * offset), (dx, dy)))

    def add_circle(centre, radius):
        circles.setdefault((round(centre[0], 6), round(centre[1], 6), round(radius, 6)), (centre, radius))

    for part in checks.leaves(solid):
        for surface, _ in part.patches():
            axis = surface.axis
            tilt = abs(axis.dot(plane.normal))
            if surface.kind == "plane":
                m = (axis.dot(plane.a), axis.dot(plane.b))
                if math.hypot(*m) > 1e-9:
                    add_line(*_line(plane, m, axis.dot(surface.origin.sub(plane.origin))))
            elif tilt > 1 - 1e-9:
                if surface.kind == "cylinder":
                    add_circle(plane.flat(surface.origin), surface.radius)
                elif surface.kind == "cone":
                    radius = abs(plane.origin.sub(surface.origin).dot(axis)) * math.tan(surface.angle)
                    if radius > SAME:
                        add_circle(plane.flat(surface.origin), radius)
            elif surface.kind == "cylinder" and tilt < 1e-9:
                # A cylinder lying along the rim plane cuts it in two lines, or not at all.
                height = plane.offset - surface.origin.dot(plane.normal)
                if abs(height) < surface.radius - SAME:
                    half = math.sqrt(surface.radius ** 2 - height ** 2)
                    along = (axis.dot(plane.a), axis.dot(plane.b))
                    cx, cy = plane.flat(surface.origin)
                    for sign in (1, -1):
                        add_line((cx - along[1] * half * sign, cy + along[0] * half * sign), along)
            # A slanted or lying cone or torus is left out. If it bounded a face here, a loop would not close.
    return list(lines.values()), list(circles.values())


def _line_line(a, b):
    (px, py), (dx, dy) = a
    (qx, qy), (ex, ey) = b
    cross = dx * ey - dy * ex
    if abs(cross) < 1e-9:
        return []
    t = ((qx - px) * ey - (qy - py) * ex) / cross
    return [(px + dx * t, py + dy * t)]


def _line_circle(line, circle):
    (px, py), (dx, dy) = line
    (cx, cy), radius = circle
    foot = (cx - px) * dx + (cy - py) * dy
    away = math.hypot(px + dx * foot - cx, py + dy * foot - cy)
    if away > radius + SAME:
        return []
    half = math.sqrt(max(radius ** 2 - away ** 2, 0.0))
    return [(px + dx * (foot + s), py + dy * (foot + s)) for s in ((-half, half) if half > SAME else (0.0,))]


def _circle_circle(a, b):
    (ax, ay), r = a
    (bx, by), s = b
    d = math.hypot(bx - ax, by - ay)
    if d < SAME or d > r + s + SAME or d < abs(r - s) - SAME:
        return []
    along = (r * r - s * s + d * d) / (2 * d)
    off = math.sqrt(max(r * r - along * along, 0.0))
    ux, uy = (bx - ax) / d, (by - ay) / d
    return [(ax + ux * along - uy * off * sign, ay + uy * along + ux * off * sign)
            for sign in ((1, -1) if off > SAME else (1,))]


class Piece:
    """A straight or round edge from a to b with the material on its left. centre is None for a line; turn is 1 when
    an arc runs counter-clockwise and -1 when clockwise."""

    def __init__(self, a, b, centre=None, radius=0.0, turn=0):
        self.a, self.b, self.centre, self.radius, self.turn = a, b, centre, radius, turn

    def sweep(self):
        begin = math.atan2(self.a[1] - self.centre[1], self.a[0] - self.centre[0])
        end = math.atan2(self.b[1] - self.centre[1], self.b[0] - self.centre[0])
        swept = ((end - begin) * self.turn) % (2 * math.pi)
        return begin, (swept or 2 * math.pi) * self.turn

    def length(self):
        if self.centre is None:
            return math.hypot(self.b[0] - self.a[0], self.b[1] - self.a[1])
        return abs(self.sweep()[1]) * self.radius

    def area(self):
        """What the piece adds to the shoelace sum of its loop."""
        chord = (self.a[0] * self.b[1] - self.b[0] * self.a[1]) / 2
        if self.centre is None:
            return chord
        angle = self.sweep()[1]
        return chord + self.radius ** 2 * (angle - math.sin(angle)) / 2

    def tangent(self, at_end):
        if self.centre is None:
            dx, dy = self.b[0] - self.a[0], self.b[1] - self.a[1]
        else:
            p = self.b if at_end else self.a
            dx, dy = -(p[1] - self.centre[1]) * self.turn, (p[0] - self.centre[0]) * self.turn
        size = math.hypot(dx, dy)
        return dx / size, dy / size

    def middle(self):
        if self.centre is None:
            return (self.a[0] + self.b[0]) / 2, (self.a[1] + self.b[1]) / 2
        begin, swept = self.sweep()
        angle = begin + swept / 2
        return self.centre[0] + self.radius * math.cos(angle), self.centre[1] + self.radius * math.sin(angle)


def boundary(solid, plane):
    """The pieces of the carriers with material on exactly one side."""
    lines, circles = carriers(solid, plane)
    low, high = solid.box
    corners = [plane.flat(Vec(x, y, z)) for x in (low.x, high.x) for y in (low.y, high.y) for z in (low.z, high.z)]
    reach = max(max(abs(x), abs(y)) for x, y in corners) * 2 + 1
    under = plane.normal.scale(-UNDER)

    def material(q):
        """Whether a face of the plane shows at q: material under it and none over it."""
        at = plane.space(q)
        return solid.inside(at.add(under)) and not solid.inside(at.sub(under))

    cuts_on_lines = [[] for _ in lines]
    cuts_on_circles = [[] for _ in circles]
    for i, a in enumerate(lines):
        for j in range(i + 1, len(lines)):
            for p in _line_line(a, lines[j]):
                cuts_on_lines[i].append(p)
                cuts_on_lines[j].append(p)
        for j, c in enumerate(circles):
            for p in _line_circle(a, c):
                cuts_on_lines[i].append(p)
                cuts_on_circles[j].append(p)
    for i, a in enumerate(circles):
        for j in range(i + 1, len(circles)):
            for p in _circle_circle(a, circles[j]):
                cuts_on_circles[i].append(p)
                cuts_on_circles[j].append(p)

    pieces = []

    def room(x, y):
        """How far to each side of a point on one carrier to look: not past another."""
        gaps = [abs((x - px) * dy - (y - py) * dx) for (px, py), (dx, dy) in lines]
        gaps += [abs(math.hypot(x - cx, y - cy) - r) for (cx, cy), r in circles]
        return min([EPS] + [gap / 2 for gap in gaps if gap > TOGETHER])

    def keep(piece):
        mx, my = piece.middle()
        step = room(mx, my)
        if piece.centre is None:
            tx, ty = piece.tangent(False)
        else:
            tx = -(my - piece.centre[1]) / piece.radius * piece.turn
            ty = (mx - piece.centre[0]) / piece.radius * piece.turn
        left = material((mx - ty * step, my + tx * step))
        right = material((mx + ty * step, my - tx * step))
        if left == right:
            return
        if left:
            pieces.append(piece)
        else:
            pieces.append(Piece(piece.b, piece.a, piece.centre, piece.radius, -piece.turn))

    for (point, direction), cuts in zip(lines, cuts_on_lines):
        def along(p):
            return (p[0] - point[0]) * direction[0] + (p[1] - point[1]) * direction[1]
        stops = sorted((p for p in cuts if abs(along(p)) <= reach), key=along)
        for a, b in zip(stops, stops[1:]):
            if along(b) - along(a) > SAME:
                keep(Piece(a, b))
    for (centre, radius), cuts in zip(circles, cuts_on_circles):
        def angle(p):
            return math.atan2(p[1] - centre[1], p[0] - centre[0]) % (2 * math.pi)
        stops = []
        for p in sorted(cuts, key=angle):
            if not stops or math.hypot(p[0] - stops[-1][0], p[1] - stops[-1][1]) > SAME * 10:
                stops.append(p)
        if len(stops) > 1 and math.hypot(stops[0][0] - stops[-1][0], stops[0][1] - stops[-1][1]) <= SAME * 10:
            stops.pop()
        if len(stops) < 2:
            # A whole circle is two half turns, so each piece has two different ends.
            start = stops[0] if stops else (centre[0] + radius, centre[1])
            other = (2 * centre[0] - start[0], 2 * centre[1] - start[1])
            stops = [start, other]
        for a, b in zip(stops, stops[1:] + stops[:1]):
            keep(Piece(a, b, centre, radius, 1))
    return pieces


def loops(pieces):
    """The pieces joined end to start. Where several leave one point, the one turning most to the right is taken."""
    def near(p, q):
        return math.hypot(p[0] - q[0], p[1] - q[1]) <= SAME * 100

    left = list(pieces)
    out = []
    while left:
        loop = [left.pop()]
        while not near(loop[-1].b, loop[0].a):
            last = loop[-1]
            options = [p for p in left if near(p.a, last.b)]
            if not options:
                raise ValueError("a loop of the rim does not close at %s" % (last.b,))
            tx, ty = last.tangent(True)

            def turn(p):
                ux, uy = p.tangent(False)
                return math.atan2(tx * uy - ty * ux, tx * ux + ty * uy)

            chosen = min(options, key=turn)
            left.remove(chosen)
            loop.append(chosen)
        out.append(loop)
    return out


def _contains(loop, q):
    """Whether q is inside the loop, counting arcs as short straight pieces."""
    inside = False
    for piece in loop:
        if piece.centre is None:
            points = [piece.a, piece.b]
        else:
            begin, swept = piece.sweep()
            points = [(piece.centre[0] + piece.radius * math.cos(begin + swept * i / 32),
                       piece.centre[1] + piece.radius * math.sin(begin + swept * i / 32)) for i in range(33)]
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            if (y0 > q[1]) != (y1 > q[1]) and q[0] < x0 + (q[1] - y0) * (x1 - x0) / (y1 - y0):
                inside = not inside
    return inside


def _close(value, limit):
    return abs(value - limit) <= CLOSE * limit


def faces(solid, normal, offset):
    """(the rim plane, the faces in it): each face its area and its loops, the outer one first."""
    plane = Plane2(normal, offset)
    all_loops = loops(boundary(solid, plane))
    areas = [sum(p.area() for p in loop) for loop in all_loops]
    found = [[i] for i, area in enumerate(areas) if area > 0]
    for i, area in enumerate(areas):
        if area > 0:
            continue
        around = [f for f in found if _contains(all_loops[f[0]], all_loops[i][0].middle())]
        if not around:
            raise ValueError("a hole of the rim lies in no face")
        min(around, key=lambda f: areas[f[0]]).append(i)
    return plane, [(sum(areas[i] for i in face), [all_loops[i] for i in face]) for face in found]


def chosen(solid, normal, offset, min_area, min_length):
    """(the rim plane, the loops the chamfer takes): every loop of min_length or more on a face of min_area or more."""
    plane, found = faces(solid, normal, offset)
    taken = []
    for area, face in found:
        if _close(area, min_area):
            raise ValueError("a face of %.1f mm2 is too close to the %g mm2 limit to call" % (area, min_area))
        if area < min_area:
            continue
        for loop in face:
            length = sum(p.length() for p in loop)
            if _close(length, min_length):
                raise ValueError("a loop of %.1f mm is too close to the %g mm limit to call" % (length, min_length))
            if length >= min_length:
                taken.append(loop)
    return plane, taken


def _merged(loop):
    """The loop with neighbours that continue one line or one circle made into one piece, an arc up to a half turn."""
    def joined(a, b):
        if (a.centre is None) != (b.centre is None):
            return None
        if a.centre is None:
            (ax, ay), (bx, by) = a.tangent(False), b.tangent(False)
            return Piece(a.a, b.b) if abs(ax * by - ay * bx) < 1e-9 and ax * bx + ay * by > 0 else None
        if (math.dist(a.centre, b.centre) > SAME or abs(a.radius - b.radius) > SAME or a.turn != b.turn
                or abs(a.sweep()[1] + b.sweep()[1]) > math.pi + 1e-9):
            return None
        return Piece(a.a, b.b, a.centre, a.radius, a.turn)

    out = [loop[0]]
    for piece in loop[1:]:
        whole = joined(out[-1], piece)
        if whole:
            out[-1] = whole
        else:
            out.append(piece)
    if len(out) > 1:
        whole = joined(out[-1], out[0])
        if whole:
            out[0] = whole
            out.pop()
    return out


def _slope(solid, plane, piece):
    """How far a straight piece's wall leans into the material for each mm below the rim plane: 0 for a square corner,
    below 0 where the wall runs out under the face."""
    (x, y), (tx, ty) = piece.middle(), piece.tangent(False)
    inward = plane.direction((-ty, tx))
    start = plane.space((x, y))

    def wall(depth):
        out, into = -0.05, 0.05
        under = start.sub(plane.normal.scale(depth))
        for _ in range(30):
            middle = (out + into) / 2
            if solid.inside(under.add(inward.scale(middle))):
                into = middle
            else:
                out = middle
        return into

    lean = (wall(0.011) - wall(0.001)) / 0.01
    return 0.0 if abs(lean) < 1e-5 else lean


def edges(solid, plane, taken):
    """The chosen loops as plain numbers in space. inward points into the material, for a line; reflex says which ends
    of a piece turn right into the next, where the chamfer's two faces meet past the corner."""
    out = []
    for loop in map(_merged, taken):
        turns = []
        for i, piece in enumerate(loop):
            tx, ty = piece.tangent(True)
            ux, uy = loop[(i + 1) % len(loop)].tangent(False)
            turns.append(tx * uy - ty * ux < -1e-6)
        for i, piece in enumerate(loop):
            entry = {"a": plane.space(piece.a).list(), "b": plane.space(piece.b).list(),
                     "middle": plane.space(piece.middle()).list(), "reflex": [turns[i - 1], turns[i]],
                     "length": piece.length()}
            if piece.centre is None:
                tx, ty = piece.tangent(False)
                entry["inward"] = plane.direction((-ty, tx)).list()
                entry["slope"] = _slope(solid, plane, piece)
            else:
                entry["centre"] = plane.space(piece.centre).list()
                entry["radius"] = piece.radius
                entry["turn"] = piece.turn
            out.append(entry)
    return out
