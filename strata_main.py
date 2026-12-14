# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""STRATA entry point (PyInstaller executable).

  STRATA.exe                      -> window (Qt WebEngine) + starts the worker below
  STRATA.exe --server --parent N  -> local server and all file work, in its own process
"""
import sys

if __name__ == "__main__":
    if "--server" in sys.argv:
        from strata.worker import run
        sys.exit(run(sys.argv))
    from strata.app import main
    sys.exit(main())
