# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
import traceback

import adsk.core
import adsk.fusion

from .. import config
from ..lib import addinkit as futil
from ..lib.gen import entry
from . import build, constrain, dialog

app = adsk.core.Application.get()
ui = app.userInterface
handlers = []
BOX_LINES = 30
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


def show(heading, lines):
    """Logs every line, and shows them in a message box, which cannot scroll: the ones past its limit are counted."""
    futil.log("\n".join([heading] + lines), adsk.core.LogLevels.ErrorLogLevel, force_console=True)
    shown = lines[:BOX_LINES]
    if len(lines) > len(shown):
        shown.append("... and %d more, in the Text Commands window." % (len(lines) - len(shown)))
    ui.messageBox("%s\n\n%s\n\n%s\nThe full text is in the Text Commands window." % (
        heading, "\n".join(shown), build_label), config.CMD_NAME, adsk.core.MessageBoxButtonTypes.OKButtonType,
        adsk.core.MessageBoxIconTypes.CriticalIconType)


def execute(args):
    """A failed step undoes the build. A finished model that fails its checks stays, and the box lists what is wrong."""
    try:
        mismatches = run_build(args.command.commandInputs)
        if mismatches:
            show("%s was built and kept, but it is not as planned." % config.CMD_NAME, mismatches)
    except Exception as exc:
        args.executeFailed = True
        args.executeFailedMessage = str(exc)
        futil.log(traceback.format_exc(), adsk.core.LogLevels.ErrorLogLevel, force_console=True)
        # Fusion only files executeFailedMessage as an alert, which is easy to miss.
        show("%s could not be built, so Fusion is undoing it." % config.CMD_NAME, str(exc).split("\n"))


def run_build(inputs):
    """Builds what the dialog asks for, or raises. Returns what is wrong with its sketches and finished bodies."""
    global failed_from
    values, error = dialog.read_values(inputs)
    if error:
        raise build.BuildError(error)
    design = adsk.fusion.Design.cast(app.activeProduct)
    if design is None:
        raise build.BuildError("Open a Fusion design first.")
    plan, expected = entry.plan(values)
    before = counts(design)
    failure = None
    if config.TEST_BUILD and adsk.core.BoolValueCommandInput.cast(inputs.itemById("fail_halfway")).value:
        failure = halfway
        failed_from = before
    failed, sketches = [], constrain.Report()
    bodies = build.build(design, plan, failure, failed, sketches)
    wrong = list(sketches.problems)
    names = [entry_["component"] for entry_ in plan["bodies"]]
    for number, (entry_, wanted) in enumerate(zip(plan["bodies"], expected)):
        if entry_["body"] not in bodies:
            continue  # its component has a failed step, which is in the list
        name = names[number]
        label = "%s body %d of %d" % (name, names[:number + 1].count(name), names.count(name))
        try:
            build.check(bodies[entry_["body"]], wanted, label)
        except build.BuildError as exc:
            wrong += str(exc).split("\n")
        except Exception as exc:
            futil.log(traceback.format_exc(), adsk.core.LogLevels.ErrorLogLevel, force_console=True)
            wrong.append("%s: the check itself failed: %s" % (label, exc))
    if failed:
        raise build.BuildError("\n".join(failed + wrong))
    futil.log("%s summary bodies=%d values=%s" % (config.CMD_ID, len(plan["bodies"]), values), force_console=True)
    return wrong


def destroyed(args):
    global failed_from
    handlers.clear()
    if failed_from is not None:
        design = adsk.fusion.Design.cast(app.activeProduct)
        futil.log("%s failed build before: %s" % (config.CMD_ID, failed_from), force_console=True)
        futil.log("%s failed build after:  %s" % (config.CMD_ID, counts(design)), force_console=True)
        failed_from = None
