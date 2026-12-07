# SPDX-License-Identifier: GPL-3.0-or-later
"""Airspace layers for the briefing: FIRs, ADIZ, prohibited areas, NOTAMs.

FIR boundaries: VATSpy Data Project (CC BY-SA 4.0), simulation-grade, approximate.
ADIZ: published coordinates (PRC statement of 23 Nov 2013). Korean P-518 areas: Korea eAIP ENR 5.1.
NOTAMs: notional, modelled on recurring real NOTAM types. Never use for real-world flight.
"""
import json
import os
import random
from datetime import datetime, timedelta

from shapely.geometry import LineString, Point, shape
from shapely.ops import unary_union

from .missionhub import dest, dist_nm

from ..paths import AIR, load_json, open_text
U2_BAND = (600, 700)  # flight levels on station


def _dms(s):
    """'373900N 1261000E' -> (lat, lon)."""
    a, b = s.split()
    la = int(a[:2]) + int(a[2:4]) / 60 + int(a[4:6]) / 3600
    lo = int(b[:3]) + int(b[3:5]) / 60 + int(b[5:7]) / 3600
    return (la if a[-1] == "N" else -la, lo if b[-1] == "E" else -lo)


# ------------------------------------------------------------------ FIRs
# VATSpy ids -> real ICAO FIR (VATSpy splits some FIRs into ACC sectors)
VMAP = {"RKRR": ("RKRR", "Incheon"), "RKDA": ("RKRR", "Incheon"), "ZKKP": ("ZKKP", "Pyongyang"),
        "EGTT": ("EGTT", "London"), "EGTL": ("EGTT", "London"), "EHAA": ("EHAA", "Amsterdam"), "EDWW": ("EDWW", "Bremen"),
        "EKDK": ("EKDK", "Copenhagen"), "ESAA": ("ESAA", "Sweden"), "UMKK": ("UMKK", "Kaliningrad"), "EYVL": ("EYVL", "Vilnius"),
        "EPWW": ("EPWW", "Warszawa"), "EVRR": ("EVRR", "Riga"), "EETT": ("EETT", "Tallinn"), "UMMV": ("UMMV", "Minsk"),
        "LCCC": ("LCCC", "Nicosia"), "LTAA": ("LTAA", "Ankara"), "LTBB": ("LTBB", "Istanbul"), "LBSR": ("LBSR", "Sofia"),
        "LRBB": ("LRBB", "Bucuresti"), "UKFV": ("UKFV", "Simferopol"), "UKOV": ("UKOV", "Odesa"), "URRV": ("URRV", "Rostov"),
        "LGGG": ("LGGG", "Athinai"), "OMAE": ("OMAE", "Emirates"), "OIIX": ("OIIX", "Tehran"), "OBBB": ("OBBB", "Bahrain"),
        "OOMM": ("OOMM", "Muscat"), "OKAC": ("OKAC", "Kuwait"), "RPHI": ("RPHI", "Manila"), "ZJSY": ("ZJSA", "Sanya"),
        "VVHM": ("VVHM", "Ho Chi Minh"), "WBFC": ("WBFC", "Kota Kinabalu"), "RJDG": ("RJJJ", "Fukuoka"), "RJTG": ("RJJJ", "Fukuoka"),
        "RJBG": ("RJJJ", "Fukuoka"), "RJJJ": ("RJJJ", "Fukuoka"), "RCAA": ("RCAA", "Taipei"), "ZSSS": ("ZSHA", "Shanghai"),
        "ZYTX": ("ZYSH", "Shenyang"), "ENBD": ("ENOR", "Polaris"), "ENOR": ("ENOR", "Polaris"), "ENOB": ("ENOB", "Bodo Oceanic"),
        "ULLL": ("ULLL", "St Petersburg"), "UUWV": ("UUWV", "Moscow"), "EFIN": ("EFIN", "Finland")}
OVERRIDE = {"arctic": {"ULLL": ("ULMM", "Murmansk")}}   # VATSpy merges the Murmansk FIR into ULLL
_FIR = None


