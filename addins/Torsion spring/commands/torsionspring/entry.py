import traceback

import adsk.core
import adsk.fusion

from ... import config
from ...lib import addinkit as futil
from . import dialog

app = adsk.core.Application.get()
ui = app.userInterface
handlers = []
build_label = "Build: unknown"


def start(label):
    global build_label
    build_label = label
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
    dialog.add_inputs(command.commandInputs, build_label)
    futil.add_handler(command.inputChanged, changed, local_handlers=handlers)
    futil.add_handler(command.validateInputs, validate, local_handlers=handlers)
    futil.add_handler(command.execute, execute, local_handlers=handlers)
    futil.add_handler(command.destroy, destroyed, local_handlers=handlers)


def changed(args):
    _, error = dialog.read_params(args.inputs)
    dialog.show_status(args.inputs, error)


def validate(args):
    args.areInputsValid = not dialog.read_params(args.inputs)[1]


def execute(args):
    from . import build
    params, error = dialog.read_params(args.command.commandInputs)
    design = adsk.fusion.Design.cast(app.activeProduct)
    if error or design is None:
        args.executeFailed = True
        args.executeFailedMessage = error or "Open a Fusion design first."
        return
    try:
        build.build(design, params)
    except Exception as exc:
        args.executeFailed = True
        args.executeFailedMessage = str(exc)
        futil.log(traceback.format_exc(), adsk.core.LogLevels.ErrorLogLevel, force_console=True)


def destroyed(args):
    handlers.clear()
