# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""The pure half of decad: each operation is written into the plan instead of being computed."""

import math
from dataclasses import dataclass

from . import GoError, sketch
from .r3 import Vec, rotation

ALONG = "along"
AGAINST = "against"


@dataclass(frozen=True)
class Point2:
    u: float = 0.0
    v: float = 0.0

    def copy(self):
        return self


@dataclass(frozen=True)
class SketchLine:
    start: Point2 = Point2()
    end: Point2 = Point2()

    def copy(self):
        return self


@dataclass(frozen=True)
class Distance:
    d: float = 0.0
    dir: str = ALONG

    def copy(self):
        return self


@dataclass(frozen=True)
class DistanceSide:
    d: float = 0.0

    def copy(self):
        return self


@dataclass(frozen=True)
class TwoSided:
    """One side runs along the sketch's normal, two against it."""
    one: DistanceSide = None
    two: DistanceSide = None

    def copy(self):
        return self


@dataclass(frozen=True)
class CopyTransform:
    transform: object = None

    def copy(self):
        return self


@dataclass(frozen=True)
class CircularPattern:
    center: Vec = Vec()
    axis: Vec = Vec()
    count: int = 0

    def copy(self):
        return self


@dataclass(frozen=True)
class ConstructionAxis:
    origin: Vec = Vec()
    dir: Vec = Vec()

    def copy(self):
        return self


@dataclass(frozen=True)
class FullRevolution:
    def copy(self):
        return self


class Body:
    def __init__(self, document, number):
        self.document, self.number = document, number
        self.used = False

    def is_solid(self):
        return True


class Document:
    """One build's plan. expected, when given, holds the shapes the recorded builds had: for each, its operations. A
    build must follow one of them throughout."""

    def __init__(self, expected=None):
        self.expected = expected
        self.ops = []
        self.bodies = []
        self.empty = []
        self.drawings = []

    def add(self, op, at, **values):
        """Appends one operation and returns the body it makes."""
        if self.expected is not None:
            step = len(self.ops)
            same = [shape for shape in self.expected if step < len(shape) and shape[step]["kind"] == op]
            if not same:
                raise GoError("operation %d at %s is not the one the recorded build ran" % (step + 1, at))
            for number, joined in enumerate([values.get("sketch")] if "sketch" in values
                                            else [s["sketch"] for s in values.get("sections", [])]):
                same = [shape for shape in same if _joined_as(joined, shape[step]["sketch"] if "sketch" in shape[step]
                                                              else shape[step]["sections"][number]["sketch"])]
                if not same:
                    raise GoError("the sketch at %s is not joined as in the recorded build" % at)
            self.expected = same
        # A removal makes no body; its number is taken all the same, as the recorder counts operations.
        body = Body(self, len(self.ops) + 1)
        self.ops.append(dict(values, kind=op, at=at, output=body.number))
        return body

    def next_is(self, kind, body):
        """Whether the recorded build's next operation is of that kind, on that body."""
        step = len(self.ops)
        return any(step < len(shape) and shape[step]["kind"] == kind and shape[step]["inputs"] == [body.number]
                   for shape in self.expected or [])

    def number(self, drawing):
        """The number of a sketch, in order of first use. Operations that share a sketch share its number."""
        for number, known in enumerate(self.drawings):
            if known is drawing:
                return number + 1
        self.drawings.append(drawing)
        return len(self.drawings)

    def finish(self, body, component):
        """Records the component a finished body belongs to."""
        self.bodies.append({"body": body.number, "component": component})

    def root(self):
        return Container(self, "")

    def plan(self):
        if self.expected is not None and all(len(shape) != len(self.ops) for shape in self.expected):
            raise GoError("this size makes %d operations, the recorded build %d" % (
                len(self.ops), len(self.expected[0])))
        return {"ops": self.ops, "bodies": self.bodies, "empty": self.empty}


