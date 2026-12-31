# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
import os

import adsk.core

from . import config
from .commands import command
from .lib import addinkit as futil
from .lib.addinkit import fingerprint


def run(context):
    try:
        try:
            digest = fingerprint.compute(os.path.dirname(os.path.abspath(__file__)))
            label = "Build: " + fingerprint.short(digest)
            futil.log("%s fingerprint %s" % (config.MODEL, digest), force_console=True)
        except Exception as exc:
            label = "Build: unknown"
            futil.log("%s fingerprint failed: %s" % (config.MODEL, exc), adsk.core.LogLevels.ErrorLogLevel,
                      force_console=True)
        futil.log("%s gallery %s" % (config.MODEL, config.GALLERY_REVISION), force_console=True)
        command.start(label)
    except Exception:
        futil.handle_error("run")


def stop(context):
    try:
        futil.clear_handlers()
        command.stop()
    except Exception:
        futil.handle_error("stop")
