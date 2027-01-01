"""Named feature points of the dispenser and its test section, written by hand from the sizes in
models/bearingdispenser/instructions.md and not from the plan, so a mistake the plan and its own points share still
shows. All lengths are mm.

"body" numbers the finished bodies: the body, the floor, the left lever, the right lever and, on the whole dispenser,
the wall adapter. The adapter's knobs take their sizes from features/hsw/instructions.md.
"""

import copy
import math

BODY, FLOOR, LEFT, RIGHT, ADAPTER = 0, 1, 2, 3, 4
PITCH = 25.7
PIVOT_X = 7.65
SECTION_TOP = 30.0
BODY_TOP = 100.0
FLOOR_BOTTOM = -4.0
# The adapter runs from the floor's underside to 0.2 under the back slot's top.
ADAPTER_MIDDLE = (FLOOR_BOTTOM + 79.8) / 2
# The knobs' places on the adapter's back, as for a plate 45.2 wide and 83.8 high, in two columns.
HEX_PITCH = 23.6
COLUMN = HEX_PITCH * math.sqrt(3) / 4
KNOBS = [(-COLUMN, 1.25), (COLUMN, 0.75), (-COLUMN, -0.75), (COLUMN, -1.25)]
DROPPED = [(-COLUMN, 0.25), (COLUMN, -0.25)]
# The slot floor and the underside of the strip, above the face the knob stands on.
SLOT_FLOOR, STRIP_BOTTOM = 4.98, 5.0
SIDEWAYS = (0.0, 0.37, -0.37, 1.3, -1.3)


def _knobs(od, features, faces):
    """The four knobs on the adapter's back face, which lies 3.35 behind the body's back."""
    back = od / 2 + 3.35 + 13.7 + 7.4 + 3.35

    def place(centre, face, out, along, height):
        angle = math.radians(90 + 60 * face)
        x = out * math.cos(angle) - along * math.sin(angle)
        y = out * math.sin(angle) + along * math.cos(angle)
        return [centre[0] - x, back + height, centre[1] + y]

    def feature(name, knob, inside, centre, face, out, height, along=0.0, reach=0.0, depths=()):
        points = [place(centre, face, out, along + side, height) for side in SIDEWAYS if abs(side) <= reach]
        points += [place(centre, face, out, along, depth) for depth in depths]
        features.append({"name": name, "body": ADAPTER, "knob": knob, "inside": inside, "points": points})

    def at(column, row):
        return PITCH / 2 + column, ADAPTER_MIDDLE + row * HEX_PITCH

    for knob, (column, row) in enumerate(KNOBS):
        name, centre = "knob %d" % (knob + 1), at(column, row)
        feature(name + " bore", knob, False, centre, 0, 0.0, 4.0)
        for face in range(6):
            side = "%s face %d " % (name, face + 1)
            feature(side + "wall", knob, True, centre, face, 7.25, 4.0, reach=1.3)
            feature(side + "slot", knob, False, centre, face, 8.65, 6.0, reach=1.3)
            feature(side + "window", knob, False, centre, face, 9.5, 4.5, reach=1.3)
            feature(side + "strip", knob, True, centre, face, 9.45, 6.0, reach=1.3)
            feature(side + "catch", knob, True, centre, face, 10.1, 5.85, reach=0.37)
            # Beside the window the slot floor lies 0.02 below the strip.
            feature(side + "over the slot floor", knob, False, centre, face, 8.65, 4.99, along=3.4, reach=0.37,
                    depths=(4.985, 4.995))
            feature(side + "under the slot floor", knob, True, centre, face, 8.65, 4.97, along=3.4, reach=0.37,
                    depths=(4.965, 4.975))
            feature(side + "over the strip's underside", knob, True, centre, face, 9.45, 5.01, reach=1.3,
                    depths=(5.005, 5.015))
            feature(side + "under the strip", knob, False, centre, face, 9.45, 4.99, reach=1.3,
                    depths=(4.985, 4.995))
            for what, level in (("slot floor", SLOT_FLOOR), ("strip underside", STRIP_BOTTOM)):
                faces.append({"name": side + what, "body": ADAPTER, "level": back + level, "centre": list(centre),
                              "face": face})
    for number, (column, row) in enumerate(DROPPED):
        feature("empty place %d" % (number + 1), None, False, at(column, row), 0, 7.25, 4.0, reach=1.3)


