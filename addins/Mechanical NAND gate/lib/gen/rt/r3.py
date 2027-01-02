# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""Vectors and frames, in mm."""

import math
from dataclasses import dataclass, replace

from . import GoError


@dataclass(frozen=True)
class Vec:
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    def copy(self):
        return self

    def replaced(self, **fields):
        """A Vec with those fields changed, which is what Go's assignment to a field of a copy gives."""
        return replace(self, **fields)

    def add(self, o):
        return Vec(self.x + o.x, self.y + o.y, self.z + o.z)

    def sub(self, o):
        return Vec(self.x - o.x, self.y - o.y, self.z - o.z)

    def scale(self, k):
        return Vec(self.x * k, self.y * k, self.z * k)

    def dot(self, o):
        return self.x * o.x + self.y * o.y + self.z * o.z

    def cross(self, o):
        return Vec(self.y * o.z - self.z * o.y, self.z * o.x - self.x * o.z, self.x * o.y - self.y * o.x)

    def length(self):
        return math.sqrt(self.dot(self))

    def unit(self):
        return self.scale(1.0 / self.length())

    def list(self):
        return [self.x, self.y, self.z]


@dataclass(frozen=True)
class Frame:
    o: Vec = Vec()
    du: Vec = Vec(1.0, 0.0, 0.0)
    dv: Vec = Vec(0.0, 1.0, 0.0)

    def copy(self):
        return self

    def origin(self):
        return self.o

    def u(self):
        return self.du

    def v(self):
        return self.dv

    def is_valid(self):
        return (all(math.isfinite(c) for c in self.o.list() + self.du.list() + self.dv.list())
                and abs(self.du.length() - 1) < 1e-9 and abs(self.dv.length() - 1) < 1e-9
                and abs(self.du.dot(self.dv)) < 1e-9)

    def normal(self):
        return self.du.cross(self.dv)

    def point(self, x, y):
        """The position of the point (x, y) of this frame's plane."""
        return self.o.add(self.du.scale(x)).add(self.dv.scale(y))


def new_frame(origin, u, v):
    """An orthonormal frame with u kept and v made square to it."""
    if not all(math.isfinite(c) for c in origin.list()):
        return Frame(), GoError("r3: non-finite value")
    if not all(math.isfinite(c) for c in u.list() + v.list()) or u.length() == 0:
        return Frame(), GoError("r3: degenerate frame")
    u = u.unit()
    v = v.sub(u.scale(v.dot(u)))
    if v.length() <= 1e-12:
        return Frame(), GoError("r3: degenerate frame")
    return Frame(origin, u, v.unit()), None


@dataclass(frozen=True)
class Transform:
    """A rigid motion: ex, ey and ez are where the axes' directions go, t where the origin goes."""

    ex: Vec = Vec(1.0, 0.0, 0.0)
    ey: Vec = Vec(0.0, 1.0, 0.0)
    ez: Vec = Vec(0.0, 0.0, 1.0)
    t: Vec = Vec()

    def copy(self):
        return self

    def apply_dir(self, d):
        return self.ex.scale(d.x).add(self.ey.scale(d.y)).add(self.ez.scale(d.z))

    def apply(self, p):
        return self.apply_dir(p).add(self.t)

    def unapply_dir(self, d):
        return Vec(d.dot(self.ex), d.dot(self.ey), d.dot(self.ez))

    def unapply(self, p):
        return self.unapply_dir(p.sub(self.t))

    def then(self, after):
        return Transform(after.apply_dir(self.ex), after.apply_dir(self.ey), after.apply_dir(self.ez),
                         after.apply(self.t)), None


def from_frame(frame):
    if not frame.is_valid():
        return Transform(), GoError("r3: degenerate frame")
    return Transform(frame.du, frame.dv, frame.normal(), frame.o), None


def translation(v):
    if not all(math.isfinite(c) for c in v.list()):
        return Transform(), GoError("r3: non-finite value")
    return Transform(t=v), None


def rotation(axis, degrees):
    """A right-handed turn of degrees about an axis through the origin."""
    if not all(math.isfinite(c) for c in axis.list()) or axis.length() == 0:
        return Transform(), GoError("r3: degenerate axis")
    if not math.isfinite(degrees):
        return Transform(), GoError("r3: non-finite value")
    n = axis.unit()
    radians = degrees * (math.pi / 180)
    sin, cos = math.sin(radians), math.cos(radians)
    # A quarter turn about a main axis is exact, as in Go.
    if math.fmod(abs(degrees), 90) == 0 and sum(1 for c in axis.list() if c != 0) == 1:
        sin, cos = float(round(sin)), float(round(cos))

    def turned(v):
        out = v.scale(cos).add(n.cross(v).scale(sin)).add(n.scale(n.dot(v) * (1 - cos)))
        return Vec(out.x + 0.0, out.y + 0.0, out.z + 0.0)

    return Transform(turned(Vec(1.0, 0.0, 0.0)), turned(Vec(0.0, 1.0, 0.0)), turned(Vec(0.0, 0.0, 1.0))), None


def identity():
    return Transform()


def rotation_around(center, axis, degrees):
    """A right-handed turn about an axis through center."""
    turn, error = rotation(axis, degrees)
    if error:
        return Transform(), error
    return Transform(turn.ex, turn.ey, turn.ez, center.sub(turn.apply_dir(center))), None
