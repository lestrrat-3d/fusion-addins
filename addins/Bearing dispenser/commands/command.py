# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
import traceback

import adsk.core
import adsk.fusion

from .. import config
from ..lib import addinkit as futil
from ..lib.gen import entry
from . import build, dialog

app = adsk.core.Application.get()
ui = app.userInterface
handlers = []
build_label = "Build: unknown"
# Set by a failed execute and reported once Fusion has undone it.
failed_from = None


def start(label):
    global build_label
    build_label = label
    # A definition with this id can be left behind, by an earlier load that never stopped or by another copy of this
    # add-in, and Fusion refuses to add a second one.
    stop()
    command = ui.commandDefinitions.addButtonDefinition(config.CMD_ID, config.CMD_NAME, config.CMD_DESCRIPTION, "")
    futil.add_handler(command.commandCreated, created)
    panel = ui.workspaces.itemById(config.WORKSPACE_ID).toolbarPanels.itemById(config.PANEL_ID)
    panel.controls.addCommand(command, config.COMMAND_BESIDE_ID, False)


def stop():
    panel = ui.workspaces.itemById(config.WORKSPACE_ID).toolbarPanels.itemById(config.PANEL_ID)
    control = panel.controls.itemById(config.CMD_ID)
    if control:
        control.deleteMe()
    command = ui.commandDefinitions.itemById(config.CMD_ID)
    if command:
        command.deleteMe()


def created(args):
    command = args.command
    dialog.add_inputs(command.commandInputs, build_label, config.TEST_BUILD)
    futil.add_handler(command.inputChanged, changed, local_handlers=handlers)
    futil.add_handler(command.validateInputs, validate, local_handlers=handlers)
    futil.add_handler(command.execute, execute, local_handlers=handlers)
    futil.add_handler(command.destroy, destroyed, local_handlers=handlers)


def changed(args):
    dialog.apply_preset(args.inputs, args.input.id)
    _, error = dialog.read_values(args.inputs)
    dialog.show_status(args.inputs, error)


def validate(args):
    args.areInputsValid = not dialog.read_values(args.inputs)[1]


def counts(design):
    """Bodies, components and timeline items, to show that a failed build left nothing."""
    bodies = sum(c.bRepBodies.count for c in design.allComponents)
    return "bodies=%d components=%d timeline=%d" % (bodies, design.allComponents.count, design.timeline.count)


def halfway():
    raise build.BuildError("failed on purpose")


def execute(args):
    global failed_from
    inputs = args.command.commandInputs
    values, error = dialog.read_values(inputs)
    design = adsk.fusion.Design.cast(app.activeProduct)
    if error or design is None:
        args.executeFailed = True
        args.executeFailedMessage = error or "Open a Fusion design first."
        return
    try:
        plan, expected = entry.plan(values)
        before = counts(design)
        failure = None
        if config.TEST_BUILD and adsk.core.BoolValueCommandInput.cast(inputs.itemById("fail_halfway")).value:
            failure = halfway
            failed_from = before
        bodies = build.build(design, plan, failure)
        for entry_, wanted in zip(plan["bodies"], expected):
            build.check(bodies[entry_["body"]], wanted)
        futil.log("%s summary bodies=%d values=%s" % (config.CMD_ID, len(plan["bodies"]), values),
                  force_console=True)
    except Exception as exc:
        args.executeFailed = True
        args.executeFailedMessage = str(exc)
        futil.log(traceback.format_exc(), adsk.core.LogLevels.ErrorLogLevel, force_console=True)


def destroyed(args):
    global failed_from
    handlers.clear()
    if failed_from is not None:
        design = adsk.fusion.Design.cast(app.activeProduct)
        futil.log("%s failed build before: %s" % (config.CMD_ID, failed_from), force_console=True)
        futil.log("%s failed build after:  %s" % (config.CMD_ID, counts(design)), force_console=True)
        failed_from = None
