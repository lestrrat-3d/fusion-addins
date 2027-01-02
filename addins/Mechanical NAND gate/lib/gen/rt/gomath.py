# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
import functools
import math

PI = math.pi


def abs_(x):
    return math.fabs(x)


def sqrt(x):
    return math.sqrt(x) if x >= 0 else math.nan


def hypot(x, y):
    return math.hypot(x, y)


def sin(x):
    return math.sin(x)


def cos(x):
    return math.cos(x)


def tan(x):
    return math.tan(x)


def is_nan(x):
    return math.isnan(x)


def is_inf(x, sign):
    """math.IsInf: sign picks the positive or negative infinity, or either when zero."""
    return (sign >= 0 and x == math.inf) or (sign <= 0 and x == -math.inf)


def inf(sign):
    return math.inf if sign >= 0 else -math.inf


def nan():
    return math.nan


def minimum(x, y):
    """math.Min: NaN if either is, and -0 below +0."""
    if x == -math.inf or y == -math.inf:
        return -math.inf
    if math.isnan(x) or math.isnan(y):
        return math.nan
    if x == 0 and y == 0:
        return x if math.copysign(1, x) < 0 else y
    return x if x < y else y


def maximum(x, y):
    """math.Max: NaN if either is, and +0 above -0."""
    if x == math.inf or y == math.inf:
        return math.inf
    if math.isnan(x) or math.isnan(y):
        return math.nan
    if x == 0 and y == 0:
        return y if math.copysign(1, x) < 0 else x
    return x if x > y else y


def builtin_min(*values):
    """Go's built-in min: NaN if any is, also beside an infinity, where math.Min gives the infinity."""
    return math.nan if any(map(math.isnan, values)) else functools.reduce(minimum, values)


def builtin_max(*values):
    return math.nan if any(map(math.isnan, values)) else functools.reduce(maximum, values)


def ceil(x):
    return math.copysign(float(math.ceil(x)), x) if math.isfinite(x) else x


def round_half_away(x):
    """math.Round: halves go away from zero."""
    if not math.isfinite(x):
        return x
    whole = math.trunc(x)
    if abs(x - whole) >= 0.5:
        whole += 1 if x > 0 else -1
    return math.copysign(float(whole), x)


def compare(x, y):
    """cmp.Compare: NaN sorts below everything."""
    if x != x:
        return 0 if y != y else -1
    if y != y:
        return 1
    return (x > y) - (x < y)


def sincos(x):
    return math.sin(x), math.cos(x)


def atan2(y, x):
    return math.atan2(y, x)


def acos(x):
    return math.acos(x) if -1 <= x <= 1 else math.nan


def asin(x):
    return math.asin(x) if -1 <= x <= 1 else math.nan


def copysign(x, y):
    return math.copysign(x, y)
