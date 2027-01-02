# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""Gives a plan that makes the same bodies in fewer Fusion features.

Two things change. A union with bodies that one sketch has just made becomes a join straight from that sketch. And a
component that holds one body at several places becomes one component with an occurrence at each place, instead of a
copy and a move for each.

Steps keep their numbers: one that is no longer needed stays in the list with the kind "none". The result of every step
that is left is the same as before, so what decad measured for it still holds. This needs a plan whose steps are judged
by decad's measures: the other checks read the plan's shapes, and do not know these kinds.
"""

from .r3 import Transform, Vec

SHARED = {"extrude": ("frame", "drawing", "sketch", "start", "up", "down", "taper"),
          "revolve": ("frame", "drawing", "sketch", "axis", "extent")}
NOTHING = {"kind": "none", "inputs": []}


def shorten(plan):
    plan = dict(plan, ops=list(plan["ops"]), placed={})
    _join_from_sketches(plan)
    _place_occurrences(plan)
    return plan


def _uses(ops):
    """The steps, from 0, that take each body."""
    out = {}
    for step, op in enumerate(ops):
        for number in op["inputs"]:
            out.setdefault(number, []).append(step)
    return out


def _join_from_sketches(plan):
    ops, uses = plan["ops"], _uses(plan["ops"])
    for step, op in enumerate(ops):
        if op["kind"] != "union":
            continue
        target, tools = op["inputs"][0], [ops[number - 1] for number in op["inputs"][1:]]
        first = tools[0]
        shared = SHARED.get(first["kind"])
        # Every tool has to come from one sketch, over the same distance or about the same axis, and be used only here.
        # They have to be made after the target, and nothing else in between: then a join in Fusion, which takes every
        # body it meets, meets the target alone.
        if (not shared or any(len(uses[tool["output"]]) != 1 for tool in tools)
                or [tool["output"] for tool in tools] != list(range(target + 1, step + 1))
                or any(tool["kind"] != first["kind"] or any(tool.get(k) != first.get(k) for k in shared)
                       for tool in tools)):
            continue
        ops[step] = dict(first, kind="join" + first["kind"], inputs=[target], output=op["output"], at=op["at"],
                         regions=[region for tool in tools for region in tool["regions"]])
        if "measured" in op:
            ops[step]["measured"] = op["measured"]
        for tool in tools:
            ops[tool["output"] - 1] = dict(NOTHING, output=tool["output"], at=tool["at"])


def _motion(op):
    if "matrix" not in op:
        return Transform()
    return Transform(*(Vec(*op["matrix"][k]) for k in ("x", "y", "z", "t")))


def _source(ops, number):
    """The body that copies and moves turned into this one, the motion between them, and the steps of it."""
    motion, steps = Transform(), []
    while ops[number - 1]["kind"] in ("copy", "transform"):
        op = ops[number - 1]
        motion, _ = _motion(op).then(motion)
        steps.append(number - 1)
        number = op["inputs"][0]
    return number, motion, steps


def _place_occurrences(plan):
    """Fills placed and groups.

    placed has, for each component that is one body at some places, that body's number, the name to show, and the places:
    the group it stands in, its matrix there, and the planned body at that place in each of the group's own places. The
    component is built at the first. groups has each group's parent, its name and the matrices of its own places."""
    ops, uses, found = plan["ops"], _uses(plan["ops"]), {}
    for entry in plan["bodies"]:
        found.setdefault(entry["component"], []).append((entry,) + _source(ops, entry["body"]))
    sources = [{source for _, source, _, _ in places} for places in found.values()]
    parts = {}
    for name, places in found.items():
        source, steps = places[0][1], {step for place in places for step in place[3]}
        alone = sum(source in one for one in sources) == 1
        # Only copies and moves may take the source or what is made of it, and each must lead to a planned body.
        made = {source} | {ops[step]["output"] for step in steps}
        whole = all(step in steps for number in made for step in uses.get(number, []))
        if not steps or not alone or any(place[1] != source for place in places) or not whole:
            if any(place[0].get("group") for place in places):
                raise ValueError("%s stands in a group, but is not one part at some places" % name)
            continue
        plan["placed"][name] = {"source": source, "name": places[0][0].get("part", name), "places": []}
        for entry, _, motion, _ in places:
            parts.setdefault(tuple(entry.get("group", ())), []).append((name, entry["body"], motion))
        for step in steps:
            ops[step] = dict(NOTHING, output=ops[step]["output"], at=ops[step]["at"])
    plan["groups"] = {}
    for key, alike in _alike(parts):
        for depth in range(1, len(key)):
            plan["groups"].setdefault(key[:depth], _group(key[:depth], [Transform()]))
        if key:
            plan["groups"][key] = _group(key, [motion for _, motion in alike])
        for members in zip(*(parts[other] for other, _ in alike)):
            name, _, motion = members[0]
            plan["placed"][name]["places"].append({"group": key, "matrix": _plain(motion),
                                                   "bodies": [number for _, number, _ in members]})
    if () not in parts:
        return
    for placed in plan["placed"].values():
        # A place without a motion comes first, when there are no groups to keep in order.
        if not any(place["group"] for place in placed["places"]):
            placed["places"].sort(key=lambda place: place["matrix"] != IDENTITY)


def _group(key, motions):
    return {"parent": key[:-1], "name": key[-1], "places": [_plain(m) for m in motions]}


def _plain(m):
    return {"x": m.ex.list(), "y": m.ey.list(), "z": m.ez.list(), "t": m.t.list()}


def _alike(parts):
    """Each group to make, with the planned groups it stands for and how each is moved against the first. Groups whose
    names differ in a number at the end are one when all of them are alike."""
    families = {}
    for key in parts:
        name = key[-1].rstrip("0123456789").rstrip() if key else ""
        families.setdefault(key[:-1] + (name,) if key else (), []).append(key)
    for family, keys in families.items():
        motions = [_between(parts[keys[0]], parts[key]) for key in keys]
        if family and len(keys) > 1 and all(motions):
            yield family, list(zip(keys, motions))
        else:
            for key in keys:
                yield key, [(key, Transform())]


def _between(first, other):
    """The motion that takes every part of the first group to the same part of the other, or None."""
    if [name for name, _, _ in first] != [name for name, _, _ in other]:
        return None
    a, b = first[0][2], other[0][2]
    back = Transform(*(Vec(*(getattr(e, c) for e in (a.ex, a.ey, a.ez))) for c in "xyz"))
    back = Transform(back.ex, back.ey, back.ez, back.apply_dir(a.t).scale(-1))
    motion, _ = back.then(b)
    for (_, _, here), (_, _, there) in zip(first, other):
        moved, _ = here.then(motion)
        if any(getattr(moved, k).sub(getattr(there, k)).length() > SAME for k in ("ex", "ey", "ez", "t")):
            return None
    return motion


SAME = 1e-9  # mm, and the same for a direction
IDENTITY = {"x": [1.0, 0.0, 0.0], "y": [0.0, 1.0, 0.0], "z": [0.0, 0.0, 1.0], "t": [0.0, 0.0, 0.0]}