def firs():
    global _FIR
    if _FIR is None:
        names = {}
        sec = False
        for line in open_text(AIR / "FIRs.txt"):
            if line.startswith("["):
                sec = line.startswith("[FIRs]")
                continue
            if sec and "|" in line:
                icao, name, *_ = line.strip().split("|")
                names.setdefault(icao, name.split(" - ")[-1].replace(" ACC", "").replace(" (Bandbox Sector)", "").strip())
        geo = load_json(AIR / "Boundaries.geojson")
        parts = {}
        for f in geo["features"]:
            i = f["properties"]["id"]
            if "-" in i or len(i) != 4:
                continue
            parts.setdefault(i, []).append(shape(f["geometry"]).buffer(0))
        merged = {}
        for i, g in parts.items():
            if i in VMAP:
                merged.setdefault(VMAP[i], []).extend(g)
        _FIR = {icao: {"name": name, "geom": unary_union(g)} for (icao, name), g in merged.items()}
    return _FIR


def fir_name(icao, key=None):
    for vid, (i, n) in OVERRIDE.get(key, {}).items():
        if icao == i or icao == vid:
            return i, n
    return icao, firs()[icao]["name"] if icao in firs() else icao


def _lab(geo, i):
    for f in geo["features"]:
        if f["properties"]["id"] == i:
            return f["properties"]["label_lat"], f["properties"]["label_lon"]
    return None


def firs_crossed(route, key=None):
    """Ordered list of (icao, name) of the FIRs the route crosses."""
    out = []
    for a, b in zip(route[:-1], route[1:]):
        n = max(2, int(dist_nm(a, b) / 10))
        for k in range(n + 1):
            la, lo = a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n
            pt = Point(lo, la)
            hit = None
            for i, f in firs().items():
                if f["geom"].contains(pt):
                    hit = fir_name(i, key)
                    break
            hit = hit or ("----", "no FIR in dataset")
            if not out or out[-1] != hit:
                out.append(hit)
    seen, res = set(), []
    for h in out:
        if h not in seen:
            seen.add(h)
            res.append(h)
    return res


# ------------------------------------------------------------------ fixed airspace
ADIZ = {
    "ecs": [{"name": "PRC East China Sea ADIZ (2013)", "open": True,
             "pts": [_dms(s) for s in ("331100N 1214700E", "331100N 1250000E", "310000N 1282000E",
                                        "253800N 1250000E", "244500N 1230000E", "264400N 1205800E")],
             "rule": "China demands flight plans, radio and transponder identification; the United States and Japan do not recognise these rules for state aircraft."}],
}

PROHIBITED = {
    "korea": [
        {"name": "RK P518 (GND-UNL)", "open": True,
         "pts": [_dms(s) for s in ("373900N 1261000E", "374300N 1264100E", "373800N 1265300E", "375800N 1274000E",
                                    "380400N 1283100E", "380800N 1283200E", "381200N 1283600E")],
         "north": True},
        {"name": "RK P518W (GND-UNL)", "open": True,
         "pts": [_dms(s) for s in ("380000N 1245100E", "380000N 1240900E", "373000N 1243800E", "373000N 1255000E",
                                    "373900N 1261000E", "374213N 1260951E", "374255N 1260633E")], "north": False},
        {"name": "RK P518E (GND-UNL)", "open": True,
         "pts": [_dms(s) for s in ("381600N 1283300E", "382200N 1284700E", "383800N 1283800E", "383800N 1282200E")], "north": False},
    ],
}


def prohibited_violation(key, legs):
    """True if a leg goes north of the P-518 southern limit (Korea)."""
    for a in PROHIBITED.get(key, []):
        if not a.get("north"):
            continue
        line = a["pts"]
        poly_pts = [(lo, la) for la, lo in line] + [(line[-1][1], 40.0), (line[0][1], 40.0)]
        from shapely.geometry import Polygon
        zone = Polygon(poly_pts)
        for x, y in legs:
            if LineString([(x[1], x[0]), (y[1], y[0])]).intersects(zone):
                return a["name"]
    return None


