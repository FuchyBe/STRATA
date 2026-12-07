# SPDX-License-Identifier: GPL-3.0-or-later
"""Briefing cards and thumbnails for generated missions (Natural Earth base map)."""
import math
import os

from PIL import Image, ImageDraw, ImageFont

from .basemap import BaseMap
from .missionhub import dest

from ..paths import FONT as F, FONT_BOLD as FB, NE, load_json
font = lambda s, b=False: ImageFont.truetype(FB if b else F, s)
BG, PANEL, LINE, TEXT, DIM, ACC, ALT, RED, AMBER = "#1b1e22", "#101214", "#2b2f35", "#e4e6e9", "#9aa0a6", "#6fb1ff", "#c9a8ff", "#e5322d", "#f1a93a"
CYAN, FIRC, ADIZC, PROHC, NOTC, GNSSC, DIVC, CITYC = "#5fd3e0", "#3f7f8c", "#e070d8", "#ff4d6d", "#ff8c1a", "#b8a05a", "#7ccf6a", "#c8ccd2"
SENS = {"ASARS": "ASARS-2B nose", "SYERS": "SYERS-2C nose"}


def _dashed(d, pts, fill, width=1, n=10):
    for i in range(len(pts) - 1):
        (ax, ay), (bx, by) = pts[i], pts[i + 1]
        for k in range(0, n, 2):
            d.line([ax + (bx - ax) * k / n, ay + (by - ay) * k / n, ax + (bx - ax) * (k + 1) / n, ay + (by - ay) * (k + 1) / n], fill=fill, width=width)


