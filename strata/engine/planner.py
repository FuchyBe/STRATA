# SPDX-License-Identifier: GPL-3.0-or-later
"""U-2 stand-off mission planner and builder for Miltech Mission Hub.

Each mission: take-off, climb, transit, a racetrack orbit with one collection window per leg
(each tasked on a named target), an escalation (fighters scramble -> move to the alternate track
within 15 min), radar emitters, airspace-violation triggers along the 12 NM line, recovery.
"""
import json
import math
import os
import sys
import uuid

from .geo import Theater  # noqa: E402
from .missionhub import Mission, NM, bearing, dest, dist_nm  # noqa: E402
from .theaters import THEATERS  # noqa: E402

TAS = 400            # kt, average true airspeed at altitude
CLIMB_MIN = 35       # take-off and climb, beyond the transit time
GROUND_MIN = 20      # start, taxi
DESCENT_MIN = 35     # descent, approach, landing
TURN_MIN = 5         # per 180 deg turn at altitude
MIN_ALT = 60000
MIN_MARGIN_NM = 10   # stand-off beyond the 12 NM line (peacetime)
SENSORS = {"ASARS": "ASARS-2B radar nose", "SYERS": "SYERS-2C electro-optical nose"}


class Infeasible(Exception):
    pass


def plan(key, hours):
    t = THEATERS[key]
    A, B = t["track"]
    away = t["away"]
    A2, B2 = dest(*A, away, 10), dest(*B, away, 10)                       # second leg of the racetrack
    off = t["alt_offset_nm"]
    AA, BA = dest(*A, away, off), dest(*B, away, off)                      # alternate track
    AA2, BA2 = dest(*AA, away, 10), dest(*BA, away, 10)
    base = t["base"]["pos"]
    out_pts = [base] + [p for _, p in t["outbound"]] + [A]
    in_pts = [AA] + [p for _, p in t["inbound"]] + [base]
    transit_out = sum(dist_nm(out_pts[i], out_pts[i + 1]) for i in range(len(out_pts) - 1))
    transit_in = sum(dist_nm(in_pts[i], in_pts[i + 1]) for i in range(len(in_pts) - 1))
    leg_nm = dist_nm(A, B)
    leg_min = leg_nm / TAS * 60
    lap_min = 2 * leg_min + 2 * TURN_MIN
    fixed = GROUND_MIN + CLIMB_MIN + DESCENT_MIN + (transit_out + transit_in) / TAS * 60
    on_station = hours * 60 - fixed - off / TAS * 60 - 10    # repositioning to the alternate track
    laps = int(on_station // lap_min)
    if laps < 2:
        need = math.ceil((fixed + 2 * lap_min + 15) / 60)
        raise Infeasible(f"{t['name']}: {hours} h leaves {on_station:.0f} min on station; at least {need} h needed for two laps")
    window = int(max(5, min(15, leg_min - 3)))
    th = Theater(t["hostile"], ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2))
    checks = {
        "main track": th.margin_nm(A, B), "main return leg": th.margin_nm(A2, B2),
        "alternate track": th.margin_nm(AA, BA), "alternate return leg": th.margin_nm(AA2, BA2),
    }
    for i in range(len(out_pts) - 1):
        checks[f"outbound {i + 1}"] = th.margin_nm(out_pts[i], out_pts[i + 1])
    for i in range(len(in_pts) - 1):
        checks[f"inbound {i + 1}"] = th.margin_nm(in_pts[i], in_pts[i + 1])
    bad = {k: round(v, 1) for k, v in checks.items() if v < MIN_MARGIN_NM}
    if bad:
        raise Infeasible(f"{t['name']}: stand-off margin below {MIN_MARGIN_NM} NM: {bad}")
    from . import airspace
    legs = [(A, B), (B, B2), (B2, A2), (A2, A), (AA, BA), (BA, BA2), (BA2, AA2), (AA2, AA)] + list(zip(out_pts[:-1], out_pts[1:])) + list(zip(in_pts[:-1], in_pts[1:]))
    hit = airspace.prohibited_violation(key, legs)
    if hit:
        raise Infeasible(f"{t['name']}: route enters {hit}")
    return {
        "t": t, "key": key, "hours": hours, "A": A, "B": B, "A2": A2, "B2": B2, "AA": AA, "BA": BA, "AA2": AA2, "BA2": BA2,
        "out_pts": out_pts, "in_pts": in_pts, "leg_nm": leg_nm, "leg_min": leg_min, "lap_min": lap_min, "laps": laps,
        "window": window, "on_station": on_station, "transit_out": transit_out, "transit_in": transit_in,
        "esc_lap": max(1, min(laps - 1, math.ceil(40 / lap_min))),   # reaction expected within the first hour on station
        "theater": th, "margins": {k: round(v, 1) for k, v in checks.items()},
    }


