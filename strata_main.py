# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""STRATA entry point (PyInstaller executable)."""
import sys

from strata.app import main

if __name__ == "__main__":
    sys.exit(main())