# ------------------------------------------------------------------ NOTAMs (notional)
# area: ("circle", (lat, lon), radius_nm) or None. lower/upper in FL (0 = SFC, 999 = UNL).
NOTAMS = {
    "korea": [
        {"fir": "RKRR", "kind": "GNSS", "lower": 0, "upper": 999, "area": ("circle", (37.75, 126.60), 50),
         "text": "GNSS (GPS) SIGNAL UNRELIABLE OR UNAVAILABLE DUE TO INTERFERENCE FROM NORTH OF THE MDL. AIRCRAFT REPORT LOSS OF GNSS TO ATC."},
        {"fir": "ZKKP", "kind": "DANGER", "lower": 0, "upper": 999, "area": ("circle", (39.10, 129.60), 30),
         "text": "DPRK NAVIGATIONAL WARNING: MISSILE FIRING. AREA DANGEROUS TO AIRCRAFT AND SHIPPING. NO PRIOR NOTICE TO ICAO."},
        {"fir": "RKRR", "kind": "INFO", "lower": 0, "upper": 999, "area": None,
         "text": "P518, P518W AND P518E (KOREA TACTICAL ZONE) ACTIVE H24. ENTRY PROHIBITED WITHOUT MCRC CLEARANCE. AIRCRAFT APPROACHING WILL BE INTERCEPTED."},
    ],
    "baltic": [
        {"fir": "EPWW", "kind": "GNSS", "lower": 0, "upper": 999, "area": ("circle", (55.00, 19.40), 110),
         "text": "GNSS INTERFERENCE (JAMMING AND SPOOFING) OVER THE SOUTHERN BALTIC SEA. GNSS MAY BE UNRELIABLE OR UNAVAILABLE. EXPECT FALSE POSITIONS."},
        {"fir": "UMKK", "kind": "DANGER", "lower": 0, "upper": 999, "area": ("circle", (55.45, 20.05), 15),
         "text": "RUSSIAN NAVY MISSILE AND ARTILLERY FIRING. AREA DANGEROUS. AVOID."},
        {"fir": "ESAA", "kind": "INFO", "lower": 0, "upper": 999, "area": None,
         "text": "INCREASED MILITARY ACTIVITY IN THE BALTIC SEA. NON-COOPERATIVE AIRCRAFT WITHOUT TRANSPONDER MAY OPERATE. MAINTAIN LISTENING WATCH 121.500."},
    ],
    "blacksea": [
        {"fir": "LRBB", "kind": "GNSS", "lower": 0, "upper": 999, "area": ("circle", (44.20, 30.90), 90),
         "text": "GNSS INTERFERENCE OVER THE WESTERN BLACK SEA. GNSS MAY BE UNRELIABLE. SPOOFING TO FALSE POSITIONS REPORTED."},
        {"fir": "UKFV", "kind": "DANGER", "lower": 0, "upper": 999, "area": ("circle", (44.60, 32.40), 20),
         "text": "MISSILE AND ARTILLERY FIRING. AREA DANGEROUS TO AIRCRAFT. (ISSUED BY THE RUSSIAN SIDE; THE SIMFEROPOL FIR IS UNDER UKRAINIAN AUTHORITY UNDER ICAO.)"},
        {"fir": "UKOV", "kind": "CLOSED", "lower": 0, "upper": 999, "area": None,
         "text": "AIRSPACE OF UKRAINE CLOSED TO CIVIL AIRCRAFT SINCE 24 FEB 2022. CONFLICT ZONE: SEE EASA CZIB AND STATE ADVISORIES."},
    ],
    "gulf": [
        {"fir": "OIIX", "kind": "DANGER", "lower": 0, "upper": 999, "area": ("circle", (26.35, 56.35), 20),
         "text": "IRGC NAVAL EXERCISE: MISSILE FIRING IN THE STRAIT OF HORMUZ. AREA DANGEROUS. AVOID."},
        {"fir": "OMAE", "kind": "GNSS", "lower": 0, "upper": 999, "area": ("circle", (25.90, 55.00), 110),
         "text": "GNSS INTERFERENCE AND SPOOFING REPORTED IN THE ARABIAN GULF AND THE STRAIT OF HORMUZ. CROSS-CHECK POSITION WITH OTHER MEANS."},
        {"fir": "OIIX", "kind": "INFO", "lower": 0, "upper": 999, "area": None,
         "text": "AIRCRAFT APPROACHING THE TEHRAN FIR MAY BE CHALLENGED BY IRANIAN MILITARY ON 121.500 AND 243.000. SEE STATE ADVISORIES FOR THE TEHRAN FIR."},
    ],
    "scs": [
        {"fir": "RPHI", "kind": "DANGER", "lower": 0, "upper": 999, "area": ("circle", (10.60, 115.15), 25),
         "text": "PLA NAVY EXERCISE: LIVE FIRING. AREA DANGEROUS TO AIRCRAFT AND SHIPPING. (ISSUED BY CHINA; AREA IN THE MANILA FIR.)"},
        {"fir": "RPHI", "kind": "INFO", "lower": 0, "upper": 999, "area": None,
         "text": "AIRCRAFT NEAR THE SPRATLY ISLANDS MAY RECEIVE RADIO WARNINGS FROM CHINESE MILITARY STATIONS. MAINTAIN COURSE IN INTERNATIONAL AIRSPACE AND REPORT TO ATC."},
    ],
    "ecs": [
        {"fir": "ZSSS", "kind": "DANGER", "lower": 0, "upper": 999, "area": ("circle", (28.85, 122.35), 15),
         "text": "PLA LIVE FIRING. AREA DANGEROUS TO AIRCRAFT AND SHIPPING. AVOID."},
        {"fir": "ZSSS", "kind": "INFO", "lower": 0, "upper": 999, "area": None,
         "text": "EAST CHINA SEA AIR DEFENSE IDENTIFICATION ZONE: AIRCRAFT TO REPORT FLIGHT PLAN AND IDENTIFY. (NOT RECOGNISED FOR STATE AIRCRAFT BY THE UNITED STATES AND JAPAN.)"},
    ],
    "arctic": [
        {"fir": "ENOR", "kind": "GNSS", "lower": 0, "upper": 999, "area": ("circle", (69.90, 30.00), 80),
         "text": "GNSS INTERFERENCE IN FINNMARK AND THE BARENTS SEA. GNSS MAY BE UNRELIABLE OR UNAVAILABLE AT ALL ALTITUDES."},
        {"fir": "ULMM", "kind": "DANGER", "lower": 0, "upper": 999, "area": ("circle", (71.30, 38.60), 30),
         "text": "NORTHERN FLEET MISSILE FIRING IN THE BARENTS SEA. AREA DANGEROUS. AVOID."},
        {"fir": "ENOB", "kind": "INFO", "lower": 0, "upper": 999, "area": None,
         "text": "POLAR LOWS AND SEVERE ICING FORECAST. NO OPERATIONAL SAR COVERAGE EAST OF 32E."},
    ],
    "gof": [
        {"fir": "EFIN", "kind": "GNSS", "lower": 0, "upper": 999, "area": ("circle", (60.40, 27.80), 70),
         "text": "GNSS INTERFERENCE IN SOUTH-EAST FINLAND AND THE EASTERN GULF OF FINLAND. GNSS MAY BE UNRELIABLE OR UNAVAILABLE."},
        {"fir": "ULLL", "kind": "DANGER", "lower": 0, "upper": 200, "area": ("circle", (59.95, 28.10), 10),
         "text": "NAVAL GUNNERY. AREA DANGEROUS TO AIRCRAFT."},
        {"fir": "EFIN", "kind": "INFO", "lower": 0, "upper": 999, "area": None,
         "text": "FLIGHTS NEAR THE FINLAND-RUSSIA BORDER: KEEP CLEAR OF THE BORDER ZONE RESTRICTIONS PUBLISHED IN AIP FINLAND. REPORT ANY GNSS LOSS."},
    ],
}


