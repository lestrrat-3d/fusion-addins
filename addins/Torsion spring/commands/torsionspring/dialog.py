import html
import math

import adsk.core

from ...lib.gen.params import Params

LENGTHS = (("wire_diameter", "Wire diameter", 1), ("outer_diameter", "Outer diameter", 10),
           ("lower_leg_length", "Lower leg length", 28), ("upper_leg_length", "Upper leg length", 28))


def add_inputs(inputs, label):
    for key, title, default in LENGTHS:
        inputs.addValueInput(key, title, "mm", adsk.core.ValueInput.createByString(f"{default} mm"))
    inputs.addIntegerSpinnerCommandInput("body_turns", "Body turns", 1, 10, 1, 6)
    inputs.addValueInput("leg_angle_degrees", "Leg angle", "deg", adsk.core.ValueInput.createByString("150 deg"))
    inputs.addBoolValueInput("left_hand", "Left-hand winding", True, "", True)
    inputs.addTextBoxCommandInput("status", "", "", 2, True)
    inputs.addTextBoxCommandInput("build", "", label, 1, True)


def read_params(inputs):
    try:
        values = {}
        for key, title, _ in LENGTHS:
            item = adsk.core.ValueCommandInput.cast(inputs.itemById(key))
            if not item.isValidExpression:
                raise ValueError(f"{title}: invalid value")
            values[key] = item.value * 10
        angle = adsk.core.ValueCommandInput.cast(inputs.itemById("leg_angle_degrees"))
        if not angle.isValidExpression:
            raise ValueError("Leg angle: invalid value")
        values["leg_angle_degrees"] = math.degrees(angle.value)
        values["body_turns"] = adsk.core.IntegerSpinnerCommandInput.cast(inputs.itemById("body_turns")).value
        values["left_hand"] = adsk.core.BoolValueCommandInput.cast(inputs.itemById("left_hand")).value
        p = Params(**values)
        p.validate()
        return p, ""
    except (ValueError, OverflowError) as exc:
        return None, str(exc)


def show_status(inputs, error):
    status = adsk.core.TextBoxCommandInput.cast(inputs.itemById("status"))
    status.formattedText = f"<b>Error:</b> {html.escape(error)}" if error else ""
