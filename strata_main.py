# -*- coding: utf-8 -*-
"""STRATA entry point (PyInstaller executable)."""
import sys

from strata.app import main

if __name__ == "__main__":
    sys.exit(main())