class Container:
    """A named group of bodies: a component in Fusion. Only one level under the root is supported."""

    def __init__(self, document, name):
        self.document, self.name = document, name

    def new_child(self, name):
        return self.child_named(name)

    def child_named(self, name):
        if self.name:
            return None, GoError("decad: a container inside a container is not supported")
        return Container(self.document, name), None

    def add_body(self, body):
        if not self.name or body.used:
            return GoError("decad: cannot add the body")
        self.document.finish(body, self.name)
        return None


def _joined_as(data, recorded):
    return sketch.structure(data) == sketch.structure(recorded)


def _drawn(document, drawing, *profiles):
    frame = drawing.plane.frame
    return {"frame": {"origin": frame.o.list(), "u": frame.du.list(), "v": frame.dv.list()},
            "drawing": document.number(drawing), "sketch": drawing.data(),
            "regions": [sketch.region_key(p.outer, p.holes) for p in profiles]}


def _heights(extent):
    """How far an extent reaches along the sketch's normal and against it, and an error."""
    up = down = 0.0
    if isinstance(extent, Distance):
        up, down = (extent.d, 0.0) if extent.dir == ALONG else (0.0, extent.d)
        sides = (extent.d,)
    elif isinstance(extent, TwoSided) and isinstance(extent.one, DistanceSide) and isinstance(extent.two, DistanceSide):
        sides = up, down = extent.one.d, extent.two.d
    else:
        sides = ()
    if not sides or not all(side > 0 for side in sides):
        return {}, GoError("decad: only positive distances from the sketch are supported")
    return {"up": up, "down": down}, None


def _full_turn(drawing, axis, extent):
    """The axis of a full revolution as plain numbers, and an error."""
    frame = drawing.plane.frame
    normal = frame.normal()
    if isinstance(axis, SketchLine):
        start = frame.point(axis.start.u, axis.start.v)
        axis = ConstructionAxis(start, frame.point(axis.end.u, axis.end.v).sub(start).unit())
    if not isinstance(extent, FullRevolution):
        return {}, GoError("decad: only a full revolution is supported")
    if abs(axis.dir.dot(normal)) > 1e-12 or abs(axis.origin.sub(frame.o).dot(normal)) > 1e-9:
        return {}, GoError("decad: the revolve axis is not in the sketch plane")
    return {"axis": {"origin": axis.origin.list(), "dir": axis.dir.list()}, "extent": "full"}, None


class RevolveCommand:
    def __init__(self, document, drawing, profile, axis, extent):
        self.document, self.drawing, self.profile = document, drawing, profile
        self.axis, self.extent = axis, extent

    def do(self, ctx, at=""):
        turn, error = _full_turn(self.drawing, self.axis, self.extent)
        if error:
            return None, error
        return self.document.add("revolve", at, inputs=[], **turn,
                                 **_drawn(self.document, self.drawing, self.profile)), None


class _Sweep:
    """An extrude or a cut extrude. Its reach is measured from start, which lies along the sketch's normal."""
    start = 0.0

    def start_offset(self, distance):
        self.start = distance
        return self


class ExtrudeCommand(_Sweep):
    lean = 0.0

    def taper(self, angle):
        """The angle the walls lean by: the section narrows away from the start when it is positive."""
        self.lean = math.radians(angle)
        return self

    def __init__(self, document, drawing, profile, extent):
        self.document, self.drawing, self.profile, self.extent = document, drawing, profile, extent

    def do(self, ctx, at=""):
        heights, error = _heights(self.extent)
        if error:
            return None, error
        if self.lean:
            heights["taper"] = self.lean
        return self.document.add("extrude", at, inputs=[], start=self.start, **heights,
                                 **_drawn(self.document, self.drawing, self.profile)), None


class CutCommand:
    def __init__(self, target, tool):
        self.target, self.tool = target, tool

    def do(self, ctx, at=""):
        for body in (self.target, self.tool):
            if body.used:
                return None, GoError("decad: a body that was used up")
        self.target.used = self.tool.used = True
        return self.target.document.add("cut", at, inputs=[self.target.number, self.tool.number]), None


