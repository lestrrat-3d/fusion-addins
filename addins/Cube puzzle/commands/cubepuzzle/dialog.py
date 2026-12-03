"""The command dialog: the Core drop-down and the length inputs from INPUT_SPECS, read back as Params, with the
gallery's Validate and Derive messages shown and OK disabled while one applies.

The gallery model has no placement frame, so the dialog has no placement selections; the cube is built at the design
origin."""

from __future__ import annotations

import html

import adsk.core
import adsk.fusion

from ...lib.gen.inputs import CORE_CHOICES, CORE_INPUT_ID, CORE_LABEL, INPUT_SPECS, core_from_label, params_from_values
from ...lib.gen.params import Params
from ...lib.gen.validate import ValidationError, derive

STATUS_ID = "status"
BUILD_ID = "build"

_MM_PER_CM = 10.0


def add_inputs(inputs: adsk.core.CommandInputs, build_label: str) -> None:
    """Add the Core drop-down, then one input per INPUT_SPECS entry in order, then the read-only text boxes."""
    core = inputs.addDropDownCommandInput(CORE_INPUT_ID, CORE_LABEL, adsk.core.DropDownStyles.TextListDropDownStyle)
    for i, (label, _) in enumerate(CORE_CHOICES):
        core.listItems.add(label, i == 0)
    for spec in INPUT_SPECS:
        inputs.addValueInput(spec.id, spec.label, "mm", adsk.core.ValueInput.createByString(f"{spec.default} mm"))
    inputs.addTextBoxCommandInput(STATUS_ID, "", "", 2, True)
    inputs.addTextBoxCommandInput(BUILD_ID, "", build_label, 1, True)


def read_params(inputs: adsk.core.CommandInputs) -> tuple[Params | None, str]:
    """Return (params, "") when the inputs pass the gallery's Validate and Derive, else (None, first failing
    message)."""
    drop = adsk.core.DropDownCommandInput.cast(inputs.itemById(CORE_INPUT_ID))
    item = drop.selectedItem
    if item is None:
        return None, "Core: choose a core"
    values: dict[str, float] = {}
    for spec in INPUT_SPECS:
        vin = adsk.core.ValueCommandInput.cast(inputs.itemById(spec.id))
        if not vin.isValidExpression:
            return None, f"{spec.label}: invalid value"
        # Value inputs return database units: centimeters for lengths.
        values[spec.id] = vin.value * _MM_PER_CM
    p = params_from_values(core_from_label(item.name), values)
    try:
        derive(p)
    except ValidationError as e:
        return None, str(e)
    return p, ""


def show_status(inputs: adsk.core.CommandInputs, p: Params | None, err: str) -> None:
    status = adsk.core.TextBoxCommandInput.cast(inputs.itemById(STATUS_ID))
    status.formattedText = f"<b>Error:</b> {html.escape(err)}" if err else ""
