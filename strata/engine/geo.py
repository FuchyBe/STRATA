# SPDX-License-Identifier: GPL-3.0-or-later
"""Hostile areas from Natural Earth, with 12 NM territorial seas, measured in a local equidistant projection."""
import json
import os
from functools import lru_cache

from pyproj import Transformer
from shapely.geometry import LineString, Point, shape
from shapely.ops import transform, unary_union

from ..paths import NE, load_json
NM = 1852.0
TERRITORIAL_NM = 12

# Small islands that Natural Earth may omit or attribute differently; held by the hostile side.
EXTRA_ISLANDS = {
    "Iran": [(25.87, 55.03), (26.26, 55.31), (26.24, 55.15)],   # Abu Musa, Greater Tunb, Lesser Tunb (Iranian-administered)
    "Ukraine": [(45.255, 30.204)],                                # Snake Island
    # Chinese-held features: Spratly outposts, Scarborough Shoal, Woody Island
    "China": [(9.90, 115.54), (10.92, 114.08), (9.55, 112.89), (10.21, 114.22), (9.72, 114.28), (8.86, 112.84),
              (10.04, 114.07), (15.15, 117.76), (16.83, 112.34)],
    # Russian islands in the Gulf of Finland
    "Russia": [(60.05, 26.97), (59.85, 27.20), (60.00, 27.85), (60.03, 28.37)],
}


@lru_cache(maxsize=1)
def _countries():
    return load_json(NE / "ne_10m_admin_0_countries.geojson")["features"]


class Theater:
    def __init__(self, hostile_names, center):
        lat, lon = center
        self.fwd = Transformer.from_crs("EPSG:4326", f"+proj=aeqd +lat_0={lat} +lon_0={lon} +units=m", always_xy=True).transform
        self.inv = Transformer.from_crs(f"+proj=aeqd +lat_0={lat} +lon_0={lon} +units=m", "EPSG:4326", always_xy=True).transform
        geoms = []
        for f in _countries():
            p = f["properties"]
            if p.get("ADMIN") in hostile_names or p.get("NAME") in hostile_names:
                g = shape(f["geometry"])
                # keep only the part near the theater (Russia is huge)
                geoms.append(g.intersection(shape({"type": "Polygon", "coordinates": [[(lon - 15, lat - 10), (lon + 15, lat - 10), (lon + 15, lat + 10), (lon - 15, lat + 10), (lon - 15, lat - 10)]]})))
        for name in hostile_names:
            for la, lo in EXTRA_ISLANDS.get(name, []):
                geoms.append(Point(lo, la).buffer(0.01))
        land = unary_union([transform(self.fwd, g) for g in geoms if not g.is_empty])
        self.land = land
        self.ts = land.buffer(TERRITORIAL_NM * NM)          # land + territorial sea

    def xy(self, p):
        return self.fwd(p[1], p[0])

    def margin_nm(self, a, b=None):
        """Distance in NM from a point or a segment to the edge of the territorial sea (negative = inside)."""
        geom = Point(self.xy(a)) if b is None else LineString([self.xy(a), self.xy(b)])
        if geom.intersects(self.ts):
            return -geom.intersection(self.ts).length / NM if b is not None else -self.ts.boundary.distance(geom) / NM
        return self.ts.distance(geom) / NM

    def boundary_points(self, near, within_nm, spacing_nm):
        """Points on the 12 NM line within `within_nm` of any of the `near` points, for violation triggers."""
        line = self.ts.boundary
        n = int(line.length / (spacing_nm * NM))
        pts = []
        near_xy = [Point(self.xy(p)) for p in near]
        for i in range(n):
            q = line.interpolate(i * spacing_nm * NM)
            if min(q.distance(z) for z in near_xy) <= within_nm * NM:
                lo, la = self.inv(q.x, q.y)
                pts.append((la, lo))
        return pts

    def coast_lines(self):
        """Territorial-sea outline as lat/lon polylines, for the briefing map."""
        out = []
        b = self.ts.boundary
        for g in getattr(b, "geoms", [b]):
            out.append([(la, lo) for lo, la in (self.inv(x, y) for x, y in g.coords)])
        return out