class CutExtrudeCommand(_Sweep):
    def __init__(self, target, drawing, profiles, extent):
        self.target, self.drawing, self.profiles, self.extent = target, drawing, profiles, extent

    def do(self, ctx, at=""):
        heights, error = _heights(self.extent)
        if error or not self.profiles:
            return None, error or GoError("decad: a cut without a profile")
        if self.target.used:
            return None, GoError("decad: a body that was used up")
        self.target.used = True
        document = self.target.document
        return document.add("cutextrude", at, inputs=[self.target.number], start=self.start, **heights,
                            **_drawn(document, self.drawing, *self.profiles)), None


class CutRevolveCommand:
    def __init__(self, target, drawing, profiles, axis, extent):
        self.target, self.drawing, self.profiles = target, drawing, profiles
        self.axis, self.extent = axis, extent

    def do(self, ctx, at=""):
        turn, error = _full_turn(self.drawing, self.axis, self.extent)
        if error or not self.profiles:
            return None, error or GoError("decad: a cut without a profile")
        if self.target.used:
            return None, GoError("decad: a body that was used up")
        self.target.used = True
        document = self.target.document
        return document.add("cutrevolve", at, inputs=[self.target.number], **turn,
                            **_drawn(document, self.drawing, *self.profiles)), None


class LoftCommand:
    def __init__(self, document, drawings, profiles):
        self.document, self.drawings, self.profiles = document, drawings, profiles

    def do(self, ctx, at=""):
        sections = [_drawn(self.document, drawing, profile) for drawing, profile in zip(self.drawings, self.profiles)]
        return self.document.add("loft", at, inputs=[], sections=sections), None


class CopyCommand:
    def __init__(self, source):
        self.source, self.placement = source, None

    def place(self, placement):
        self.placement = placement
        return self

    def do(self, ctx, at=""):
        if self.source.used:
            return None, GoError("decad: a body that was used up")
        moved = {}
        if self.placement is not None:
            if not isinstance(self.placement, CopyTransform):
                return None, GoError("decad: only a copy placed by a transform is supported")
            moved = {"matrix": _matrix(self.placement.transform)}
        return self.source.document.add("copy", at, inputs=[self.source.number], **moved), None


class IntersectCommand:
    def __init__(self, a, b):
        self.a, self.b = a, b

    def do(self, ctx, at=""):
        if self.a is self.b or self.a.used or self.b.used:
            return None, GoError("decad: a body that was used up")
        self.a.used = self.b.used = True
        return self.a.document.add("intersect", at, inputs=[self.a.number, self.b.number]), None


class RemoveCommand:
    def __init__(self, body):
        self.body = body

    def do(self, ctx, at=""):
        if self.body.used:
            return GoError("decad: a body that was used up")
        self.body.used = True
        self.body.document.add("remove", at, inputs=[self.body.number])
        return None


class UnionCommand:
    def __init__(self, bodies):
        self.bodies = bodies

    def do(self, ctx, at=""):
        if len(self.bodies) < 2 or len(set(map(id, self.bodies))) != len(self.bodies):
            return None, GoError("decad: a union needs two or more different bodies")
        if any(body.used for body in self.bodies):
            return None, GoError("decad: a body that was used up")
        for body in self.bodies:
            body.used = True
        return self.bodies[0].document.add("union", at, inputs=[b.number for b in self.bodies]), None


def _matrix(m):
    return {"x": m.ex.list(), "y": m.ey.list(), "z": m.ez.list(), "t": m.t.list()}


class TransformCommand:
    def __init__(self, body, transform):
        self.body, self.transform = body, transform

    def do(self, ctx, at=""):
        if self.body.used:
            return None, GoError("decad: a body that was used up")
        self.body.used = True
        return self.body.document.add("transform", at, inputs=[self.body.number],
                                      matrix=_matrix(self.transform)), None


