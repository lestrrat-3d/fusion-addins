# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""The pure half's front door: from typed values to the plan and what its result must look like."""

from . import features, model, structure
from .rt import checks, decad, sketch

sketch.RECORDED[:] = structure.SKETCHES


def validate(values):
    """The model's own input check, as a message or an empty string."""
    error = model.validate(model.make_params(values))
    return error.message if error else ""


def plan(values, expected=structure.EXPECTED):
    """The plan for the values, and the checks for each finished body."""
    if model.MEASURE:
        return _measured_plan(values)
    document = decad.Document(expected)
    through_test_entry = bool(model.TEST_ENTRY and values.get(model.TEST_ENTRY))
    body, error = model.build(document, model.make_params(values), through_test_entry)
    if error:
        raise error
    # A model that names no component adds its finished bodies to containers itself.
    if model.COMPONENT:
        document.finish(body, model.COMPONENT)
    made = document.plan()
    wanted = checks.checks(made)
    for entry, volume in zip(wanted, _recorded_volumes(values)):
        entry["volume"] = volume
    named, readings = features.named(values)
    for number, entry in enumerate(wanted):
        entry["named"] = [f for f in named if f.get("body", 0) == number]
        entry["faces"] = [r for r in readings if r.get("body", 0) == number]
    return made, wanted


def _measured_plan(values):
    """The plan of a model without sizes to type, and decad's measure of each step and finished body."""
    build = next((b for b in structure.BUILDS if b["params"] == values), None)
    if build is None:
        raise ValueError("no recorded build for %s" % values)
    document = decad.Document([build["ops"]])
    _, error = model.build(document, model.make_params(values))
    if error:
        raise error
    made = document.plan()
    for op, recorded in zip(made["ops"], build["ops"]):
        op["measured"] = recorded["result"]
    # The record also names each body's part and its groups, which the model's containers do not hold.
    made["bodies"] = [dict(recorded, **entry) for entry, recorded in zip(made["bodies"], build["bodies"])]
    wanted = [dict(build["ops"][entry["body"] - 1]["result"], component=entry["component"]) for entry in made["bodies"]]
    return made, wanted


def _recorded_volumes(values):
    """decad's volume of each finished body, when these values are ones it built."""
    return [volume for params, volume in structure.VOLUMES if _same_values(params, values)]


def _same_values(recorded, values):
    """Whether the two sets of values make the same model. A value the dialog does not show changes nothing in it."""
    return sorted(recorded) == sorted(values) and all(
        recorded[k] == values[k] if isinstance(recorded[k], str) else abs(float(recorded[k]) - values[k]) < 1e-9
        for k in recorded if k not in model.UNSHOWN)
