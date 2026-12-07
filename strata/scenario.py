# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Scenarios: the built-in theaters and the user's own (custom) missions.

A custom scenario is a JSON document (file extension .strata.json) made in the mission editor. It is turned into
the same theater + briefing structures the built-in theaters use, then registered under its own key, so the
planner, the maps and the briefing work the same way for both.
"""
from __future__ import annotations

import csv
import math
import re
from functools import lru_cache

from .engine import airspace, briefdata, planner
from .engine.missionhub import bearing, dest, dist_nm
from .engine.theaters import THEATERS
from .paths import NE, open_text

FORMAT = "strata-scenario"
FORMAT_VERSION = 1
BUILTIN = tuple(THEATERS)            # keys of the built-in theaters (before any custom one is registered)
SENSORS = ("ASARS", "SYERS")
INTS = ("IMINT", "SIGINT", "IMINT+SIGINT")
NOTAM_KINDS = ("DANGER", "RESTRICTED", "GNSS", "INFO")
MAX_POINTS = 40
MAX_ITEMS = 60


class ScenarioError(ValueError):
    """The scenario cannot be built; the message is shown to the user."""


# ── airports ────────────────────────────────────────────────────────────────────────────────────

@lru_cache(maxsize=1)
def airports():
    """Airports with a hard runway of 5,000 ft or more (OurAirports, public domain)."""
    rw = {}
    with open_text(NE / "runways.csv") as f:
        for r in csv.DictReader(f):
            try:
                rw.setdefault(r["airport_ident"], []).append({
                    "length_ft": int(float(r["length_ft"])), "surface": r["surface"],
                    "ends": [(r["le_ident"], _f(r["le_latitude_deg"]), _f(r["le_longitude_deg"]), _f(r["le_heading_degT"])),
                             (r["he_ident"], _f(r["he_latitude_deg"]), _f(r["he_longitude_deg"]), _f(r["he_heading_degT"]))]})
            except ValueError:
                continue
    out = {}
    with open_text(NE / "airports.csv") as f:
        for a in csv.DictReader(f):
            if a["ident"] in rw:
                out[a["ident"]] = {"icao": a["ident"], "name": a["name"], "type": a["type"],
                                   "pos": (float(a["latitude_deg"]), float(a["longitude_deg"])),
                                   "iso": a["iso_country"], "city": a["municipality"], "runways": rw[a["ident"]]}
    return out


def _f(v):
    return float(v) if v not in ("", None) else None


def search_airports(q: str, limit: int = 20):
    q = (q or "").strip().upper()
    if len(q) < 2:
        return []
    res = []
    for a in airports().values():
        if a["icao"].startswith(q) or q in a["name"].upper() or q in (a["city"] or "").upper():
            longest = max(r["length_ft"] for r in a["runways"])
            res.append({"icao": a["icao"], "name": a["name"], "city": a["city"], "iso": a["iso"],
                        "pos": a["pos"], "longest_ft": longest})
    res.sort(key=lambda a: (not a["icao"].startswith(q), -a["longest_ft"]))
    return res[:limit]


def base_from_airport(icao: str, runway: str | None = None):
    """Base and spawn point (runway threshold, runway heading) from the airport data."""
    a = airports().get((icao or "").upper())
    if not a:
        raise ScenarioError(f"Unknown airport: {icao}. Pick an airport with a hard runway of at least 5,000 ft.")
    ends = []
    for r in sorted(a["runways"], key=lambda r: -r["length_ft"]):
        for ident, la, lo, hdg in r["ends"]:
            if la is not None and lo is not None:
                other = [e for e in r["ends"] if e[0] != ident][0]
                if hdg is None and other[1] is not None:
                    hdg = bearing((la, lo), (other[1], other[2]))
                ends.append({"ident": ident, "pos": (la, lo), "hdg": round(hdg or 0), "length_ft": r["length_ft"]})
    if not ends:
        raise ScenarioError(f"{icao}: no runway threshold position in the data.")
    end = next((e for e in ends if runway and e["ident"].upper() == runway.upper()), ends[0])
    if end["length_ft"] < 7000:
        note = f"{icao} runway {end['ident']} is {end['length_ft']} ft: short for a U-2 with a full fuel load."
    else:
        note = ""
    return ({"icao": a["icao"], "name": a["name"], "pos": a["pos"],
             "spawn": {"type": "Runway", "pos": end["pos"], "hdg": end["hdg"]}, "runway": end["ident"]},
            a["iso"], note, [e["ident"] for e in ends])


# ── custom scenario → theater ───────────────────────────────────────────────────────────────────

def _pt(v, what):
    try:
        la, lo = float(v[0]), float(v[1])
    except (TypeError, ValueError, IndexError):
        raise ScenarioError(f"{what}: invalid position.")
    if not (-85 <= la <= 85 and -180 <= lo <= 180):
        raise ScenarioError(f"{what}: position out of range.")
    return (la, lo)


def _txt(v, n=300, default=""):
    s = str(v if v is not None else default).strip()
    return re.sub(r"[\x00-\x1f]", " ", s)[:n]


def slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return (s or "mission")[:32]


def custom_key(doc) -> str:
    return "custom-" + slug(doc.get("name", ""))


def to_theater(doc: dict):
    """Validate a custom scenario document and return (key, theater, brief, notams, warnings)."""
    if not isinstance(doc, dict) or doc.get("format") != FORMAT:
        raise ScenarioError("Not a STRATA scenario file.")
    warn = []
    name = _txt(doc.get("name"), 60) or "Custom mission"
    base, base_iso, note, _ = base_from_airport(doc.get("base", {}).get("icao"), doc.get("base", {}).get("runway"))
    if note:
        warn.append(note)
    hostile = [_txt(h, 60) for h in doc.get("hostile", []) if _txt(h, 60)]
    if not hostile:
        raise ScenarioError("Choose at least one opposing country: its 12 NM line is the limit of the mission.")
    from .engine.geo import _countries
    known = {f["properties"].get("ADMIN") for f in _countries()} | {f["properties"].get("NAME") for f in _countries()}
    bad = [h for h in hostile if h not in known]
    if bad:
        raise ScenarioError("Unknown country: " + ", ".join(bad))
    track = doc.get("track") or []
    if len(track) != 2:
        raise ScenarioError("Draw the stand-off track: two points, start and end.")
    A, B = _pt(track[0], "Track start"), _pt(track[1], "Track end")
    leg = dist_nm(A, B)
    if not 30 <= leg <= 250:
        raise ScenarioError(f"Track length {leg:.0f} NM: keep it between 30 and 250 NM.")
    outbound = [_pt(p, f"Outbound point {i + 1}") for i, p in enumerate(doc.get("outbound", [])[:MAX_POINTS])]
    inbound = [_pt(p, f"Inbound point {i + 1}") for i, p in enumerate(doc.get("inbound", [])[:MAX_POINTS])]
    sensor = doc.get("sensor", "ASARS")
    if sensor not in SENSORS:
        raise ScenarioError("Sensor must be ASARS or SYERS.")
    targets = []
    for i, x in enumerate(doc.get("targets", [])[:MAX_ITEMS]):
        it = x.get("int", "IMINT")
        targets.append({"name": _txt(x.get("name"), 80) or f"Target {i + 1}", "pos": _pt(x.get("pos"), f"Target {i + 1}"),
                        "int": it if it in INTS else "IMINT", "eei": _txt(x.get("eei"), 300) or "Activity and changes since the last coverage."})
    if not targets:
        raise ScenarioError("Add at least one target.")
    threats = [{"name": _txt(x.get("name"), 80) or "SAM site", "pos": _pt(x.get("pos"), f"Threat {i + 1}"),
                "range_nm": max(1, min(250, int(float(x.get("range_nm", 40)))))}
               for i, x in enumerate(doc.get("threats", [])[:MAX_ITEMS])]
    emitters = [_pt(p, f"Emitter {i + 1}") for i, p in enumerate(doc.get("emitters", [])[:2])]
    if len(emitters) < 2:
        cand = [th["pos"] for th in threats] + [x["pos"] for x in targets if "SIGINT" in x["int"]] + [x["pos"] for x in targets]
        for c in cand:
            if len(emitters) >= 2:
                break
            if c not in emitters:
                emitters.append(c)
        while len(emitters) < 2:
            emitters.append(targets[0]["pos"])
    fighters = []
    for i, x in enumerate(doc.get("fighters", [])[:6]):
        fighters.append({"type": _txt(x.get("type"), 40) or "Fighter", "unit": _txt(x.get("unit"), 120) or "Unit not specified",
                         "base": _txt(x.get("base"), 60) or f"Air base {i + 1}", "pos": _pt(x.get("pos"), f"Fighter base {i + 1}"),
                         "qra": max(2, min(60, int(float(x.get("qra", 15))))), "kt": max(250, min(900, int(float(x.get("kt", 480)))))})
    if not fighters:
        raise ScenarioError("Add at least one fighter base: the escalation of the mission depends on it.")
    # side of the targets: `away` points from the targets toward the safe side, perpendicular to the track
    brg = bearing(A, B)
    mid = ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2)
    cx = sum(x["pos"][0] for x in targets) / len(targets)
    cy = sum(x["pos"][1] for x in targets) / len(targets)
    side = doc.get("side", "auto")
    to_targets = bearing(mid, (cx, cy))
    right = (brg + 90) % 360
    targets_right = math.cos(math.radians(to_targets - right)) > 0
    if side == "left":
        targets_right = False
    elif side == "right":
        targets_right = True
    away = (brg - 90) % 360 if targets_right else right
    hours = int(doc.get("hours", 8))
    if hours not in range(3, 13):
        raise ScenarioError("Duration: 3 to 12 hours.")
    date = doc.get("date") or [2026, 12, 15]
    try:
        date = (int(date[0]), int(date[1]), int(date[2]))
    except (TypeError, ValueError, IndexError):
        raise ScenarioError("Invalid date.")
    hostile_label = _txt(doc.get("hostile_label"), 40) or " / ".join(hostile)
    fl = fighters[0]
    t = {
        "name": name, "region": _txt(doc.get("region"), 60) or name,
        "base": base, "hostile": hostile, "hostile_label": hostile_label,
        "line_name": f"the 12 NM line of {' / '.join(hostile)} territory",
        "sensor": sensor,
        "outbound": [(f"OUT{i + 1}", p) for i, p in enumerate(outbound)],
        "inbound": [(f"IN{i + 1}", p) for i, p in enumerate(inbound)],
        "track": [A, B], "away": round(away), "alt_offset_nm": max(5, min(60, int(doc.get("alt_offset_nm", 15)))),
        "targets": targets, "threats": threats, "emitters": emitters,
        "fighters": {"type": fl["type"], "from": fl["base"], "awacs": _txt(doc.get("brief", {}).get("awacs"), 80) or "the controlling agency"},
        "gnss": _txt(doc.get("gnss"), 200) or "Expect GNSS interference near the opposing coast; cross-check the INS.",
        "date": date, "custom": True,
    }
    if doc.get("start_hour") not in (None, ""):
        t["hour"] = max(0, min(23, int(doc["start_hour"])))
    br = doc.get("brief", {}) or {}
    friendly = sorted({base_iso} | {x for x in br.get("friendly_iso", []) if isinstance(x, str) and len(x) == 2})
    brief = {
        "tz": int(br.get("tz", round(base["pos"][1] / 15))), "host": _txt(br.get("host"), 60) or base_iso,
        "friendly_iso": friendly, "firs": [], "callsign": (_txt(br.get("callsign"), 12) or "DRAGON").upper(),
        "awacs": t["fighters"]["awacs"], "sar": _txt(br.get("sar"), 200) or f"Personnel recovery from {base['name']}.",
        "situation": _txt(br.get("situation"), 800) or f"Stand-off reconnaissance of {hostile_label} activity from international airspace.",
        "fighters": fighters,
        "sam": _txt(br.get("sam"), 400) or ("; ".join(f"{x['name']} ({x['range_nm']} NM)" for x in threats) or "No long-range SAM reported."),
        "ew": _txt(br.get("ew"), 300) or "GNSS interference possible near the opposing coast.",
        "maritime": _txt(br.get("maritime"), 300) or "Naval forces: collection targets; no threat above 60,000 ft.",
        "when": _txt(br.get("when"), 300) or "Air defences active at all times.",
        "how": _txt(br.get("how"), 300) or "Radio warnings on guard, radar tracking, fighter intercepts.",
        "allied_overflight": _txt(br.get("allied_overflight"), 300) or "Host-nation clearance for the departure; international airspace on station.",
    }
    notams = []
    for i, n in enumerate(doc.get("notams", [])[:20]):
        kind = n.get("kind", "DANGER")
        notams.append({"fir": _txt(n.get("fir"), 4).upper() or "----", "kind": kind if kind in NOTAM_KINDS else "DANGER",
                       "lower": max(0, min(999, int(n.get("lower", 0)))), "upper": max(0, min(999, int(n.get("upper", 999)))),
                       "area": ("circle", _pt(n.get("center"), f"NOTAM {i + 1}"), max(1, min(300, float(n.get("radius_nm", 10)))))
                       if n.get("center") else None,
                       "text": (_txt(n.get("text"), 300) or "AREA DANGEROUS TO AIRCRAFT.").upper()})
    return custom_key(doc), t, brief, notams, warn


def register(doc: dict):
    """Register a custom scenario so the planner can build it; returns (key, warnings)."""
    key, t, brief, notams, warn = to_theater(doc)
    THEATERS[key] = t
    briefdata.BRIEF[key] = brief
    airspace.NOTAMS[key] = notams
    return key, warn


def check(doc: dict):
    """Plan a custom scenario without building it: geometry for the map, checks and any reason it cannot fly."""
    key, warn = register(doc)
    t = THEATERS[key]
    res = {"key": key, "warnings": warn, "ok": False}
    try:
        p = planner.plan(key, t.get("hours_req") or int(doc.get("hours", 8)))
    except planner.Infeasible as e:
        res["error"] = str(e)
        return res
    except Exception as e:  # geometry the planner cannot handle
        res["error"] = f"Planning failed: {e}"
        return res
    res.update(ok=True, geometry=geometry(p), summary=summary(p))
    route = airspace._sample(p["out_pts"] + [p["A"], p["B"], p["B2"], p["A2"], p["A"], p["AA"], p["BA"], p["BA2"], p["AA2"]] + p["in_pts"])
    for n in airspace.NOTAMS.get(key, []):
        if n["area"] and n["kind"] in ("DANGER", "RESTRICTED") and n["upper"] >= airspace.U2_BAND[0]:
            _, c, r = n["area"]
            if min(dist_nm(c, q) for q in route) - r < 5:
                warn.append(f"NOTAM {n['kind']} area at {c[0]:.2f}, {c[1]:.2f} is less than 5 NM from the route at the U-2 levels.")
    return res


def geometry(p):
    g = {k: p[k] for k in ("A", "B", "A2", "B2", "AA", "BA", "AA2", "BA2")}
    g["out"] = p["out_pts"]
    g["in"] = p["in_pts"]
    g["line12"] = [list(l) for l in p["theater"].coast_lines()]
    g["margins"] = {k: round(v, 1) for k, v in p["margins"].items()}
    return g


def summary(p):
    return {"laps": p["laps"], "window_min": p["window"], "legs": 2 * p["laps"], "esc_lap": p["esc_lap"],
            "min_margin_nm": round(min(p["margins"].values()), 1), "hours": p["hours"],
            "transit_out_nm": round(p["transit_out"]), "transit_in_nm": round(p["transit_in"])}


def presets():
    """Built-in theaters with the durations that fit."""
    out = []
    for k in BUILTIN:
        t = THEATERS[k]
        ok = []
        for h in (4, 6, 8, 10):
            try:
                planner.plan(k, h)
                ok.append(h)
            except planner.Infeasible:
                pass
        out.append({"key": k, "name": t["name"], "region": t["region"], "base": t["base"]["name"], "icao": t["base"]["icao"],
                    "sensor": t["sensor"], "hours": ok, "targets": len(t["targets"])})
    return out


def preset_as_scenario(key: str) -> dict:
    """A built-in theater as an editable custom scenario (starting point for the editor)."""
    t = THEATERS[key]
    b = briefdata.BRIEF[key]
    return {
        "format": FORMAT, "version": FORMAT_VERSION, "name": t["name"] + " (copy)", "region": t["region"],
        "base": {"icao": t["base"]["icao"]}, "hostile": list(t["hostile"]), "hostile_label": t["hostile_label"],
        "sensor": t["sensor"], "hours": 8, "side": "auto", "alt_offset_nm": t["alt_offset_nm"],
        "outbound": [list(p) for _, p in t["outbound"]], "inbound": [list(p) for _, p in t["inbound"]],
        "track": [list(p) for p in t["track"]],
        "targets": [{**x, "pos": list(x["pos"])} for x in t["targets"]],
        "threats": [{**x, "pos": list(x["pos"])} for x in t["threats"]],
        "emitters": [list(p) for p in t["emitters"]],
        "fighters": [{**x, "pos": list(x["pos"])} for x in b["fighters"]],
        "notams": [{"fir": n["fir"], "kind": n["kind"], "lower": n["lower"], "upper": n["upper"], "text": n["text"],
                    "center": list(n["area"][1]) if n["area"] else None, "radius_nm": n["area"][2] if n["area"] else None}
                   for n in airspace.NOTAMS.get(key, [])],
        "gnss": t["gnss"],
        "brief": {k2: b[k2] for k2 in ("tz", "host", "callsign", "awacs", "sar", "situation", "sam", "ew", "maritime", "when", "how", "allied_overflight")}
                 | {"friendly_iso": b["friendly_iso"]},
    }