ALTRV_FIR = {"korea": "RKRR", "baltic": "ESAA", "blacksea": "LRBB", "gulf": "OMAE", "scs": "RPHI", "ecs": "RJJJ", "arctic": "ENOB", "gof": "EFIN"}
HOSTILE_FIR = {"UMKK", "ULLL", "ULMM", "UKFV", "URRV", "OIIX", "ZSHA", "ZKKP", "ZJSA"}


def _fl(v):
    return "SFC" if v == 0 else ("UNL" if v >= 999 else f"FL{v:03d}")


def notams(key, p, day, callsign, seed):
    """NOTAM list for the briefing, with the mission's own ALTRV and relevance to the flight."""
    r = random.Random(seed)
    start = datetime(*day) - timedelta(days=1)
    out = []
    route = [p["A"], p["B"], p["B2"], p["A2"], p["A"], p["AA"], p["BA"], p["BA2"], p["AA2"], p["AA"]]
    full = p["out_pts"] + [p["A"], p["B"], p["AA"], p["BA"]] + p["in_pts"]
    for n in NOTAMS.get(key, []):
        nid = f"{r.choice('ABCDE')}{r.randint(1000, 4999)}/26"
        if n["area"]:
            _, c, rad = n["area"]
            d_track = min(dist_nm(c, q) for q in _sample(route)) - rad
            d_route = min(dist_nm(c, q) for q in _sample(full)) - rad
            where = f"PSN {_ll(c)} RADIUS {rad} NM"
        else:
            d_track = d_route = None
            where = "FIR-WIDE"
        band = n["lower"] <= U2_BAND[1] and n["upper"] >= U2_BAND[0]
        if n["area"] is None:
            rel = "Information"
        elif d_route < 0:
            rel = "ON ROUTE" + (" - flight level affected" if band else " - below the cruise level")
        else:
            rel = (f"{max(d_track, 0):.0f} NM from the track" if d_track is not None else "") + ("; all levels" if band else f"; below FL{U2_BAND[0]}")
        b, c_ = start, start + timedelta(days=4)
        if n["kind"] == "DANGER":
            b = datetime(*day, 6, 0) ; c_ = datetime(*day, 16, 0)
        out.append({"id": nid, "fir": n["fir"], "kind": n["kind"], "text": n["text"], "where": where,
                    "lower": _fl(n["lower"]), "upper": _fl(n["upper"]), "b": b.strftime("%y%m%d%H%M"), "c": c_.strftime("%y%m%d%H%M"),
                    "rel": rel, "area": n["area"], "band": band, "clear_nm": d_track})
    # the mission's own altitude reservation
    out.append({"id": f"{r.choice('ABCDE')}{r.randint(5000, 9999)}/26", "fir": ALTRV_FIR.get(key) or next((i for i, _ in firs_crossed([p["A"], p["B"]]) if i != "----"), "----"), "kind": "ALTRV",
                "text": f"MILITARY ALTITUDE RESERVATION {callsign.replace(' ', '')}: HIGH-ALTITUDE RECONNAISSANCE AIRCRAFT OPERATING "
                        f"BETWEEN {_ll(p['A'])} AND {_ll(p['B'])} AND ALTERNATE TRACK. CIVIL TRAFFIC NOT AFFECTED BELOW FL600.",
                "where": "TRACK AND ALTERNATE TRACK, 10 NM EACH SIDE", "lower": "FL600", "upper": "FL750",
                "b": datetime(*day, 0, 0).strftime("%y%m%d%H%M"), "c": (datetime(*day) + timedelta(days=1)).strftime("%y%m%d%H%M"),
                "rel": "Own mission", "area": None, "band": True, "clear_nm": None})
    return out


def _sample(pts, step=5):
    res = []
    for a, b in zip(pts[:-1], pts[1:]):
        n = max(1, int(dist_nm(a, b) / step))
        res += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n + 1)]
    return res


def _ll(p):
    la, lo = p
    return f"{abs(la):05.2f}{'N' if la >= 0 else 'S'} {abs(lo):06.2f}{'E' if lo >= 0 else 'W'}"


def circle(c, r, step=6):
    return [dest(*c, b, r) for b in range(0, 361, step)]