def _strip(m, prev, prev_node, title, a, b, seconds, run_texts, gate_from_activation=True):
    """One collection leg: rectangle a->b, above MIN_ALT for `seconds` continuous."""
    brg = bearing(a, b)
    ln = dist_nm(a, b)
    c = dest(a[0], a[1], brg, ln / 2)
    m.next_group()
    o = m.objective(title, c[0], c[1])
    m.link(prev, prev_node, o, "Activate")
    r = m.obj("Rectangle Trigger", "Rectangle Trigger - " + title, c[0], c[1], {
        "Active On Start": False, "Fire Once": False, "Length": round((ln + 4) * NM), "Width": round(6 * NM), "Orientation": round(brg)})
    m.link(o, "Activated", r, "Activate")
    m.link(o, "Successful", r, "Deactivate")
    if run_texts:
        m.dialogs_on(o, "Activated", title, run_texts, c[0], c[1])
    m._altitude_timer(o, [(r, "On Enter")], [(r, "On Exit")], MIN_ALT, seconds, title, c[0], c[1])
    return o


def build(key, hours):
    p = plan(key, hours)
    t = p["t"]
    sensor = t["sensor"]
    base = t["base"]
    side = lambda a, b: "right" if (t["away"] + 180 - bearing(a, b)) % 360 < 180 else "left"  # threat lies opposite `away`
    compass = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"][round(((t["away"] + 180) % 360) / 45) % 8]

    timeline = (f"Start and taxi {GROUND_MIN} min - take-off and climb - transit {p['transit_out'] / TAS * 60:.0f} min - "
                f"on station about {p['on_station'] / 60:.1f} h ({p['laps']} racetrack laps, {2 * p['laps']} collection legs) - "
                f"return transit {p['transit_in'] / TAS * 60:.0f} min - descent and landing.")
    threats = "\n".join(f"- {th['name']}: nominal reach {th['range_nm']} NM." for th in t["threats"])
    deck = "\n".join(f"{i}. {x['name']} ({x['int']})" for i, x in enumerate(t["targets"], 1))
    fighters = t["fighters"]
    title = f"{t['name']} stand-off - {hours} h"
    m = Mission(
        title=title,
        description=(f"{hours}-hour U-2 {sensor} stand-off sortie from {base['name']} over the {t['region']}. "
                     f"{p['laps']} racetrack laps, a collection window on every leg, {t['hostile_label']} airspace never entered."),
        briefing=(
            f"SENSOR: fit the {SENSORS[sensor]} before engine start (EFB, Aircraft page) and allow for its warm-up time.\n\n"
            f"TASKING - collection deck:\n{deck}\n\n"
            f"PROFILE: {timeline}\n"
            f"Each leg is a collection strip: stay inside it above {MIN_ALT:,} ft MSL, wings level, for {p['window']} continuous minutes. "
            f"Leaving the strip or descending restarts that leg. The targets lie to the {compass} of the track.\n\n"
            f"RULES OF ENGAGEMENT (peacetime): stay in international or friendly airspace. Never cross {t['line_name']}. "
            f"An airspace violation ends the mission. The planned track keeps at least {min(p['margins'].values()):.0f} NM outside that line.\n\n"
            f"THREAT:\n{threats}\nThe track lies inside some nominal envelopes: in peacetime the protection is international airspace, not distance. "
            f"Expect {fighters['type']} reactions from {fighters['from']}. If they launch, {fighters['awacs']} will move you to the alternate track, "
            f"{t['alt_offset_nm']} NM further out.\n{t['gnss']}\n\n"
            f"FUEL AND RECOVERY: land at {base['name']} with at least 45 minutes of reserve. If the sensor or the pressure suit fails, abort and recover."),
        difficulty="Hard" if hours >= 8 else "Normal",
        month=t.get("date", (2026, 12, 15))[1], day=t.get("date", (2026, 12, 15))[2], hour=t.get("hour", 6 if sensor == "SYERS" else 7), minute=0,
    )
    sp = base["spawn"]
    m.obj("Spawn", "Spawn", sp["pos"][0], sp["pos"][1], {
        "Spawn Type": "Runway (ready to fly)" if sp["type"] == "Runway" else "Shutdown", "Orientation": sp["hdg"], "Altitude": None,
        "On Ground": True, "Speed": 0, "Aircraft Title 2020": "", "Aircraft Title 2024": "", "Aircraft Livery 2024": ""}, group=0)

    # Emitters (radar interference sources), on at start, off at the end.
    em = t["emitters"]
    rpn_on = " ".join(f"{la} (>L:U2_RDR_INTERFERENCE_{i}_LAT, Number) {lo} (>L:U2_RDR_INTERFERENCE_{i}_LON, Number) 1 (>L:U2_RDR_INTERFERENCE_{i}_ENABLED, Number)"
                      for i, (la, lo) in enumerate(em, 1)) + " 1"
    m.custom_code("Custom Code - Emitters on", rpn_on, em[0][0], em[0][1], active=True, once=True)

    # Failure end, and airspace-violation triggers along the 12 NM line near the tracks.
    bp = base["pos"]
    fail_violation = m.obj("End Mission", "End Mission - Airspace violation", bp[0], bp[1], {
        "End Mission Message": f"Airspace violation: you crossed {t['line_name']}. Mission aborted."})
    th = p["theater"]
    near = [p[k] for k in ("A", "B", "A2", "B2", "AA", "BA")] + p["out_pts"] + p["in_pts"]
    for i, (la, lo) in enumerate(th.boundary_points(near, within_nm=110, spacing_nm=5)):
        c = m.obj("Circle Trigger", f"Circle Trigger - Airspace line {i + 1}", la, lo, {"Active On Start": True, "Fire Once": True, "Radius": round(3 * NM)})
        m.link(c, "On Enter", fail_violation, "Mission Failed")

    # Departure
    prev = m.step_takeoff(bp[0], bp[1], [
        f"You are at {base['name']}. Check that the {SENSORS[sensor]} is fitted, then start, taxi and take off when ready.",
    ])
    climb_anchor = prev
    for i, (ident, pt) in enumerate(t["outbound"]):
        prev = m.step_waypoint(prev, f"Transit - {ident}", pt[0], pt[1], [f"Proceed to {ident}."] if i else
                               [f"Climb along the departure route to {ident}."], radius_nm=12)
    m.step_climb(climb_anchor, MIN_ALT, bp[0], bp[1], [f"Climb above {MIN_ALT:,} feet MSL. Collection only counts above that level."], hold_s=60)

    # Entry to the track
    entry = dest(*p["A"], (bearing(p["A"], p["B"]) + 180) % 360, 12)
    prev = m.step_waypoint(prev, "Track entry", entry[0], entry[1], [
        f"Turn onto the stand-off track, {round(bearing(p['A'], p['B'])):03d} degrees true. {t['gnss']}",
    ], radius_nm=5)
    node = "Successful"

    deck = [x for x in t["targets"] if "IMINT" in x["int"] and imint_ok(x, p, sensor)] or t["targets"]
    k = 0
    for lap in range(1, p["laps"] + 1):
        alt = lap > p["esc_lap"]
        legs = [(p["AA"], p["BA"]), (p["BA2"], p["AA2"])] if alt else [(p["A"], p["B"]), (p["B2"], p["A2"])]
        for j, (a, b) in enumerate(legs):
            name = deck[k % len(deck)]["name"]
            k += 1
            leg_title = f"Lap {lap} leg {j + 1} - {name}"
            run = [f"{sensor} looking {side(a, b)}. Collection window on {name}: hold the strip for {p['window']} minutes."]
            prev = _strip(m, prev, node, leg_title, a, b, p["window"] * 60, run)
            node = "Successful"
        if lap == p["esc_lap"]:
            # Escalation: fighters scramble; move out within 15 minutes or the mission is aborted.
            m.next_group()
            AA = p["AA"]
            esc = m.objective("Move to the alternate track", AA[0], AA[1])
            m.link(prev, node, esc, "Activate")
            ct = m.obj("Circle Trigger", "Circle Trigger - Alternate track", AA[0], AA[1], {"Active On Start": False, "Fire Once": True, "Radius": round(6 * NM)})
            tm = m.obj("Timer Trigger", "Timer Trigger - Reposition (15 min)", AA[0], AA[1], {"Active On Start": False, "Trigger Time": 900, "Show On Screen": True, "Timer Title": "Reposition"})
            m.link(esc, "Activated", ct, "Activate")
            m.link(esc, "Activated", tm, "Activate")
            m.link(ct, "On Enter", esc, "Successful")
            m.link(esc, "Successful", tm, "Deactivate")
            m.link(tm, "Time elapsed", esc, "Failed")
            fail_int = m.obj("End Mission", "End Mission - Intercepted", AA[0], AA[1], {
                "End Mission Message": "You stayed in the warning area and were intercepted. Mission aborted."})
            m.link(esc, "Failed", fail_int, "Mission Failed")
            m.dialogs_on(esc, "Activated", "Escalation", [
                f"{fighters['awacs'].capitalize()}: two {fighters['type']} airborne from {fighters['from']}, heading for your track.",
                f"Move to the alternate track, {t['alt_offset_nm']} NM further out, within 15 minutes. Keep the sensor running.",
            ], AA[0], AA[1])
            m.dialogs_on(esc, "Successful", "Escalation done", [
                "The fighters are holding off and shadowing you at a distance. Continue collection on the alternate track.",
            ], AA[0], AA[1])
            prev, node = esc, "Successful"

    # Recovery
    off = m.custom_code("Custom Code - Emitters off", " ".join(f"0 (>L:U2_RDR_INTERFERENCE_{i}_ENABLED, Number)" for i in range(1, len(em) + 1)) + " 1",
                        bp[0], bp[1], active=False, once=True)
    m.link(prev, node, off, "Activate")
    first = True
    for ident, pt in t["inbound"]:
        prev = m.step_waypoint(prev, f"Return - {ident}", pt[0], pt[1],
                               ["Collection complete. Turn for home and keep the stand-off margin until clear."] if first else [f"Proceed to {ident}."],
                               radius_nm=12)
        first = False
    m.step_land(prev, f"Recover at {base['name']}", bp[0], bp[1],
                [f"Descend and prepare for a full-stop landing at {base['name']}."],
                "Recovery complete. The take has been delivered.",
                f"{title} complete.")

    # Route for the map and the aircraft: one lap on each track.
    m.add_route_point(base["icao"], *bp)
    for ident, pt in t["outbound"]:
        m.add_route_point(ident, *pt)
    for ident, key2 in (("TRKA", "A"), ("TRKB", "B"), ("TRKB2", "B2"), ("TRKA2", "A2"), ("ALTA", "AA"), ("ALTB", "BA"), ("ALTB2", "BA2"), ("ALTA2", "AA2")):
        m.add_route_point(ident, *p[key2])
    for ident, pt in t["inbound"]:
        m.add_route_point(ident, *pt)
    m.add_route_point(base["icao"], *bp)

    m.estimated_min = hours * 60
    assert m.validate() == 0
    from . import briefing as brf
    bf = brf.build_brief(m, p)
    p["brief"] = bf
    m.briefing = brf.sim_text(m, p, bf)
    m.title = f"{bf['callsign']} - {title}"
    return m, p


IMINT_NM = {"ASARS": 110, "SYERS": 80}   # planning values; the real ranges are classified
SIGINT_NM = 250


def target_range(x, p):
    return min(dist_nm(x["pos"], p[k]) for k in ("A", "B", "B2", "A2"))


def imint_ok(x, p, sensor):
    return target_range(x, p) <= IMINT_NM[sensor]