def _lever(feature, side, x, pivot_y, toward_middle, lever, bump):
    """The bump on the nose, and the slot for the rubber band. The right lever is the left one turned over."""
    nose_x, nose_y, nose = -7.283, 3.350, 6.0

    def point(name, inside, dx, dy):
        feature("%s lever %s" % (side, name), lever, inside, x + dx * toward_middle, pivot_y + dy, 1.6)

    # The bump points straight ahead after the lever's full turn of 49.4 degrees. Its round has a radius of 6 - 1.25 B.
    ahead, radius = math.radians(270 - 49.401), nose - 1.25 * bump
    centre = nose + bump - radius
    for angle in (0, 20, 40):
        for what, out, inside in (("under", -0.05, True), ("beyond", 0.05, False)):
            turned = ahead + math.radians(angle)
            point("%s the bump at %d degrees" % (what, angle), inside,
                  nose_x + centre * math.cos(ahead) + (radius + out) * math.cos(turned),
                  nose_y + centre * math.sin(ahead) + (radius + out) * math.sin(turned))
    # The slot is 1.5 wide and slants at 45 degrees up to its round end.
    diagonal = math.sqrt(0.5)
    for name, inside, along, across in (("slot's round end", False, 0.7, 0.0),
                                        ("past the slot's round end", True, 0.8, 0.0),
                                        ("slot", False, -1.5, 0.0),
                                        ("slot's arm side", False, -1.5, 0.7), ("arm beside the slot", True, -1.5, 0.8),
                                        ("slot's hook side", False, -1.5, -0.7),
                                        ("hook beside the slot", True, -1.5, -0.8)):
        point(name, inside, -3.25 + (along + across) * diagonal, 8.25 + (along - across) * diagonal)