def briefing(p, path):
    t = p["t"]
    im = Image.new("RGB", (1024, 424), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 318, 424], fill=PANEL)
    d.text((20, 24), "STRATA  /  U-2 MISSIONS", font=font(11, True), fill=DIM)
    words = t["name"].upper().replace(" - ", "\n").split("\n")
    y = 50
    for w in words[:2]:
        size = 28
        while size > 14 and d.textlength(w, font=font(size, True)) > 280:
            size -= 1
        d.text((20, y), w, font=font(size, True), fill=TEXT)
        y += 36
    d.rectangle([20, y + 6, 20 + d.textlength("STAND-OFF RECON", font=font(13, True)) + 16, y + 30], fill=RED)
    d.text((28, y + 10), "STAND-OFF RECON", font=font(13, True), fill="white")
    y += 48
    d.text((20, y), "DEPARTURE / RECOVERY", font=font(11, True), fill=DIM)
    bs = 20
    while bs > 11 and d.textlength(t["base"]["name"], font=font(bs, True)) > 222:
        bs -= 1
    d.text((20, y + 16 + (20 - bs) // 2), t["base"]["name"], font=font(bs, True), fill=TEXT)
    d.text((250, y + 22), t["base"]["icao"], font=font(13), fill=TEXT)
    y += 50
    rows = [("Duration", f"{p['hours']} h 00 min"), ("Sensor", SENS[t["sensor"]]),
            ("Collection", f"{2 * p['laps']} legs x {p['window']} min"), ("Min. altitude", "60,000 ft MSL")]
    for k, v in rows:
        d.line([20, y, 298, y], fill=LINE)
        d.text((20, y + 8), k, font=font(13), fill=TEXT)
        w = d.textlength(v, font=font(13, True))
        d.text((298 - w, y + 8), v, font=font(13, True), fill=TEXT)
        y += 34

    layer = render_map(p, 1024 - 318, 380, big=False)
    im.paste(layer, (318, 0))
    d.line([318, 380, 1024, 380], fill=LINE)
    fl = 1.0
    while fl > 0.6 and legend_width(d, fl) > 1024 - 340:
        fl -= 0.05
    legend(d, 330, 391 + (1 - fl) * 6, fl, short=True)
    im.save(path, quality=92)


LEG = [("line", ACC, "Track"), ("line", ALT, "Alternate"), ("dash", RED, "12 NM line"), ("dash", AMBER, "SAM reach (notional)"),
       ("x", TEXT, "Target n (IMINT)"), ("dia", CYAN, "SIGINT only"), ("line", FIRC, "FIR"), ("dash", ADIZC, "ADIZ"),
       ("line", PROHC, "Prohibited area"), ("line", NOTC, "NOTAM danger area"), ("dot", GNSSC, "NOTAM GNSS interference"),
       ("sq", DIVC, "Diversion airfield"), ("city", DIM, "City")]


LEG_SHORT = [("line", ACC, "Track"), ("line", ALT, "Alternate"), ("dash", RED, "12 NM"), ("dash", AMBER, "SAM"),
             ("x", TEXT, "Target"), ("dia", CYAN, "SIGINT"), ("line", PROHC, "Prohibited"), ("line", NOTC, "NOTAM"), ("line", FIRC, "FIR")]


def legend_width(d, f):
    return sum(30 * f + d.textlength(l, font=font(int(12 * f))) + 20 * f for _, _, l in LEG_SHORT)


def legend(d, x0, y0, f, short=False, width=None):
    items = LEG_SHORT if short else LEG
    x, y = x0, y0
    for kind, color, label in items:
        w = 30 * f + d.textlength(label, font=font(int(12 * f))) + 20 * f
        if width and x + w > x0 + width:
            x, y = x0, y + 22 * f
        cy = y + 7 * f
        if kind == "line":
            d.line([x, cy, x + 24 * f, cy], fill=color, width=max(2, int(3 * f)))
        elif kind == "dash":
            _dashed(d, [(x, cy), (x + 24 * f, cy)], color, max(2, int(2 * f)), n=4)
        elif kind == "dot":
            _dashed(d, [(x, cy), (x + 24 * f, cy)], color, max(1, int(2 * f)), n=8)
        elif kind == "x":
            d.line([x + 6 * f, cy - 6 * f, x + 16 * f, cy + 6 * f], fill=color, width=2); d.line([x + 6 * f, cy + 6 * f, x + 16 * f, cy - 6 * f], fill=color, width=2)
        elif kind == "dia":
            _dia(d, x + 11 * f, cy, 6 * f, color)
        elif kind == "sq":
            d.rectangle([x + 7 * f, cy - 4 * f, x + 15 * f, cy + 4 * f], outline=color, width=2)
        else:
            d.ellipse([x + 8 * f, cy - 3 * f, x + 14 * f, cy + 3 * f], fill=color)
        d.text((x + 30 * f, y), label, font=font(int(12 * f)), fill=TEXT)
        x += w
    return y + 22 * f


def _dia(d, x, y, r, color):
    d.polygon([(x, y - r), (x + r, y), (x, y + r), (x - r, y)], outline=color, width=2)


def _geom_lines(g):
    """Exterior/interior lines of a polygon-ish geometry or lines, as lists of (lon, lat)."""
    out = []
    for part in getattr(g, "geoms", [g]):
        if part.is_empty:
            continue
        if part.geom_type == "Polygon":
            out.append(list(part.exterior.coords))
        elif part.geom_type in ("LineString", "LinearRing"):
            out.append(list(part.coords))
        elif part.geom_type == "MultiLineString":
            out += [list(l.coords) for l in part.geoms]
    return out


def render_map(p, mw, mh, big=False):
    """Mission map: base, airspace (FIR, ADIZ, prohibited areas, NOTAMs), 12 NM line, threats, targets, cities, track."""
    from . import airspace as asp
    from shapely.geometry import box as sbox
    from .planner import imint_ok
    import json as _json
    t = p["t"]
    key = p["key"]
    f = 1.7 if big else 1.0
    fs = lambda s, b=False: font(max(8, int(s * f)), b)
    pts = [p[k] for k in ("A", "B", "A2", "B2", "AA", "BA", "AA2", "BA2")] + [x["pos"] for x in t["targets"]] + [th["pos"] for th in t["threats"]]
    near_base = p["out_pts"][-2] if len(p["out_pts"]) > 2 else p["out_pts"][0]
    pts.append(near_base)
    la0, la1 = min(q[0] for q in pts), max(q[0] for q in pts)
    lo0, lo1 = min(q[1] for q in pts), max(q[1] for q in pts)
    padla, padlo = (la1 - la0) * 0.15 + 0.3, (lo1 - lo0) * 0.12 + 0.3
    layer = Image.new("RGB", (mw, mh), BG)
    bm = BaseMap(layer, (0, 0, mw, mh), (lo0 - padlo, lo1 + padlo, la0 - padla, la1 + padla))
    bm.draw_base()
    md = bm.d
    vlo0, vlo1, vla0, vla1 = bm.bounds
    view = sbox(vlo0, vla0, vlo1, vla1)
    xy = lambda la, lo: bm.xy(la, lo)
    labels = []   # occupied label boxes

    def free(bx):
        for o in labels:
            if not (bx[2] < o[0] or bx[0] > o[2] or bx[3] < o[1] or bx[1] > o[3]):
                return False
        return True

    def put(x, y, text, fnt, fill, anchor_dx=6):
        w = md.textlength(text, font=fnt); h = fnt.size + 2
        for dx, dy in ((anchor_dx * f, -h), (anchor_dx * f, 2), (-w - anchor_dx * f, -h), (-w - anchor_dx * f, 2), (anchor_dx * f, -2 * h), (anchor_dx * f, h)):
            bx = (x + dx, y + dy, x + dx + w, y + dy + h)
            if free(bx) and 0 <= bx[0] and bx[2] <= mw and 0 <= bx[1] and bx[3] <= mh - 30 * f:
                labels.append(bx)
                md.text((bx[0], bx[1]), text, font=fnt, fill=fill)
                return True
        return False

    # FIR boundaries
    fir_lab = []
    for icao, fd in asp.firs().items():
        g = fd["geom"]
        if not g.intersects(view):
            continue
        for line in _geom_lines(g.boundary.intersection(view)):
            if len(line) > 1:
                md.line([xy(c[1], c[0]) for c in line], fill=FIRC, width=1)
        inter = g.intersection(view)
        if inter.area > 0.02 * view.area:
            rp = inter.representative_point()
            i2, n2 = asp.fir_name(icao, key)
            fir_lab.append((rp.y, rp.x, f"{i2} {n2.upper()} FIR" if big else i2))
    # ADIZ
    for a in asp.ADIZ.get(key, []):
        _dashed(md, [xy(*q) for q in a["pts"]], ADIZC, max(2, int(2 * f)), n=12)
    # prohibited areas
    for a in asp.PROHIBITED.get(key, []):
        md.line([xy(*q) for q in a["pts"]], fill=PROHC, width=max(2, int(2 * f)))
    # territorial-sea line (12 NM)
    for line in p["theater"].coast_lines():
        q = [xy(*c) for c in line]
        if len(q) > 1:
            _dashed(md, q, RED, max(1, int(f)), n=2)
    # NOTAM areas
    nots = p.get("brief", {}).get("notams", [])
    for n in nots:
        if not n["area"]:
            continue
        _, c, r = n["area"]
        ring = [xy(*q) for q in asp.circle(c, r)]
        if n["kind"] == "GNSS":
            if big:
                _dashed(md, ring, GNSSC, max(1, int(f)), n=6)
        else:
            md.line(ring, fill=NOTC, width=max(2, int(2 * f)))
    # threat rings
    for th in t["threats"]:
        ring = [xy(*dest(*th["pos"], b, th["range_nm"])) for b in range(0, 361, 6)]
        _dashed(md, ring, AMBER, max(1, int(f)), n=2)
        x, y = xy(*th["pos"])
        md.polygon([(x, y - 7 * f), (x - 6 * f, y + 5 * f), (x + 6 * f, y + 5 * f)], outline=AMBER, width=2)
    for la, lo in t["emitters"]:
        x, y = xy(la, lo)
        md.ellipse([x - 9 * f, y - 9 * f, x + 9 * f, y + 9 * f], outline=RED, width=1)
    # transit, track, alternate
    route = p["out_pts"][1:]
    md.line([xy(*q) for q in route], fill=DIM, width=max(1, int(f)))
    md.line([xy(*q) for q in p["in_pts"]], fill=DIM, width=max(1, int(f)))
    md.line([xy(*p[k]) for k in ("A", "B", "B2", "A2", "A")], fill=ACC, width=max(3, int(3 * f)))
    md.line([xy(*p[k]) for k in ("AA", "BA", "BA2", "AA2", "AA")], fill=ALT, width=max(2, int(2 * f)))
    for k in ("A", "B", "AA", "BA"):
        x, y = xy(*p[k]); labels.append((x - 4 * f, y - 4 * f, x + 4 * f, y + 4 * f))
    x, y = xy(*p["A"]); put(x, y, "TRACK", fs(10, True), ACC)
    x, y = xy(*p["BA"]); put(x, y, "ALTERNATE", fs(10, True), ALT)
    # targets (numbered as in the collection deck)
    for i, tg in enumerate(t["targets"], 1):
        x, y = xy(*tg["pos"])
        ok = "IMINT" in tg["int"] and imint_ok(tg, p, t["sensor"])
        if ok:
            md.line([x - 5 * f, y - 5 * f, x + 5 * f, y + 5 * f], fill=TEXT, width=2); md.line([x - 5 * f, y + 5 * f, x + 5 * f, y - 5 * f], fill=TEXT, width=2)
        else:
            _dia(md, x, y, 6 * f, CYAN)
        labels.append((x - 6 * f, y - 6 * f, x + 6 * f, y + 6 * f))
        if not put(x, y, (f"{i} {tg['name'].split(' - ')[0]}" if big else str(i)), fs(10, True), TEXT if ok else CYAN):
            if not put(x, y, str(i), fs(10, True), TEXT if ok else CYAN):
                md.text((x + 6 * f, y - 4 * f), str(i), font=fs(10, True), fill=TEXT if ok else CYAN)
    # diversion airfields
    if big:
        seen = set()
        for ph, dv in p.get("brief", {}).get("diverts", []):
            if dv["icao"] in seen:
                continue
            seen.add(dv["icao"])
            la, lo = dv["pos"]
            if not (vla0 < la < vla1 and vlo0 < lo < vlo1):
                continue
            x, y = xy(la, lo)
            md.rectangle([x - 4 * f, y - 4 * f, x + 4 * f, y + 4 * f], outline=DIVC, width=2)
            put(x, y, dv["icao"], fs(9, True), DIVC)
    # base
    bla, blo = t["base"]["pos"]
    if vla0 < bla < vla1 and vlo0 < blo < vlo1:
        x, y = xy(bla, blo)
        md.ellipse([x - 5 * f, y - 5 * f, x + 5 * f, y + 5 * f], fill=ACC)
        put(x, y, t["base"]["icao"], fs(10, True), ACC)
    # cities
    places = []
    for ft in load_json(NE / "ne_10m_populated_places_simple.geojson")["features"]:
        pr = ft["properties"]
        la, lo = pr["latitude"], pr["longitude"]
        if vla0 < la < vla1 and vlo0 < lo < vlo1 and pr["pop_max"] >= (100000 if big else 300000):
            places.append((pr["pop_max"], la, lo, pr["name"]))
    places.sort(reverse=True)
    n = 0
    for pop, la, lo, name in places:
        if n >= (16 if big else 6):
            break
        x, y = xy(la, lo)
        if put(x, y, name, fs(10), CITYC):
            md.ellipse([x - 2.5 * f, y - 2.5 * f, x + 2.5 * f, y + 2.5 * f], fill=CITYC)
            n += 1
    # airspace labels last (lowest priority)
    for la, lo, txt in fir_lab:
        x, y = xy(la, lo)
        put(x, y, txt, fs(9, True), FIRC, 0)
    for a in asp.ADIZ.get(key, []):
        q = a["pts"][2]
        x, y = xy(*q); put(x - 60 * f, y, a["name"] if big else "PRC ADIZ", fs(9, True), ADIZC)
    for a in asp.PROHIBITED.get(key, []):
        q = a["pts"][len(a["pts"]) // 2]
        x, y = xy(*q); put(x, y, a["name"] if big else a["name"].split(" (")[0], fs(9, True), PROHC)
    for nt in nots:
        if nt["area"] and (big or nt["kind"] != "GNSS"):
            _, c, r = nt["area"]
            x, y = xy(*c)
            put(x, y, f"{nt['id']} {nt['kind']}" + (f" {nt['lower']}-{nt['upper']}" if big else ""), fs(9, True), NOTC if nt["kind"] != "GNSS" else GNSSC, 0)
    _scale(md, bm, mw, mh, f)
    md.text((10 * f, 8 * f), f"{t['region']} - stand-off orbit", font=fs(13, True), fill=TEXT)
    attr = "Map: Natural Earth; FIR: VATSpy Data Project (CC BY-SA 4.0), approximate; NOTAMs notional"
    md.text((mw - md.textlength(attr, font=fs(8)) - 8 * f, mh - 14 * f), attr, font=fs(8), fill=DIM)
    return layer


def _scale(md, bm, mw, mh, f):
    nm = 50 if bm.s / 60 * 50 < mw / 4 else 25
    px = nm / 60 * bm.s
    x, y = mw - px - 16 * f, mh - 30 * f
    md.line([x, y, x + px, y], fill=TEXT, width=2)
    md.line([x, y - 4 * f, x, y + 4 * f], fill=TEXT, width=2); md.line([x + px, y - 4 * f, x + px, y + 4 * f], fill=TEXT, width=2)
    md.text((x + px / 2 - 16 * f, y - 18 * f), f"{nm} NM", font=font(int(11 * f), True), fill=TEXT)


def big_map(p, path):
    W, H = 1900, 1500
    layer = render_map(p, W, H - 120, big=True)
    im = Image.new("RGB", (W, H), PANEL)
    im.paste(layer, (0, 0))
    d = ImageDraw.Draw(im)
    legend(d, 24, H - 108, 1.6, width=W - 48)
    im.save(path, quality=92)


def thumb(p, path, title_lines=None, tag=None):
    t = p["t"] if p else None
    im = Image.new("RGB", (1672, 941), "#0e1420")
    d = ImageDraw.Draw(im)
    for i in range(941):
        k = i / 940
        d.line([0, i, 1672, i], fill=tuple(int(a + (b - a) * k) for a, b in zip((8, 18, 40), (58, 78, 100))))
    d.polygon([(0, 700), (320, 672), (720, 692), (1100, 660), (1672, 690), (1672, 941), (0, 941)], fill="#141a20")
    d.text((100, 90), "STRATA  /  U-2 MISSIONS", font=font(30, True), fill="#d9dde1")
    lines = title_lines or [t["name"].upper().split(" - ")[0], f"{p['hours']} H STAND-OFF"]
    y = 560
    for line in lines:
        d.text((100, y), line, font=font(96 if len(line) < 20 else 74, True), fill="white")
        y += 108
    tag = tag or t["base"]["name"].upper()
    w = d.textlength(tag, font=font(34, True))
    d.rectangle([96, y + 10, 96 + w + 36, y + 64], fill=RED)
    d.text((114, y + 18), tag, font=font(34, True), fill="white")
    im.save(path, quality=90)


def pack_thumb(path, lines=("U-2 STAND-OFF", "MISSIONS"), tag="8 THEATERS - 4 TO 10 H"):
    thumb(None, path, list(lines), tag)
