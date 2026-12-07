# SPDX-License-Identifier: GPL-3.0-or-later
"""Briefing base map from Natural Earth (public domain): land, borders, places, plus the mission overlay."""
import json
import math
import os
from PIL import Image, ImageDraw, ImageFont

from ..paths import FONT as F, FONT_BOLD as FB, NE, load_json
font = lambda s, b=False: ImageFont.truetype(FB if b else F, s)

SEA, LAND, BORDER, GRID, TEXT, DIM = "#0c1218", "#3a4048", "#7d848e", "#1c232c", "#e4e6e9", "#9aa0a6"
_cache = {}


def _load(name):
    if name not in _cache:
        _cache[name] = load_json(NE / (name + ".geojson"))["features"]
    return _cache[name]


def _rings(geom):
    if geom["type"] == "Polygon":
        return geom["coordinates"]
    if geom["type"] == "MultiPolygon":
        return [r for poly in geom["coordinates"] for r in poly]
    if geom["type"] == "LineString":
        return [geom["coordinates"]]
    if geom["type"] == "MultiLineString":
        return geom["coordinates"]
    return []


class BaseMap:
    """Equirectangular map scaled by cos(mid-latitude) so distances look right at this scale."""

    def __init__(self, img, box, bounds):
        self.im, self.d = img, ImageDraw.Draw(img)
        self.x0, self.y0, self.x1, self.y1 = box
        lo0, lo1, la0, la1 = bounds
        k = math.cos(math.radians((la0 + la1) / 2))
        # fit the bounds into the box keeping the aspect
        sx = (self.x1 - self.x0) / ((lo1 - lo0) * k)
        sy = (self.y1 - self.y0) / (la1 - la0)
        self.s = min(sx, sy)
        self.k = k
        self.clo, self.cla = (lo0 + lo1) / 2, (la0 + la1) / 2
        self.cx, self.cy = (self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2
        hw = (self.x1 - self.x0) / 2 / (self.s * k)
        hh = (self.y1 - self.y0) / 2 / self.s
        self.bounds = (self.clo - hw, self.clo + hw, self.cla - hh, self.cla + hh)

    def xy(self, la, lo):
        return self.cx + (lo - self.clo) * self.k * self.s, self.cy - (la - self.cla) * self.s

    def _visible(self, ring):
        lo0, lo1, la0, la1 = self.bounds
        los = [c[0] for c in ring]; las = [c[1] for c in ring]
        return not (max(los) < lo0 or min(los) > lo1 or max(las) < la0 or min(las) > la1)

    def draw_base(self, places=()):
        d = self.d
        d.rectangle([self.x0, self.y0, self.x1, self.y1], fill=SEA)
        from shapely.geometry import box, shape
        lo0, lo1, la0, la1 = self.bounds
        view = box(lo0 - 1, la0 - 1, lo1 + 1, la1 + 1)
        for f in _load("ne_10m_land"):
            g = shape(f["geometry"])
            if not g.intersects(view):
                continue
            g = g.intersection(view)
            for poly in getattr(g, "geoms", [g]):
                if poly.geom_type != "Polygon" or poly.is_empty:
                    continue
                d.polygon([self.xy(y, x) for x, y in poly.exterior.coords], fill=LAND)
                for hole in poly.interiors:
                    d.polygon([self.xy(y, x) for x, y in hole.coords], fill=SEA)
        lo0, lo1, la0, la1 = self.bounds
        for lo in range(math.ceil(lo0), math.floor(lo1) + 1):
            x, _ = self.xy(0, lo); d.line([x, self.y0, x, self.y1], fill=GRID)
        for la in range(math.ceil(la0), math.floor(la1) + 1):
            _, y = self.xy(la, 0); d.line([self.x0, y, self.x1, y], fill=GRID)
        for f in _load("ne_10m_admin_0_boundary_lines_land"):
            mdl = f["properties"].get("NAME") == "Military Demarcation Line 1953"
            for line in _rings(f["geometry"]):
                if self._visible(line):
                    d.line([self.xy(c[1], c[0]) for c in line], fill="#e5322d" if mdl else BORDER, width=2 if mdl else 1)
        for name in places:
            for f in _load("ne_10m_populated_places_simple"):
                if f["properties"]["name"] == name:
                    lo, la = f["geometry"]["coordinates"]
                    x, y = self.xy(la, lo)
                    d.ellipse([x - 2.5, y - 2.5, x + 2.5, y + 2.5], fill=DIM)
                    d.text((x + 5, y - 7), name, font=font(11), fill=DIM)
                    break

    def label(self, la, lo, text, size=13, fill=DIM, bold=True):
        x, y = self.xy(la, lo)
        self.d.text((x, y), text, font=font(size, bold), fill=fill)

    def scale_bar(self, nm=50):
        px = nm / 60 * self.s  # 1 NM = 1/60 degree of latitude
        x, y = self.x1 - px - 16, self.y1 - 14
        self.d.line([x, y, x + px, y], fill=TEXT, width=2)
        self.d.line([x, y - 4, x, y + 4], fill=TEXT, width=2); self.d.line([x + px, y - 4, x + px, y + 4], fill=TEXT, width=2)
        self.d.text((x + px / 2 - 16, y - 18), f"{nm} NM", font=font(11, True), fill=TEXT)

    def clip_frame(self):
        """Repaint outside the map box (land polygons overflow it)."""
        return [self.x0, self.y0, self.x1, self.y1]
