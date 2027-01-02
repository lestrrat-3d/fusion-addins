# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""Gives a drawn Fusion sketch the constraints its plan carries, and reports whether Fusion calls it fully constrained.

Everything is measured from the sketch's own origin point, and nothing is fixed in place. Each place along an axis is
dimensioned once, and every other point at that place is lined up with the dimensioned one. The curves are drawn where
they belong first, so no constraint has to move anything. Two points that Fusion refuses to line up are held in another
way once everything else is in place. A constraint that is refused for good does not stop the build: the report lists it,
so that one run shows them all.
"""

import math
import time

import adsk.core
import adsk.fusion

from ..lib import addinkit as futil

ZERO = 1e-9  # mm
VALUE_LIMIT = 1e-6  # cm
AXIS_LENGTH = 10.0  # mm


class Report:
    """What every sketch of one build came to. problems also takes what is wrong with a whole component."""

    def __init__(self):
        self.sketches = self.full = 0
        self.seconds = 0.0
        self.problems = []
        # The sketches later features may use again, each with the plan's numbers it was drawn from, by component name and
        # the plan's number.
        self.drawn = {}
        # The construction planes, by component name, axis and distance from the origin.
        self.planes = {}

    def add(self, pen):
        drawing = pen.drawing
        self.sketches += 1
        full = drawing.isFullyConstrained
        self.full += bool(full)
        name = "sketch %d for %s" % (self.sketches, pen.at)
        futil.log("%s: fully constrained=%s dimensions=%d constraints=%d" % (
            name, full, drawing.sketchDimensions.count, drawing.geometricConstraints.count), force_console=True)
        found = list(pen.problems)
        if not full:
            loose = ["curve %s" % n for n, curve in pen.curves.items() if not curve.isFullyConstrained]
            loose += ["point %d" % n for n, point in pen.made.items() if not point.isFullyConstrained]
            found.append("not fully constrained, free: %s" % (", ".join(loose[:8]) or "not known"))
        self.problems += ["%s: %s" % (name, one) for one in found]

    def finish(self):
        futil.log("sketches fully constrained: %d of %d, constrained in %.1f s" % (
            self.full, self.sketches, self.seconds), force_console=True)


def joined(data):
    """The plan's points, each with the point it is drawn as: points the plan holds at one place become one point."""
    parent = list(range(len(data["points"])))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i

    def join(a, b):
        low, high = sorted((root(a), root(b)))
        parent[high] = low

    level = set()
    for c in data["constraints"]:
        if c[0] == "coincident":
            join(c[1], c[2])
        elif c[0] in ("h", "v") and abs(c[3]) <= ZERO:
            pair = tuple(sorted(c[1:3]))
            if (pair, "v" if c[0] == "h" else "h") in level:
                join(*pair)
            level.add((pair, c[0]))
    return [root(i) for i in range(len(parent))]


