# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Local server of STRATA (127.0.0.1 only, nothing exposed on the network).

  /            → user interface (web/)
  /api/...     → JSON API used by the interface
"""
from __future__ import annotations

import json
import mimetypes
import os
import subprocess
import sys
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import core, scenario
from .engine.geo import _countries
from .engine.planner import Infeasible
from .paths import is_portable, resource_dir

HOST = "127.0.0.1"
PORT = 47830
MAX_BODY = 4 * 1024 * 1024
WEB = resource_dir() / "web"
STATIC_EXT = {".html", ".css", ".js", ".png", ".svg", ".ico", ".json"}
LINKS = {"kofi": core.KOFI, "discord": core.DISCORD}
_lock = threading.Lock()          # the planner registers custom theaters in shared dictionaries


def _open_path(p: Path):
    if sys.platform == "win32":
        os.startfile(str(p))  # noqa: S606 - local file chosen by the app, not by the page
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p)])


class Handler(BaseHTTPRequestHandler):
    server_version = "STRATA"

    def log_message(self, *a):
        pass

    def _send(self, code, body: bytes, ctype="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if ctype.startswith("text/html"):
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; style-src 'self' 'unsafe-inline'; "
                             "script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except ValueError:
            return {}

    def _local(self) -> bool:
        """Only pages served by STRATA itself may call actions (no other site in the browser)."""
        origin = self.headers.get("Origin")
        return origin in (None, f"http://{HOST}:{PORT}", f"http://localhost:{PORT}")

    # ── GET ──
    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        path = u.path
        try:
            if path == "/api/info":
                work, found = core.hub_work_dir()
                return self._json({"app": core.APP_NAME, "version": core.VERSION, "hub_dir": str(work), "hub_found": found,
                                   "settings": core.load_settings(), "links": LINKS,
                                   "candidates": [str(p) for p in core.hub_candidates()]})
            if path == "/api/presets":
                with _lock:
                    return self._json(scenario.presets())
            if path == "/api/preset":
                with _lock:
                    if q.get("key") not in scenario.BUILTIN:
                        return self._json({"error": "unknown theater"}, 404)
                    return self._json(scenario.preset_as_scenario(q["key"]))
            if path == "/api/airports":
                return self._json(scenario.search_airports(q.get("q", "")))
            if path == "/api/airport":
                try:
                    base, iso, note, ends = scenario.base_from_airport(q.get("icao", ""), q.get("runway"))
                except scenario.ScenarioError as e:
                    return self._json({"error": str(e)}, 404)
                return self._json({"base": base, "iso": iso, "note": note, "runways": ends})
            if path == "/api/countries":
                names = sorted({f["properties"].get("ADMIN") for f in _countries() if f["properties"].get("ADMIN")})
                return self._json(names)
            if path == "/api/land":
                return self._json(land(q))
            if path == "/api/update":
                return self._json(dict(core.update_state) | {"version": core.VERSION, "portable": is_portable()})
            if path == "/api/scenarios":
                return self._json(core.list_scenarios())
            if path == "/api/scenario":
                return self._json(core.load_scenario(q.get("file", "")))
            if path == "/api/custom":
                return self._json(core.list_custom())
            return self._static(path)
        except Exception as e:  # noqa: BLE001 - shown to the user, details in the console
            traceback.print_exc()
            return self._json({"error": str(e)}, 500)

    def _static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        f = (WEB / path.lstrip("/")).resolve()
        if WEB.resolve() not in f.parents or f.suffix.lower() not in STATIC_EXT or not f.is_file():
            return self._send(404, b"not found", "text/plain")
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        return self._send(200, f.read_bytes(), ctype)

    # ── POST ──
    def do_POST(self):
        if not self._local():
            return self._json({"error": "forbidden"}, 403)
        path = urlparse(self.path).path
        b = self._body()
        try:
            if path == "/api/settings":
                return self._json(core.save_settings(b))
            if path == "/api/presets/export":
                with _lock:
                    return self._json(core.export_presets([(x[0], x[1]) for x in b.get("items", [])]))
            if path == "/api/scenario/check":
                with _lock:
                    return self._json(scenario.check(b.get("doc", {})))
            if path == "/api/scenario/export":
                with _lock:
                    return self._json(core.export_custom(b.get("doc", {})))
            if path == "/api/scenario/save":
                return self._json(core.save_draft(b.get("doc", {})))
            if path == "/api/scenario/delete":
                return self._json(core.delete_scenario(b.get("file", "")))
            if path == "/api/custom/delete":
                return self._json(core.delete_custom(b.get("file", "")))
            if path == "/api/update/check":
                return self._json(core.check_update())
            if path == "/api/update/install":
                return self._json(core.install_update())
            if path == "/api/open":
                return self._json(self._open(b))
            return self._json({"error": "not found"}, 404)
        except (scenario.ScenarioError, Infeasible) as e:
            return self._json({"error": str(e)}, 400)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        except OSError as e:
            traceback.print_exc()
            if getattr(e, "winerror", None) == 448:
                return self._json({"error": "Windows refused the path to the Mission Hub folder (untrusted junction, WinError 448). "
                                            "Set the Mission Hub 'work' folder by its real location in Settings."}, 500)
            return self._json({"error": str(e)}, 500)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return self._json({"error": str(e)}, 500)

    def _open(self, b):
        """Open a support link in the browser, or the export folder / a briefing PDF. Nothing else."""
        kind = b.get("kind")
        if kind == "link" and b.get("link") in LINKS:
            webbrowser.open(LINKS[b["link"]])
            return {"ok": True}
        work, _ = core.hub_work_dir()
        packs = [work / "MissionPacks" / core.PRESET_PACK, work / "MissionPacks" / core.CUSTOM_PACK]
        if kind == "folder":
            p = packs[1] if b.get("pack") == "custom" else packs[0]
            if p.is_dir():
                _open_path(p)
                return {"ok": True}
            return {"ok": False, "error": "folder not created yet"}
        if kind == "pdf":
            f = Path(str(b.get("path", ""))).resolve()
            if f.suffix.lower() == ".pdf" and f.is_file() and any(pk.resolve() in f.parents for pk in packs):
                _open_path(f)
                return {"ok": True}
            return {"ok": False, "error": "file not found"}
        return {"ok": False, "error": "unknown action"}


_LAND = {}


def land(q):
    """Land outlines and borders for the editor's offline base map, clipped to the view and simplified for the zoom."""
    from shapely.geometry import box, mapping, shape
    from .engine.basemap import _load
    try:
        w, s_, e, n = (float(q[k]) for k in ("w", "s", "e", "n"))
        z = int(float(q.get("z", 4)))
    except (KeyError, ValueError):
        return {"type": "FeatureCollection", "features": []}
    tol = max(0.002, 0.6 / (2 ** max(0, z - 1)))
    if "land" not in _LAND:
        _LAND["land"] = [shape(f["geometry"]) for f in _load("ne_10m_land")]
        _LAND["border"] = [shape(f["geometry"]) for f in _load("ne_10m_admin_0_boundary_lines_land")]
    v = box(max(-180, w), max(-85, s_), min(180, e), min(85, n))
    feats = []
    for kind in ("land", "border"):
        for g in _LAND[kind]:
            if g.intersects(v):
                c = g.intersection(v).simplify(tol, preserve_topology=False)
                if not c.is_empty:
                    feats.append({"type": "Feature", "properties": {"k": kind}, "geometry": mapping(c)})
    return {"type": "FeatureCollection", "features": feats}


def serve(port=PORT):
    httpd = ThreadingHTTPServer((HOST, port), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd
