# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""The pure half of decad: each operation is written into the plan instead of being computed."""

from dataclasses import dataclass

from . import GoError, sketch
from .r3 import Vec

ALONG = "along"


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


def _drawn(drawing, profile):
    frame = drawing.plane.frame
    return {"frame": {"origin": frame.o.list(), "u": frame.du.list(), "v": frame.dv.list()},
            "sketch": drawing.data(), "region": sketch.region_key(profile.outer, profile.holes)}


class RevolveCommand:
    def __init__(self, document, drawing, profile, axis, extent):
        self.document, self.drawing, self.profile = document, drawing, profile
        self.axis, self.extent = axis, extent

    def do(self, ctx, at=""):
        frame = self.drawing.plane.frame
        normal = frame.normal()
        axis = self.axis
        if isinstance(axis, SketchLine):
            start = frame.point(axis.start.u, axis.start.v)
            axis = ConstructionAxis(start, frame.point(axis.end.u, axis.end.v).sub(start).unit())
        if not isinstance(self.extent, FullRevolution):
            return None, GoError("decad: only a full revolution is supported")
        if abs(axis.dir.dot(normal)) > 1e-12 or abs(axis.origin.sub(frame.o).dot(normal)) > 1e-9:
            return None, GoError("decad: the revolve axis is not in the sketch plane")
        body = self.document.add("revolve", at, inputs=[],
                                 axis={"origin": axis.origin.list(), "dir": axis.dir.list()}, extent="full",
                                 **_drawn(self.drawing, self.profile))
        return body, None


class ExtrudeCommand:
    def __init__(self, document, drawing, profile, extent):
        self.document, self.drawing, self.profile, self.extent = document, drawing, profile, extent

    def do(self, ctx, at=""):
        if not (isinstance(self.extent, Distance) and self.extent.dir == ALONG and self.extent.d > 0):
            return None, GoError("decad: only a positive distance along the normal is supported")
        body = self.document.add("extrude", at, inputs=[], distance=self.extent.d,
                                 **_drawn(self.drawing, self.profile))
        return body, None


class CutCommand:
    def __init__(self, target, tool):
        self.target, self.tool = target, tool

    def do(self, ctx, at=""):
        for body in (self.target, self.tool):
            if body.used:
                return None, GoError("decad: a body that was used up")
        self.target.used = self.tool.used = True
        return self.target.document.add("cut", at, inputs=[self.target.number, self.tool.number]), None


class CutExtrudeCommand:
    def __init__(self, target, drawing, profiles, extent):
        self.target, self.drawing, self.profiles, self.extent = target, drawing, profiles, extent

    def do(self, ctx, at=""):
        if len(self.profiles) != 1:
            return None, GoError("decad: a cut extrude of one profile only is supported")
        if not (isinstance(self.extent, Distance) and self.extent.dir == ALONG and self.extent.d > 0):
            return None, GoError("decad: only a positive distance along the normal is supported")
        if self.target.used:
            return None, GoError("decad: a body that was used up")
        self.target.used = True
        return self.target.document.add("cutextrude", at, inputs=[self.target.number], distance=self.extent.d,
                                        **_drawn(self.drawing, self.profiles[0])), None


class LoftCommand:
    def __init__(self, document, drawings, profiles):
        self.document, self.drawings, self.profiles = document, drawings, profiles

    def do(self, ctx, at=""):
        sections = [_drawn(drawing, profile) for drawing, profile in zip(self.drawings, self.profiles)]
        return self.document.add("loft", at, inputs=[], sections=sections), None


class CopyCommand:
    def __init__(self, source):
        self.source = source

    def do(self, ctx, at=""):
        if self.source.used:
            return None, GoError("decad: a body that was used up")
        return self.source.document.add("copy", at, inputs=[self.source.number]), None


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


class TransformCommand:
    def __init__(self, body, transform):
        self.body, self.transform = body, transform

    def do(self, ctx, at=""):
        if self.body.used:
            return None, GoError("decad: a body that was used up")
        self.body.used = True
        m = self.transform
        return self.body.document.add("transform", at, inputs=[self.body.number], matrix={
            "x": m.ex.list(), "y": m.ey.list(), "z": m.ez.list(), "t": m.t.list()}), None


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
