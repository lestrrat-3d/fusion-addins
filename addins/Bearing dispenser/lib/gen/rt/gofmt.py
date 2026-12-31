# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""The fmt verbs the gallery uses in messages."""

import math
import re

from . import GoError

_VERB = re.compile(r"%([%gdsvwfq]|\.\d+f)")


def _g(value):
    """Go's %g: the shortest digits that read back, with an exponent below -4 or from 6 up."""
    if isinstance(value, (list, tuple)):
        return "[%s]" % " ".join(_g(item) for item in value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if not isinstance(value, float):
        return str(value)
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "+Inf" if value > 0 else "-Inf"
    if value == 0:
        return "-0" if math.copysign(1, value) < 0 else "0"
    mantissa, exponent = None, None
    for digits in range(0, 17):
        text = "%.*e" % (digits, value)
        if float(text) == value:
            mantissa, exponent = text.split("e")
            break
    exponent = int(exponent)
    if "." in mantissa:
        mantissa = mantissa.rstrip("0").rstrip(".")
    if exponent < -4 or exponent >= 6:
        return "%se%+03d" % (mantissa, exponent)
    significant = len(mantissa.lstrip("-").replace(".", ""))
    return "%.*f" % (max(significant - 1 - exponent, 0), value)


def sprintf(form, *args):
    values = iter(args)

    def one(match):
        verb = match.group(1)
        if verb == "%":
            return "%"
        value = next(values)
        if verb in ("w", "s", "v"):
            return value.message if isinstance(value, GoError) else _g(value)
        if verb == "g":
            return _g(value)
        if verb == "q":
            return '"%s"' % value
        return ("%" + verb) % value

    return _VERB.sub(one, form)


def errorf(form, *args):
    wrapped = None
    if "%w" in form:
        wrapped = next((a for a in args if isinstance(a, GoError)), None)
    return GoError(sprintf(form, *args), wrapped)


def new_error(message):
    return GoError(message)


def is_error(err, target):
    """errors.Is, following what each error wraps."""
    while err is not None:
        if err is target:
            return True
        err = err.wrapped
    return False
