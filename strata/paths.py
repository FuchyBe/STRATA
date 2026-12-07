# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""Resource and data folders (works from sources and inside the PyInstaller executable)."""
from __future__ import annotations

import gzip
import io
import json
import os
import sys
from pathlib import Path


def resource_dir() -> Path:
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) if base else Path(__file__).resolve().parent.parent


DATA = resource_dir() / "data"
NE = DATA / "ne"
AIR = DATA / "air"
FONT = str(DATA / "fonts" / "DejaVuSans.ttf")
FONT_BOLD = str(DATA / "fonts" / "DejaVuSans-Bold.ttf")


def open_text(path: Path):
    """Open a data file, gzipped (name.gz) or plain."""
    path = Path(path)
    gz = path.with_name(path.name + ".gz")
    if gz.exists():
        return io.TextIOWrapper(gzip.open(gz, "rb"), encoding="utf-8", errors="ignore", newline="")
    return open(path, encoding="utf-8", errors="ignore", newline="")


def load_json(path: Path):
    with open_text(path) as f:
        return json.load(f)


def is_portable() -> bool:
    return getattr(sys, "frozen", False) and (Path(sys.executable).resolve().parent / "portable.flag").exists()


def user_dir() -> Path:
    """User data: portable -> STRATA_data next to the exe; installed -> %LOCALAPPDATA%\\STRATA; sources -> ./STRATA_data."""
    if getattr(sys, "frozen", False) and not is_portable() and os.environ.get("LOCALAPPDATA"):
        d = Path(os.environ["LOCALAPPDATA"]) / "STRATA"
    elif getattr(sys, "frozen", False):
        d = Path(sys.executable).resolve().parent / "STRATA_data"
    else:
        d = Path(os.environ.get("STRATA_DATA", Path.cwd() / "STRATA_data"))
    d.mkdir(parents=True, exist_ok=True)
    return d