class Pen:
    """One sketch while it is drawn and constrained. place_at turns plan coordinates in mm into a sketch point's place.

    made holds the Fusion sketch point of each joined plan point, and curves the Fusion curve of each plan curve.
    """

    def __init__(self, drawing, data, place_at, at):
        self.drawing, self.data, self.place_at, self.at = drawing, data, place_at, at
        self.problems, self.made, self.curves = [], {}, {}
        # Every distance given so far: the point it runs from, whether it is horizontal, its size, the point it holds.
        self.held = []
        # The points that were lined up, as (the point it runs from, whether it is horizontal, its size, the point).
        self.level = []
        # Line-ups Fusion refused, to hold in another way at the end: the same four values, and what was refused.
        self.refused = []
        self.root = joined(data)
        start, across = place_at(0.0, 0.0), place_at(1.0, 0.0)
        # The plan's horizontal can be Fusion's vertical: Fusion chooses which way a sketch's axes run.
        turned = (abs(across.x - start.x), abs(across.y - start.y))
        self.swapped = turned[1] > turned[0]
        self.slanted = min(turned) > VALUE_LIMIT
        self._place_origin(start)

    def _place_origin(self, start):
        """The plan's origin is the sketch's origin point, or a point held at its two distances from that."""
        origin = self.drawing.originPoint
        here = origin.geometry
        if abs(here.z) > VALUE_LIMIT:
            self.problems.append("the sketch's origin point is off its plane")
            return
        dx, dy = (start.x - here.x) * 10, (start.y - here.y) * 10
        if max(abs(dx), abs(dy)) <= ZERO:
            self.made[0] = origin
            return
        self.made[0] = self.drawing.sketchPoints.add(start)
        # These two are already along Fusion's own axes.
        self._apart(origin, self.made[0], dx, True)
        self._apart(origin, self.made[0], dy, False)

    def point(self, index):
        """The Fusion point for a plan point, or its place while it has none."""
        index = self.root[index]
        return self.made[index] if index in self.made else self.place_at(*self.data["points"][index])

    def drew(self, index, point):
        self.made.setdefault(self.root[index], point)

    @staticmethod
    def _call(call, *args):
        """What the call made, or None, and why Fusion refused it, in brackets."""
        try:
            return call(*args), ""
        except RuntimeError as exc:
            return None, " (%s)" % str(exc).strip()

    def _try(self, what, call, *args):
        made, why = self._call(call, *args)
        if not made:
            self.problems.append("Fusion refused %s%s" % (what, why))
        return made

    def _dimension(self, what, value, call, *args, quiet=False):
        made = self._call(call, *args)[0] if quiet else self._try(what, call, *args)
        if made and abs(made.parameter.value - value) > VALUE_LIMIT:
            self.problems.append("%s measures %.7g, planned %.7g (cm)" % (what, made.parameter.value, value))
        return made

    def _apart(self, a, b, distance, across):
        """Holds b at its distance in mm from a, along Fusion's horizontal or its vertical. Fusion has no dimension of
        zero, so a zero distance is a constraint that lines the two points up. A distance that another point already has
        from a lines b up with that point: Fusion refuses some repeated distances as over-constraining."""
        rules = self.drawing.geometricConstraints
        name = "horizontal" if across else "vertical"
        line_up = rules.addVerticalPoints if across else rules.addHorizontalPoints
        if abs(distance) <= ZERO:
            self._line_up("a zero %s distance" % name, line_up, a, a, across, 0.0, b)
            return
        for start, along, size, point in self.held:
            if start is a and along == across and abs(size - distance) <= ZERO and point is not b:
                self._line_up("lining up two points at a %s distance of %g mm" % (name, abs(distance)), line_up, point,
                              a, across, distance, b)
                return
        self.held.append((a, across, distance, b))
        self._span(a, b, distance, across)

    def _line_up(self, what, call, point, a, across, distance, b):
        made, why = self._call(call, point, b)
        if made:
            self.level.append((a, across, distance, b))
        else:
            self.refused.append((a, across, distance, b, what + why))

    def _hold_refused(self):
        """Holds each point Fusion refused to line up in another way: the same again, now that the rest is held, then
        lined up with another point at its place, then at its distance from a point elsewhere. None of these says more
        than the refused one did, so the sketch comes out the same."""
        rules = self.drawing.geometricConstraints
        refused, self.refused = self.refused, []
        for a, across, distance, b, what in refused:
            line_up = rules.addVerticalPoints if across else rules.addHorizontalPoints
            along = [(size, point) for start, way, size, point in self.held + self.level
                     if start is a and way == across and point is not b]
            same = [point for size, point in along if abs(size - distance) <= ZERO]
            if abs(distance) <= ZERO:
                same.insert(0, a)
            if any(self._call(line_up, point, b)[0] for point in same):
                self.level.append((a, across, distance, b))
                self._recovered(what, "lining it up later")
                continue
            # The nearest first; a few tries are enough to tell that Fusion wants none.
            others = sorted((one for one in along if abs(one[0] - distance) > ZERO), key=lambda o: abs(o[0] - distance))
            for size, point in others[:4]:
                if self._span(point, b, distance - size, across, quiet=True):
                    self._recovered(what, "a distance of %g mm from another point" % abs(distance - size))
                    break
            else:
                self.problems.append("Fusion refused %s" % what)

    def _recovered(self, what, how):
        futil.log("%s: Fusion refused %s, then took %s" % (self.at, what, how), force_console=True)

    def _span(self, a, b, distance, across, quiet=False):
        """A dimension between two points along one direction. quiet leaves a refusal out of the problems."""
        kinds = adsk.fusion.DimensionOrientations
        name = "horizontal" if across else "vertical"
        p, q = a.geometry, b.geometry
        text = adsk.core.Point3D.create((p.x + q.x) / 2 + (0.0 if across else 0.2),
                                        (p.y + q.y) / 2 + (0.2 if across else 0.0), 0.0)
        add, kind = self.drawing.sketchDimensions.addDistanceDimension, (
            kinds.HorizontalDimensionOrientation if across else kinds.VerticalDimensionOrientation)
        return self._dimension("a %s distance of %g mm" % (name, abs(distance)), abs(distance) / 10, add, a, b, kind,
                               text, quiet=quiet)

    def _ends(self, line):
        _, a, b, _ = self.data["curves"][line]
        return self.data["points"][a], self.data["points"][b]

    def _wedge(self, first, second):
        """A place between two lines' directions, out from where they cross: it tells Fusion which angle is meant."""
        (ax, ay), (bx, by) = self._ends(first)
        (cx, cy), (dx, dy) = self._ends(second)
        ux, uy, vx, vy = bx - ax, by - ay, dx - cx, dy - cy
        t = ((cx - ax) * vy - (cy - ay) * vx) / (ux * vy - uy * vx)
        m, n = math.hypot(ux, uy), math.hypot(vx, vy)
        wx, wy = ux / m + vx / n, uy / m + vy / n
        size = math.hypot(wx, wy)
        return self.place_at(ax + t * ux + wx / size, ay + t * uy + wy / size)

    def _beside(self, curve):
        """A place for the text of a radius or diameter."""
        kind, center = curve[0], curve[1]
        x, y = self.data["points"][center]
        if kind == "circle":
            return self.place_at(x + curve[2] * 1.3, y)
        ax, ay = self.data["points"][curve[2]]
        return self.place_at(x + (ax - x) * 1.3, y + (ay - y) * 1.3)

    def constrain(self):
        """Applies the plan's constraints one for one."""
        if self.slanted:
            self.problems.append("the sketch's axes are not along the plan's")
        if self.slanted or 0 not in self.made:
            return  # nothing to measure from; the problem is in the list
        rules, sizes = self.drawing.geometricConstraints, self.drawing.sketchDimensions
        for number, c in enumerate(self.data["constraints"]):
            kind, rest = c[0], c[1:]
            what = "constraint %d, %s" % (number, kind)
            if kind in ("arc", "coincident"):
                continue  # a Fusion arc keeps its ends at one radius, and joined points are one point
            if kind in ("h", "v"):
                a, b = self.root[rest[0]], self.root[rest[1]]
                if a != b:
                    self._apart(self.made[a], self.made[b], rest[2], (kind == "h") != self.swapped)
            elif kind in ("horizontal", "vertical"):
                level = (kind == "horizontal") != self.swapped
                self._try(what, rules.addHorizontal if level else rules.addVertical, self.curves[rest[0]])
            elif kind == "equal":
                self._try(what, rules.addEqual, self.curves[rest[0]], self.curves[rest[1]])
            elif kind == "pointonline":
                self._try(what, rules.addCoincident, self.made[self.root[rest[0]]], self.curves[rest[1]])
            elif kind == "distance":
                a, b = self.made[self.root[rest[0]]], self.made[self.root[rest[1]]]
                p, q = a.geometry, b.geometry
                text = adsk.core.Point3D.create((p.x + q.x) / 2 + 0.1, (p.y + q.y) / 2 + 0.1, 0.0)
                self._dimension(what, rest[2] / 10, sizes.addDistanceDimension, a, b,
                                adsk.fusion.DimensionOrientations.AlignedDimensionOrientation, text)
            elif kind == "pointline":
                point, line = self.made[self.root[rest[0]]], self.curves[rest[1]]
                (ax, ay), (bx, by) = self._ends(rest[1])
                self._dimension(what, abs(rest[2]) / 10, sizes.addOffsetDimension, line, point,
                                self.place_at((ax + bx) / 2, (ay + by) / 2))
            elif kind == "angle":
                self._dimension(what, abs(rest[2]), sizes.addAngularDimension, self.curves[rest[0]],
                                self.curves[rest[1]], self._wedge(rest[0], rest[1]))
            elif kind in ("radius", "diameter"):
                add = sizes.addRadialDimension if kind == "radius" else sizes.addDiameterDimension
                text = self._beside(self.data["curves"][rest[0]])
                self._dimension(what, rest[1] / 10, add, self.curves[rest[0]], text)
            else:
                self.problems.append("no Fusion call for %s" % what)
        self._hold_refused()

    def axis(self, x, y, dx, dy):
        """A construction line from (x, y) along a direction, held by its two ends."""
        start = self.made.get(0) if max(abs(x), abs(y)) <= ZERO else None
        line = self.drawing.sketchCurves.sketchLines.addByTwoPoints(
            start or self.place_at(x, y), self.place_at(x + dx * AXIS_LENGTH, y + dy * AXIS_LENGTH))
        if not line:
            return None
        line.isConstruction = True
        self.curves["axis"] = line
        if self.slanted or 0 not in self.made:
            return line
        if not start:
            self._hold(self.made[0], line.startSketchPoint, x, y)
        self._hold(line.startSketchPoint, line.endSketchPoint, dx * AXIS_LENGTH, dy * AXIS_LENGTH)
        return line

    def _hold(self, a, b, x, y):
        self._apart(a, b, x, not self.swapped)
        self._apart(a, b, y, self.swapped)


def timed(report, call, *args):
    began = time.perf_counter()
    out = call(*args)
    report.seconds += time.perf_counter() - began
    return out
