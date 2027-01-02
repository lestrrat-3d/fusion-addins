# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""Stand-ins for what translated Go code uses, and the Go rules that differ from Python."""

import functools
import math


class GoError(Exception):
    """A Go error value. Translated code returns it; only the add-in's edge raises it."""

    def __init__(self, message, wrapped=None):
        super().__init__(message)
        self.message = message
        self.wrapped = wrapped

    def error(self):
        return self.message


def idiv(a, b):
    """Go's integer division, which truncates toward zero."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def imod(a, b):
    return a - b * idiv(a, b)


def fdiv(a, b):
    """Go's float division: dividing by zero gives an infinity or NaN."""
    if b != 0:
        return a / b
    if a == 0 or math.isnan(a):
        return math.nan
    return math.copysign(math.inf, a) * math.copysign(1.0, b)


def copy_array(values):
    return [v.copy() if hasattr(v, "copy") else v for v in values]


class Background:
    """A context that is never cancelled: a build runs to its end."""

    def err(self):
        return None


BACKGROUND = Background()


def contains(values, value):
    """slices.Contains, which never matches NaN."""
    return any(v == value for v in values)


def clone(values):
    return list(values)


class Record:
    """A value of an unnamed struct type."""

    def __init__(self, **fields):
        self.__dict__.update(fields)

    def copy(self):
        return Record(**self.__dict__)


def sort(values):
    """slices.Sort, which puts NaN first."""
    values.sort(key=lambda v: (v == v, v if v == v else 0))


def sort_func(values, compare):
    values.sort(key=functools.cmp_to_key(compare))


def compact_func(values, equal):
    """slices.CompactFunc: drops each value equal to the one before it."""
    out = values[:1]
    for value in values[1:]:
        if not equal(value, out[-1]):
            out.append(value)
    return out


def index_func(values, found):
    return next((i for i, value in enumerate(values) if found(value)), -1)


def bind(method, receiver):
    """A method value of a type that is a plain number or string here."""
    return lambda *args: method(receiver, *args)


class Given:
    """A pointer to a value of its own, for a Go field that may be left out. Zero is a value here, not a missing one."""

    def __init__(self, value):
        self.value = value

    def copy(self):
        return self


class Ref:
    """A pointer to a field: what Go's &x.f is when f is not a struct."""

    def __init__(self, owner, name):
        self.owner, self.name = owner, name

    @property
    def value(self):
        return getattr(self.owner, self.name)

    @value.setter
    def value(self, value):
        setattr(self.owner, self.name, value)

    def copy(self):
        return self


def concat(*lists):
    """slices.Concat."""
    return [value for values in lists for value in values]


def reverse(values):
    """slices.Reverse, which turns the list round in place."""
    values.reverse()
