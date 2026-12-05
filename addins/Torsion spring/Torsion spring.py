import os
import adsk.core

from . import config
from .commands.torsionspring import entry
from .lib import addinkit as futil
from .lib.addinkit import fingerprint


def run(context):
    try:
        try:
            digest = fingerprint.compute(os.path.dirname(os.path.abspath(__file__)))
            label = "Build: " + fingerprint.short(digest)
            futil.log(f"torsionspring fingerprint {digest}", force_console=True)
        except Exception as exc:
            label = "Build: unknown"
            futil.log(f"torsionspring fingerprint failed: {exc}", adsk.core.LogLevels.ErrorLogLevel,
                      force_console=True)
        futil.log(f"torsionspring gallery {config.GALLERY_REVISION}", force_console=True)
        entry.start(label)
    except Exception:
        futil.handle_error("run")


def stop(context):
    try:
        futil.clear_handlers()
        entry.stop()
    except Exception:
        futil.handle_error("stop")
