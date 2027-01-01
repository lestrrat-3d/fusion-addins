# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""Where lines and arcs of a sketch meet, and how near they come."""

import math

# Two curves that share an end come as near as one likes beside it. Nearer to it than this, only a crossing counts.
SHARED_LIMIT = 1e-5
# Two places nearer than this are one.
SAME_PLACE = 1e-9


class Segment:
    def __init__(self, line):
        self.start, self.end = _xy(line.start), _xy(line.end)
        self.length = math.dist(self.start, self.end)
        self.along = tuple((e - s) / self.length for s, e in zip(self.start, self.end))

    def near(self, p):
        """The distance from p to the segment."""
        t = sum((a - s) * d for a, s, d in zip(p, self.start, self.along))
        t = max(0.0, min(self.length, t))
        return math.dist(p, [s + t * d for s, d in zip(self.start, self.along)])


class Bow:
    """An arc, counterclockwise from start to end."""

    def __init__(self, arc):
        self.centre, self.start, self.end = _xy(arc.center), _xy(arc.start), _xy(arc.end)
        self.radius = math.dist(self.centre, self.start)
        self.begin = self._angle(self.start)
        self.sweep = (self._angle(self.end) - self.begin) % (2 * math.pi)

    def _angle(self, p):
        return math.atan2(p[1] - self.centre[1], p[0] - self.centre[0])

    def near(self, p):
        if (self._angle(p) - self.begin) % (2 * math.pi) <= self.sweep:
            return abs(math.dist(p, self.centre) - self.radius)
        return min(math.dist(p, self.start), math.dist(p, self.end))

    def at(self, x, y):
        """The point of the arc's circle in the direction (x, y) from its centre."""
        size = math.hypot(x, y)
        return self.centre[0] + self.radius * x / size, self.centre[1] + self.radius * y / size

    def middle(self):
        angle = self.begin + self.sweep / 2
        return self.at(math.cos(angle), math.sin(angle))

    def bulge(self):
        """The area between the arc and its chord."""
        return self.radius ** 2 * (self.sweep - math.sin(self.sweep)) / 2


def _xy(point):
    return point.x, point.y


def _second(a, b, end):
    """Where the full line or circle of a meets that of b besides at end, which both pass through. It is end again when
    they touch there without a corner. It is end mirrored, so nothing is lost to rounding however near the two are."""
    if isinstance(a, Segment) and isinstance(b, Segment):
        return end
    if isinstance(a, Segment):
        a, b = b, a
    if isinstance(b, Segment):
        x, y = b.along
    else:
        apart = math.dist(a.centre, b.centre)
        if not apart:
            return end
        x, y = (a.centre[1] - b.centre[1]) / apart, (b.centre[0] - a.centre[0]) / apart
    back = 2 * ((end[0] - a.centre[0]) * x + (end[1] - a.centre[1]) * y)
    return end[0] - back * x, end[1] - back * y


def _candidates(a, b):
    """Points that include every place where two curves' full line or circle meet, and where they come nearest."""
    points = [a.start, a.end, b.start, b.end] + [s.middle() for s in (a, b) if isinstance(s, Bow)]
    if isinstance(a, Segment) and isinstance(b, Segment):
        across = a.along[0] * b.along[1] - a.along[1] * b.along[0]
        if across:
            t = ((b.start[0] - a.start[0]) * b.along[1] - (b.start[1] - a.start[1]) * b.along[0]) / across
            points.append((a.start[0] + t * a.along[0], a.start[1] + t * a.along[1]))
        return points
    if isinstance(a, Segment):
        a, b = b, a
    if isinstance(b, Segment):
        nx, ny = -b.along[1], b.along[0]
        off = (b.start[0] - a.centre[0]) * nx + (b.start[1] - a.centre[1]) * ny
        points += [a.at(nx, ny), a.at(-nx, -ny)]
        foot, half = (off * nx, off * ny), a.radius ** 2 - off * off
        tx, ty = b.along
    else:
        dx, dy = b.centre[0] - a.centre[0], b.centre[1] - a.centre[1]
        apart = math.hypot(dx, dy)
        if not apart:
            return points
        points += [a.at(dx, dy), a.at(-dx, -dy), b.at(dx, dy), b.at(-dx, -dy)]
        off = (apart ** 2 + a.radius ** 2 - b.radius ** 2) / (2 * apart)
        foot, half = (off * dx / apart, off * dy / apart), a.radius ** 2 - off * off
        tx, ty = -dy / apart, dx / apart
    if half >= 0:
        for side in (math.sqrt(half), -math.sqrt(half)):
            points.append((a.centre[0] + foot[0] + side * tx, a.centre[1] + foot[1] + side * ty))
    return points


def problem(curves, limit):
    """Why the lines and arcs are not clear of each other, or an empty string. Curves that share an end may meet
    there only."""
    shapes = [(Bow if hasattr(c, "center") else Segment)(c) for c in curves]
    for i, a in enumerate(shapes):
        for j in range(i + 1, len(shapes)):
            b = shapes[j]
            ends = {p.index: _xy(p) for p in (curves[i].start, curves[i].end)}
            shared = [ends[p.index] for p in (curves[j].start, curves[j].end) if p.index in ends]
            if len(shared) == 1:  # with two, those are the only places where they meet
                p = _second(a, b, shared[0])
                if math.dist(p, shared[0]) >= SAME_PLACE and a.near(p) + b.near(p) < SAME_PLACE:
                    return "curves cross"
            for p in _candidates(a, b):
                if any(math.dist(p, s) < SHARED_LIMIT for s in shared):
                    continue
                gap = a.near(p) + b.near(p)
                if gap < SAME_PLACE:
                    return "curves cross"
                if gap < limit:
                    return "separate curves closer than %g mm" % limit
    return ""
