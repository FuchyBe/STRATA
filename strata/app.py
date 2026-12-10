# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""STRATA Windows application: one window (Qt WebEngine) showing the local interface."""
from __future__ import annotations

import sys
import webbrowser

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox

from . import core
from .paths import resource_dir
from .server import HOST, PORT, serve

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


class Main(QMainWindow):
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
        # an update being installed closes STRATA (the installer or the copy script relaunches it)
        self._upd = QTimer(self)
        self._upd.timeout.connect(lambda: core.update_state.get("status") == "restarting" and QApplication.quit())
        self._upd.start(1000)


def main():
    serve()
    core.check_on_start()
    app = QApplication(sys.argv)
    w = Main()
    w.show()
    return app.exec()
