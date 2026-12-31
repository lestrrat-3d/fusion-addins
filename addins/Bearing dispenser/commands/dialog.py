# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
import html

import adsk.core

from ..lib.gen import entry, model


def add_inputs(inputs, label, test_build):
    if model.PRESETS:
        preset = inputs.addDropDownCommandInput("preset_values", "Preset",
                                                adsk.core.DropDownStyles.TextListDropDownStyle)
        for number, choice in enumerate(model.PRESETS):
            preset.listItems.add(choice["label"], number == 0)
        preset.listItems.add("Custom", False)
    for field in model.FIELDS:
        if "choices" in field:
            choices = inputs.addDropDownCommandInput(field["name"], field["label"],
                                                     adsk.core.DropDownStyles.TextListDropDownStyle)
            first = model.PRESETS[0]["values"][field["name"]] if model.PRESETS else field["choices"][0]
            for choice in field["choices"]:
                choices.listItems.add(choice, choice == first)
            continue
        default = model.PRESETS[0]["values"][field["name"]]
        inputs.addValueInput(field["name"], field["label"], "mm",
                             adsk.core.ValueInput.createByString("%.17g mm" % default))
    if model.TOGGLE:
        inputs.addBoolValueInput(model.TOGGLE["name"], model.TOGGLE["label"], True, "", False)
    if test_build:
        inputs.addBoolValueInput("fail_halfway", "Fail halfway (test)", True, "", False)
    inputs.addTextBoxCommandInput("status", "", "", 2, True)
    inputs.addTextBoxCommandInput("build", "", label, 1, True)


def apply_preset(inputs, changed_id):
    """Fills the fields from a picked preset, and marks an edited field's preset as custom."""
    if not model.PRESETS:
        return
    preset = adsk.core.DropDownCommandInput.cast(inputs.itemById("preset_values"))
    if changed_id == "preset_values":
        for choice in model.PRESETS:
            if choice["label"] == preset.selectedItem.name:
                for name, value in choice["values"].items():
                    if isinstance(value, str):
                        items = adsk.core.DropDownCommandInput.cast(inputs.itemById(name)).listItems
                        for number in range(items.count):
                            if items.item(number).name == value:
                                items.item(number).isSelected = True
                    else:
                        adsk.core.ValueCommandInput.cast(inputs.itemById(name)).value = value / 10
    elif any(changed_id == field["name"] for field in model.FIELDS):
        preset.listItems.item(preset.listItems.count - 1).isSelected = True


def read_values(inputs):
    """The dialog's values, lengths in mm, or an error message."""
    values = {}
    for field in model.FIELDS:
        if "choices" in field:
            values[field["name"]] = adsk.core.DropDownCommandInput.cast(
                inputs.itemById(field["name"])).selectedItem.name
            continue
        item = adsk.core.ValueCommandInput.cast(inputs.itemById(field["name"]))
        if not item.isValidExpression:
            return None, "%s: invalid value" % field["label"]
        values[field["name"]] = item.value * 10
    if model.TOGGLE:
        item = adsk.core.BoolValueCommandInput.cast(inputs.itemById(model.TOGGLE["name"]))
        values[model.TOGGLE["name"]] = 1.0 if item.value else 0.0
    error = entry.validate(values)
    return (None, error) if error else (values, "")


def show_status(inputs, error):
    status = adsk.core.TextBoxCommandInput.cast(inputs.itemById("status"))
    status.formattedText = "<b>Error:</b> %s" % html.escape(error) if error else ""
