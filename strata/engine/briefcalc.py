# SPDX-License-Identifier: GPL-3.0-or-later
"""Computed briefing elements: diversion airfields, countries overflown, reaction times, ephemeris, timeline."""
import csv
import json
import math
import os
import random
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from shapely.geometry import Point, shape
from shapely.prepared import prep

from .missionhub import bearing, dest, dist_nm

from ..paths import NE, load_json, open_text
HARD = ("ASP", "CON", "PEM", "BIT", "ASPH", "CONC", "TAR", "ASPHALT", "CONCRETE")


@lru_cache(maxsize=1)
def _airports():
    rw = {}
    for r in csv.DictReader(open_text(NE / "runways.csv")):
        if r["closed"] == "1" or not r["length_ft"]:
            continue
        surf = r["surface"].upper()
        if not any(h in surf for h in HARD):
            continue
        L = int(float(r["length_ft"]))
        if L > rw.get(r["airport_ident"], (0, ""))[0]:
            rw[r["airport_ident"]] = (L, f"{r['le_ident']}/{r['he_ident']}")
    out = []
    for a in csv.DictReader(open_text(NE / "airports.csv")):
        if a["type"] not in ("large_airport", "medium_airport") or a["ident"] not in rw:
            continue
        L, rid = rw[a["ident"]]
        if L < 7000:
            continue
        name = a["name"]
        mil = any(k in name.lower() for k in ("air base", " ab", "raf ", "naval", "air force", "airbase", "military", "nas "))
        out.append({"icao": a["ident"], "name": name, "iso": a["iso_country"], "pos": (float(a["latitude_deg"]), float(a["longitude_deg"])),
                    "elev": a["elevation_ft"], "len": L, "rwy": rid, "mil": mil})
    return out


def diverts(point, countries, n=3, exclude=()):
    c = [a for a in _airports() if a["iso"] in countries and a["icao"] not in exclude]
    c.sort(key=lambda a: dist_nm(point, a["pos"]))
    res = []
    for a in c[:n]:
        res.append({**a, "dist": dist_nm(point, a["pos"]), "brg": bearing(point, a["pos"])})
    return res


@lru_cache(maxsize=1)
def _countries():
    fs = load_json(NE / "ne_10m_admin_0_countries.geojson")["features"]
    return [(f["properties"]["ADMIN"], f["properties"]["ISO_A2_EH"], prep(shape(f["geometry"])), shape(f["geometry"]).bounds) for f in fs]


def overflown(points, step_nm=5):
    """Countries crossed along a polyline, in order (land only; sea = international or territorial waters)."""
    seen, order = set(), []
    for i in range(len(points) - 1):
        a, b = points[i], points[i + 1]
        d = dist_nm(a, b)
        brg = bearing(a, b)
        for k in range(int(d // step_nm) + 1):
            q = dest(a[0], a[1], brg, min(d, k * step_nm))
            pt = Point(q[1], q[0])
            for name, iso, geom, bb in _countries():
                if bb[0] <= q[1] <= bb[2] and bb[1] <= q[0] <= bb[3] and geom.contains(pt):
                    if name not in seen:
                        seen.add(name)
                        order.append((name, iso))
                    break
    return order


def reaction(fighter, track_pts):
    d = min(dist_nm(fighter["pos"], q) for q in track_pts)
    transit = d / fighter["kt"] * 60
    return {"dist": d, "transit": transit, "total": fighter["qra"] + transit}


def sun(lat, lon, when_utc):
    """Solar elevation (deg) - NOAA simplified."""
    doy = when_utc.timetuple().tm_yday
    h = when_utc.hour + when_utc.minute / 60
    g = 2 * math.pi / 365 * (doy - 1 + (h - 12) / 24)
    decl = 0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    tst = h * 60 + eqt + 4 * lon
    ha = math.radians(tst / 4 - 180)
    la = math.radians(lat)
    cz = math.sin(la) * math.sin(decl) + math.cos(la) * math.cos(decl) * math.cos(ha)
    return math.degrees(math.asin(max(-1, min(1, cz))))


def sunrise_sunset(lat, lon, day_utc):
    """Sunrise and sunset (UTC) by scanning the day; None if polar night or midnight sun."""
    t0 = datetime(day_utc.year, day_utc.month, day_utc.day, tzinfo=timezone.utc) - timedelta(hours=12)
    prev = sun(lat, lon, t0)
    rise = sett = None
    for m in range(1, 48 * 60, 2):
        t = t0 + timedelta(minutes=m)
        e = sun(lat, lon, t)
        if prev < -0.83 <= e and rise is None and t.date() >= (day_utc - timedelta(hours=6)).date():
            rise = t
        if prev >= -0.83 > e and rise is not None and sett is None:
            sett = t
        prev = e
    return rise, sett


def moon_illumination(when_utc):
    ref = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)  # a new moon
    age = ((when_utc - ref).total_seconds() / 86400) % 29.530588
    return round((1 - math.cos(2 * math.pi * age / 29.530588)) / 2 * 100), age


def mission_ids(key, hours, seed_text):
    r = random.Random(f"{key}-{hours}-{seed_text}")
    octal = lambda: "".join(str(r.randint(0, 7)) for _ in range(4))
    squawk = octal()
    while squawk in ("7500", "7600", "7700", "7000", "1200", "2000"):
        squawk = octal()
    return {
        "number": r.randint(11, 69),
        "squawk": squawk,
        "uhf_primary": f"{r.randint(225, 399)}.{r.choice(['000', '025', '050', '075', '100', '125', '150', '175', '200', '225', '250', '275', '300', '325', '350', '375', '400', '425', '450', '475', '500', '525', '550', '575', '600', '625', '650', '675', '700', '725', '750', '775', '800', '825', '850', '875', '900', '925', '950', '975'])}",
        "uhf_backup": f"{r.randint(225, 399)}.{r.choice(['050', '150', '250', '350', '450', '550', '650', '750', '850', '950'])}",
        "satcom": f"SATCOM channel {r.randint(10, 99)}",
        "seed": r,
    }
