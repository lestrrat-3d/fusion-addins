# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""Lengths are plain numbers of mm here."""

import math


def millimeters(value):
    return value


def degrees(value):
    """An angle is a plain number of degrees here."""
    return value


def radians(value):
    """The angle in degrees, which is what this package holds."""
    return value * (180 / math.pi)