def named(values):
    """(features, face readings). The rim chamfers' setbacks are held by the planned faces and by the points here."""
    od = values["od"]
    lane = od + 0.7
    outer = lane / 2 + 2.4
    pivot_y = od / 2 + 3.35
    features = []

    def feature(name, body, inside, *point):
        features.append({"name": name, "body": body, "inside": inside, "points": [list(point)]})

    pivots = (("left", PIVOT_X, 1.0, LEFT), ("right", PITCH - PIVOT_X, -1.0, RIGHT))
    for side, x, toward_middle, lever in pivots:
        # The screw's head pocket, and the two layers that bridge it.
        feature(side + " screw pocket", FLOOR, False, x + 1.8, pivot_y, -3.0)
        feature(side + " beside the screw pocket", FLOOR, True, x + 3.5, pivot_y, -3.0)
        feature(side + " bridge slot along X", FLOOR, False, x + 1.8, pivot_y, -1.8)
        feature(side + " bridge slot along Y", FLOOR, True, x, pivot_y + 1.8, -1.8)
        feature(side + " bridge square corner", FLOOR, False, x + 1.1, pivot_y + 1.1, -1.4)
        feature(side + " beside the bridge square", FLOOR, True, x + 1.8, pivot_y, -1.4)
        # The levers turn with 0.1 to spare under and over, clear of the floor and the body.
        beside = x + 3.8 * toward_middle
        for what, body, inside, z in (("floor under the lever", FLOOR, True, -0.05),
                                      ("gap under the lever over the floor", FLOOR, False, 0.05),
                                      ("gap under the lever", lever, False, 0.05),
                                      ("lever bottom", lever, True, 0.15),
                                      ("lever top", lever, True, 3.05),
                                      ("gap over the lever", lever, False, 3.15),
                                      ("gap over the lever under the body", BODY, False, 3.15),
                                      ("body over the lever", BODY, True, 3.25)):
            feature("%s %s" % (side, what), body, inside, beside, pivot_y, z)
        feature(side + " collar", FLOOR, True, x + 2.5, pivot_y, 1.6)
        feature(side + " gap round the collar", FLOOR, False, x + 2.7, pivot_y, 1.6)
        feature(side + " gap in the bore", lever, False, x + 2.7, pivot_y, 1.6)
        feature(side + " lever round the bore", lever, True, x + 2.9, pivot_y, 1.6)

        _lever(feature, side, x, pivot_y, toward_middle, lever, values["lever_bump"])

    # The floor's ramps: two rounds of radius 2 with a straight 20 degree piece between, up to a 0.4 flat.
    notch = 0.3 * od
    radius, angle, sunk = 2.0, math.radians(20), 0.05
    y0 = -(math.sqrt(od * od / 4 - notch * notch) + 0.6)
    y1, z1 = y0 - radius * math.sin(angle), radius * (1 - math.cos(angle)) - sunk
    ramp = (1.0 + sunk - 2 * radius * (1 - math.cos(angle))) / math.tan(angle)
    y2, z2 = y1 - ramp, z1 + ramp * math.tan(angle)
    crest = y2 - radius * math.sin(angle)
    for side, centre in (("left", 0.0), ("right", PITCH)):
        x = centre + (lane / 2 - 0.35) - 1.0
        feature(side + " under the ramp's crest", FLOOR, True, x, crest - 0.2, 0.95)
        feature(side + " over the ramp's crest", FLOOR, False, x, crest - 0.2, 1.05)
        feature(side + " under mid ramp", FLOOR, True, x, (y1 + y2) / 2, (z1 + z2) / 2 - 0.05)
        feature(side + " over mid ramp", FLOOR, False, x, (y1 + y2) / 2, (z1 + z2) / 2 + 0.05)

    # The 0.5 chamfers on the outer left wall, at (in from the wall, in from the face).
    section = bool(values.get("test_section", 1.0))
    top = SECTION_TOP if section else BODY_TOP
    for what, body, face, inward in (("top", BODY, top, -1.0), ("underside", FLOOR, FLOOR_BOTTOM, 1.0)):
        for s, h, inside in ((0.22, 0.22, False), (0.28, 0.28, True), (0.1, 0.36, False), (0.36, 0.1, False)):
            feature("%s rim at %g by %g" % (what, s, h), body, inside, -outer + s, 0.0, face + inward * h)
    faces = []
    if not section:
        _knobs(od, features, faces)
    return features, faces


def broken(plan):
    """Plans of wrong shapes, each of which the checks must refuse."""
    out = {}
    chamfers = [i for i, op in enumerate(plan["ops"]) if op["kind"] == "chamfer"]
    for i in (chamfers[0], chamfers[-1]):
        for name, change in (("a chamfer of 0.4", {"size": 0.4, "depth": 0.4}), ("an uneven chamfer", {"depth": 0.4}),
                             ("a missing chamfer", {"kind": "copy"})):
            wrong = copy.deepcopy(plan)
            wrong["ops"][i].update(change)
            out["%s at step %d" % (name, i + 1)] = wrong
    # Only the whole dispenser chamfers the body's back, and only it has knobs.
    if any(op["kind"] == "chamfer" and op["normal"][1] == 1.0 for op in plan["ops"]):
        out["a knob without its 0.02 mm step"] = _without_step(plan)
    return out


def _without_step(plan):
    """The knob is built at the origin and then placed, so its slot floor is found by its own height."""
    flat = copy.deepcopy(plan)
    for op in flat["ops"]:
        frame = op.get("frame")
        if op["kind"] == "extrude" and abs(frame["origin"][2] - SLOT_FLOOR) < 1e-9:
            frame["origin"][2] = STRIP_BOTTOM
            op["distance"] -= STRIP_BOTTOM - SLOT_FLOOR
    assert flat != plan, "no slot to move"
    return flat
