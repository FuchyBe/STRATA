# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""
The STRATA worker: local server, mission building and every file read/write, in a process of its own.

Why a separate process: Qt WebEngine (Chromium) switches on Windows' RedirectionGuard for the whole window process.
With it, any path through a junction made by the user is refused (WinError 448, "untrusted mount point"), and the
Microsoft Store version of MSFS 2024 reaches Mission Hub's folder through such a junction. The worker does not load
Chromium, so it can write the missions. It stops by itself when the window process ends.
"""
from __future__ import annotations

import os
import sys
import threading
import time


def _watch_parent(pid: int) -> None:
    """Exit when the window process is gone (also after a crash)."""
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x00100000, False, pid)          # SYNCHRONIZE
        if h:
            k32.WaitForSingleObject(h, 0xFFFFFFFF)
        os._exit(0)
    while True:                                            # other systems (development)
        try:
            os.kill(pid, 0)
        except OSError:
            os._exit(0)
        time.sleep(2)


def run(argv) -> int:
    from . import core
    from .server import serve
    parent = None
    if "--parent" in argv:
        try:
            parent = int(argv[argv.index("--parent") + 1])
        except (IndexError, ValueError):
            parent = None
    try:
        serve()
    except OSError:
        return 3                                           # port already used: another STRATA is running
    core.check_on_start()
    if parent:
        threading.Thread(target=_watch_parent, args=(parent,), daemon=True).start()
    while True:
        time.sleep(3600)
