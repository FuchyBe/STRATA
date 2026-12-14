# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""STRATA Windows application: one window (Qt WebEngine) showing the local interface."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox

from . import core
from .paths import resource_dir
from .server import HOST, PORT

try:
    from PySide6.QtWebEngineWidgets import QWebEngineView
except ImportError:  # pragma: no cover
    QWebEngineView = None

TEXTS = {
    "en": {"file": "&File", "quit": "Quit", "help": "&Help", "kofi": "Support the project (Ko-fi)",
           "discord": "Join the Discord (support, bugs, ideas)", "about": "About STRATA",
           "about_text": "STRATA {v}\nU-2 mission generator and editor for Miltech Simulations Mission Hub (MSFS 2024).\n\n"
                         "Simulation only - notional data - not for real-world use.\n\n"
                         "Copyright (C) 2026 Fabian Fuchs. STRATA is free software under the GNU General Public License v3.0 or later (GPL-3.0-or-later), with no warranty.\n\n"
                         "Map data: Natural Earth (public domain), OurAirports (public domain), VATSpy Data Project (CC BY-SA 4.0).\n"
                         "Support the project (Ko-fi): {k}\nJoin the Discord (support, bugs, ideas): {d}"},
    "fr": {"file": "&Fichier", "quit": "Quitter", "help": "&Aide", "kofi": "Soutenir le projet (Ko-fi)",
           "discord": "Rejoindre le Discord (aide, bugs, idées)", "about": "À propos de STRATA",
           "about_text": "STRATA {v}\nGénérateur et éditeur de missions U-2 pour Mission Hub de Miltech Simulations (MSFS 2024).\n\n"
                         "Simulation uniquement - données notionnelles - pas pour un usage réel.\n\n"
                         "Copyright (C) 2026 Fabian Fuchs. STRATA est un logiciel libre sous licence GNU GPL v3.0 ou ultérieure (GPL-3.0-or-later), sans garantie.\n\n"
                         "Données cartographiques : Natural Earth (domaine public), OurAirports (domaine public), VATSpy Data Project (CC BY-SA 4.0).\n"
                         "Soutenir le projet (Ko-fi) : {k}\nRejoindre le Discord (aide, bugs, idées) : {d}"},
}


def _get(path, timeout=1.0):
    with urllib.request.urlopen(f"http://{HOST}:{PORT}{path}", timeout=timeout) as r:
        return json.loads(r.read())


def start_worker():
    """Start the worker process (server + file work) and wait until it answers."""
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "--server", "--parent", str(os.getpid())]
    else:
        cmd = [sys.executable, str(resource_dir() / "strata_main.py"), "--server", "--parent", str(os.getpid())]
    flags = {"creationflags": 0x08000000} if os.name == "nt" else {}      # CREATE_NO_WINDOW
    proc = subprocess.Popen(cmd, close_fds=True, **flags)
    for _ in range(150):
        try:
            if _get("/api/info").get("app") == "STRATA":
                return proc
        except Exception:
            pass
        if proc.poll() is not None and proc.returncode != 3:
            break
        time.sleep(0.2)
    return proc


class Main(QMainWindow):
    def _poll_update(self):
        """An update being installed closes STRATA (the installer or the copy script relaunches it)."""
        try:
            if _get("/api/update", 0.5).get("status") == "restarting":
                QApplication.quit()
        except Exception:
            pass

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{core.APP_NAME} {core.VERSION}")
        icon = resource_dir() / "web" / "icon.png"
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        T = TEXTS[core.load_settings().get("lang", "en")]
        m = self.menuBar().addMenu(T["file"])
        a = QAction(T["quit"], self)
        a.triggered.connect(self.close)
        m.addAction(a)
        h = self.menuBar().addMenu(T["help"])
        for key, url in (("kofi", core.KOFI), ("discord", core.DISCORD)):
            act = QAction(T[key], self)
            act.triggered.connect(lambda _=False, u=url: webbrowser.open(u))
            h.addAction(act)
        h.addSeparator()
        ab = QAction(T["about"], self)
        ab.triggered.connect(lambda: QMessageBox.about(self, T["about"], T["about_text"].format(v=core.VERSION, k=core.KOFI, d=core.DISCORD)))
        h.addAction(ab)
        if QWebEngineView is None:
            QMessageBox.critical(self, "STRATA", "Qt WebEngine is missing.")
            return
        self.view = QWebEngineView(self)
        self.view.setUrl(QUrl(f"http://{HOST}:{PORT}/"))
        self.setCentralWidget(self.view)
        self.resize(1500, 920)
        self._upd = QTimer(self)
        self._upd.timeout.connect(self._poll_update)
        self._upd.start(1000)


def main():
    worker = start_worker()
    app = QApplication(sys.argv)
    w = Main()
    w.show()
    code = app.exec()
    if worker.poll() is None:
        worker.terminate()
    return code
