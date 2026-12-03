from __future__ import annotations

from .cubepuzzle import entry as cubepuzzle


def start(build_label, digest, log):
    cubepuzzle.start(build_label, digest, log)


def stop():
    cubepuzzle.stop()