@dataclass(frozen=True)
class MirrorFrame:
    frame: object = None

    def copy(self):
        return self


class MirroredCopyCommand:
    def __init__(self, source, plane):
        self.source, self.plane = source, plane

    def do(self, ctx, at=""):
        if self.source.used:
            return None, GoError("decad: a body that was used up")
        frame = self.plane.frame
        return self.source.document.add("mirror", at, inputs=[self.source.number], frame={
            "origin": frame.o.list(), "u": frame.du.list(), "v": frame.dv.list()}), None


def mirrored_copy(source, plane):
    return MirroredCopyCommand(source, plane)


class PatternCopiesCommand:
    def __init__(self, source, pattern):
        self.source, self.pattern = source, pattern

    def do(self, ctx, at=""):
        """The copies without the source. Each is an operation of its own, which holds its place."""
        axis, count = self.pattern.axis, self.pattern.count
        if self.source.used:
            return None, GoError("decad: a body that was used up")
        if self.pattern.center != Vec() or count < 2:
            return None, GoError("decad: only a pattern of two or more round an axis through the origin is supported")
        out = []
        for i in range(1, count):
            turn, error = rotation(axis, 360 * i / count)
            if error:
                return None, error
            out.append(self.source.document.add(
                "pattern", at, inputs=[self.source.number], count=count, instance=i, matrix=_matrix(turn),
                axis={"origin": self.pattern.center.list(), "dir": axis.list()}))
        return out, None


def pattern_copies(source, pattern):
    return PatternCopiesCommand(source, pattern)


def loft(document, drawing0, profile0, drawing1, profile1):
    return LoftCommand(document, (drawing0, drawing1), (profile0, profile1))


def copy(source):
    return CopyCommand(source)


def intersect(a, b):
    return IntersectCommand(a, b)


def remove(body):
    return RemoveCommand(body)


def revolve(document, drawing, profile, axis, extent):
    return RevolveCommand(document, drawing, profile, axis, extent)


def extrude(document, drawing, profile, extent):
    return ExtrudeCommand(document, drawing, profile, extent)


def cut(target, tool):
    return CutCommand(target, tool)


def cut_extrude(target, drawing, profiles, extent):
    return CutExtrudeCommand(target, drawing, profiles, extent)


def cut_revolve(target, drawing, profiles, axis, extent):
    return CutRevolveCommand(target, drawing, profiles, axis, extent)


def chamfer_large_outer(ctx, body, *heights):
    """Stands for nandgate.chamfered, which chamfers the outer loop of each large face at the heights. The plan names
    the rule; the add-in finds the edges in Fusion. Whether any face is large enough is what the recorded build found.
    See docs/nandgate/deviations.md."""
    if body.used:
        return None, GoError("decad: a body that was used up")
    document = body.document
    if not document.next_is("chamfer", body):
        return body, None
    body.used = True
    return document.add("chamfer", "nandgate.chamfered", inputs=[body.number], normal=[0.0, 0.0, 1.0],
                        offsets=list(heights), size=0.5, min_area=400.0, min_length=0.0, outer=True), None


def fillet_underhead(ctx, blank, size):
    """Stands for fastener.filletUnderhead, which finds the edge on the finished body. The plan names the edge instead:
    the circle of the shank's radius in the head's underside, which is at z = 0 of the bolt's own frame. See
    docs/fastener/deviations.md."""
    if blank.used:
        return None, GoError("decad: a body that was used up")
    blank.used = True
    return blank.document.add("underhead", "filletUnderhead", inputs=[blank.number],
                              radius=size.socket_cap.underhead_radius, shank=size.shank_diameter / 2, height=0.0), None


def union(*bodies):
    return UnionCommand(bodies)


def transform(body, xf):
    return TransformCommand(body, xf)
