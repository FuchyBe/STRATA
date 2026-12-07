# SPDX-License-Identifier: GPL-3.0-or-later
"""Mission Hub (Miltech) scenario builder.

Builds mission .json files in the documented Mission Hub format: ScenarioMetadata,
ScenarioSettings, ScenarioObjects (event/action graph) and ScenarioRoutes.
Every connection is written on both ends with one shared connection GUID, as the
Mission Hub editor does.
"""
import json
import math
import uuid
from datetime import datetime, timezone

NM = 1852.0  # metres


def gid():
    return str(uuid.uuid4())


def dest(lat, lon, brg_deg, dist_nm):
    """Great-circle destination point."""
    R = 3440.065
    d = dist_nm / R
    b = math.radians(brg_deg)
    p1, l1 = math.radians(lat), math.radians(lon)
    p2 = math.asin(math.sin(p1) * math.cos(d) + math.cos(p1) * math.sin(d) * math.cos(b))
    l2 = l1 + math.atan2(math.sin(b) * math.sin(d) * math.cos(p1), math.cos(d) - math.sin(p1) * math.sin(p2))
    return math.degrees(p2), (math.degrees(l2) + 540) % 360 - 180


def dist_nm(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dl = math.radians(b[1] - a[1])
    c = math.sin(p1) * math.sin(p2) + math.cos(p1) * math.cos(p2) * math.cos(dl)
    return math.degrees(math.acos(max(-1, min(1, c)))) * 60


def bearing(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dl = math.radians(b[1] - a[1])
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


class Mission:
    def __init__(self, title, description, briefing, difficulty="Normal", year=2026, month=12, day=15, hour=6, minute=0):
        self.title, self.description, self.briefing = title, description, briefing
        self.difficulty = difficulty
        self.date = (year, month, day, hour, minute)
        self.objects = []
        self.route = []
        self.group = 0
        self.estimated_min = 120

    # -- low level -------------------------------------------------------------
    def obj(self, defn, name, lat, lon, attrs, group=None):
        o = {
            "objectName": name, "latitude": lat, "longitude": lon,
            "definitionName": defn, "instanceGuid": gid(),
            "groupIndex": self.group if group is None else group,
            "attributeMap": attrs, "inputMap": {}, "outputMap": {},
        }
        self.objects.append(o)
        return o

    def link(self, src, out_node, dst, in_node):
        c = gid()
        src["outputMap"].setdefault(out_node, []).append({"objectGuid": dst["instanceGuid"], "nodeName": in_node, "connectionGuid": c})
        dst["inputMap"].setdefault(in_node, []).append({"objectGuid": src["instanceGuid"], "nodeName": out_node, "connectionGuid": c})

    def next_group(self):
        self.group += 1
        return self.group

    # -- building blocks ---------------------------------------------------------
    def spawn(self, lat, lon, heading):
        self.obj("Spawn", "Spawn", lat, lon, {
            "Spawn Type": "Shutdown", "Orientation": heading, "Altitude": None, "On Ground": True,
            "Speed": 0, "Aircraft Title 2020": "", "Aircraft Title 2024": "", "Aircraft Livery 2024": ""}, group=0)

    def objective(self, title, lat, lon, active=False, direction=True):
        return self.obj("Objective", "Objective - " + title, lat, lon, {
            "Active On Start": active, "Objective Title": title, "Objective Icon": "Objective", "Show Direction": direction})

    def dialog(self, label, text, lat, lon):
        return self.obj("Custom Dialog", "Custom Dialog - " + label, lat, lon, {"Dialog Text": text, "Dialog Sound File": ""})

    def dialogs_on(self, src, node, label, texts, lat, lon):
        """Chain dialogs: the first plays on src.node, each next one when the previous finishes."""
        prev = None
        for i, t in enumerate(texts):
            d = self.dialog(f"{label} {i + 1}", t, lat, lon)
            if prev is None:
                self.link(src, node, d, "Play Dialog")
            else:
                self.link(prev, "Dialog Finished", d, "Play Dialog")
            prev = d
        return prev

    def custom_code(self, name, rpn, lat, lon, active=False, once=True):
        return self.obj("Custom Code", name, lat, lon, {"Active On Start": active, "Fire Once": once, "RPN Code": rpn})

    # -- steps -----------------------------------------------------------------------
    def step_takeoff(self, lat, lon, texts):
        self.next_group()
        o = self.objective("Take off", lat, lon, active=True)
        t = self.obj("Takeoff Trigger", "Takeoff Trigger - Takeoff", lat, lon, {"Active On Start": False, "Fire Once": True, "Radius": 4116})
        self.link(o, "Activated", t, "Activate")
        self.link(t, "Takeoff", o, "Successful")
        self.dialogs_on(o, "Activated", "Takeoff", texts, lat, lon)
        return o

    def step_waypoint(self, prev, title, lat, lon, texts, radius_nm=16, then_texts=None):
        self.next_group()
        o = self.objective(title, lat, lon)
        c = self.obj("Circle Trigger", "Circle Trigger - " + title, lat, lon, {"Active On Start": False, "Fire Once": True, "Radius": round(radius_nm * NM)})
        self.link(prev, "Successful", o, "Activate")
        self.link(prev, "Successful", c, "Activate")
        self.link(c, "On Enter", o, "Successful")
        self.dialogs_on(o, "Activated", title, texts, lat, lon)
        if then_texts:
            self.dialogs_on(o, "Successful", title + " done", then_texts, lat, lon)
        return o

    def _altitude_timer(self, owner_obj, gate_on, gate_off, alt_ft, seconds, timer_title, lat, lon):
        """Property trigger (altitude) + timer: the timer runs only while above alt_ft and gated on."""
        p = self.obj("Property Trigger", "Property Trigger - Altitude", lat, lon, {
            "Active On Start": False, "Fire Once": False, "Property Type": "Altitude", "Trigger Value": alt_ft,
            "Minimum Duration": 0, "Duration Must Be Continuous": False})
        tm = self.obj("Timer Trigger", "Timer Trigger - " + timer_title, lat, lon, {
            "Active On Start": False, "Trigger Time": seconds, "Show On Screen": True, "Timer Title": timer_title})
        for src, node in gate_on:
            self.link(src, node, p, "Activate")
        for src, node in gate_off:
            self.link(src, node, tm, "Deactivate")
            self.link(src, node, tm, "Reset time")
            self.link(src, node, p, "Deactivate")
        self.link(p, "Higher", tm, "Activate")
        for node in ("Equals", "Lower"):
            self.link(p, node, tm, "Deactivate")
            self.link(p, node, tm, "Reset time")
        self.link(tm, "Time elapsed", owner_obj, "Successful")
        self.link(owner_obj, "Successful", tm, "Deactivate")
        self.link(owner_obj, "Successful", tm, "Reset time")
        self.link(owner_obj, "Successful", p, "Deactivate")
        return p, tm

    def step_climb(self, prev, alt_ft, lat, lon, texts, hold_s=30):
        """Parallel objective: be above alt_ft for hold_s seconds. Does not block the route."""
        self.next_group()
        o = self.objective(f"Climb above {alt_ft:,} ft MSL", lat, lon, direction=False)
        self.link(prev, "Successful", o, "Activate")
        self.dialogs_on(o, "Activated", f"Climb {alt_ft}", texts, lat, lon)
        self._altitude_timer(o, [(prev, "Successful")], [], alt_ft, hold_s, f"Above {alt_ft:,} ft", lat, lon)
        return o

    def step_collect(self, prev, title, a, b, width_nm, alt_ft, seconds, setup_texts, run_texts, done_texts, setup_nm=20):
        """Collection strip from point a to point b (lat, lon). Setup circle before a, then
        the strip: above alt_ft inside the rectangle for `seconds` continuous seconds."""
        brg = bearing(a, b)
        length_nm = dist_nm(a, b)
        center = dest(a[0], a[1], brg, length_nm / 2)
        setup = dest(a[0], a[1], (brg + 180) % 360, setup_nm)
        # set-up
        self.next_group()
        so = self.objective("Set up - " + title, setup[0], setup[1])
        sc = self.obj("Circle Trigger", "Circle Trigger - Set up - " + title, setup[0], setup[1], {"Active On Start": False, "Fire Once": True, "Radius": round(4 * NM)})
        self.link(prev, "Successful", so, "Activate")
        self.link(prev, "Successful", sc, "Activate")
        self.link(sc, "On Enter", so, "Successful")
        self.dialogs_on(so, "Activated", "Set up - " + title, setup_texts, setup[0], setup[1])
        # strip
        self.next_group()
        o = self.objective(title, center[0], center[1])
        self.link(so, "Successful", o, "Activate")
        r = self.obj("Rectangle Trigger", "Rectangle Trigger - " + title, center[0], center[1], {
            "Active On Start": False, "Fire Once": False, "Length": round(length_nm * NM), "Width": round(width_nm * NM), "Orientation": round(brg)})
        self.link(sc, "On Enter", r, "Activate")
        self.link(o, "Successful", r, "Deactivate")
        self.dialogs_on(o, "Activated", title, run_texts, center[0], center[1])
        self._altitude_timer(o, [(r, "On Enter")], [(r, "On Exit")], alt_ft, seconds, f"{title} - collection", center[0], center[1])
        if done_texts:
            self.dialogs_on(o, "Successful", title + " done", done_texts, b[0], b[1])
        return o, brg, length_nm

    def step_land(self, prev, title, lat, lon, texts, end_text, end_message):
        self.next_group()
        o = self.objective(title, lat, lon)
        self.link(prev, "Successful", o, "Activate")
        lt = self.obj("Landing Trigger", "Landing Trigger - " + title, lat, lon, {"Active On Start": False, "Fire Once": True, "Radius": 4116})
        tm = self.obj("Timer Trigger", "Timer Trigger - " + title + " (15 s)", lat, lon, {"Active On Start": False, "Trigger Time": 15, "Show On Screen": True, "Timer Title": title + " (15 s)"})
        self.link(o, "Activated", lt, "Activate")
        self.link(lt, "Landing", tm, "Activate")
        self.link(tm, "Time elapsed", o, "Successful")
        self.dialogs_on(o, "Activated", title, texts, lat, lon)
        last = self.dialogs_on(o, "Successful", title + " done", [end_text], lat, lon)
        e = self.obj("End Mission", "End Mission - Mission Successful", lat, lon, {"End Mission Message": end_message})
        self.link(last, "Dialog Finished", e, "Mission Successful")
        return o

    # -- route and output --------------------------------------------------------
    def add_route_point(self, ident, lat, lon):
        self.route.append({"nameID": ident, "latitude": round(lat, 6), "longitude": round(lon, 6), "type": "U", "altitude": 0})

    def to_json(self):
        y, mo, d, h, mi = self.date
        hrs, mins = divmod(self.estimated_min, 60)
        return {
            "ScenarioMetadata": {
                "estimatedDurationDisplay": f"{hrs} h {mins:02d} min", "scenarioGUID": gid(), "version": "1.0.0",
                "createdAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")},
            "ScenarioSettings": [
                {"definitionName": "Scenario Details", "attributeMap": {"Title": self.title, "Description": self.description, "Author": getattr(self, "author", "STRATA"), "Mission Type": "custom", "Allowed Aircraft Type": "All"}},
                {"definitionName": "Briefing", "attributeMap": {"Difficulty": self.difficulty, "Estimated Duration": self.estimated_min, "Briefing Text": self.briefing}},
                {"definitionName": "Date and Time", "attributeMap": {"Live Date and Time": False, "Year": y, "Month": mo, "Day": d, "Hours": h, "Minutes": mi}},
                {"definitionName": "Environment", "attributeMap": {"Weather Preset": "Live Weather", "Multiplayer": False, "Online traffic": False, "AI traffic": False, "Airport traffic": True, "Road traffic": True, "Boat traffic": True}},
                {"definitionName": "Advanced", "attributeMap": {"Additional Script File": "", "Assistance Preset": "Keep Current", "Custom Weather Preset": "", "Dialog Package Name": ""}},
            ],
            "ScenarioObjects": self.objects,
            "ScenarioRoutes": [{"route-1": self.route}],
        }

    def validate(self):
        """Every connection must exist on both ends with the same GUID."""
        G = {o["instanceGuid"]: o for o in self.objects}
        errors = 0
        for o in self.objects:
            for node, conns in o["outputMap"].items():
                for c in conns:
                    t = G[c["objectGuid"]]
                    back = [x for x in t["inputMap"].get(c["nodeName"], []) if x["connectionGuid"] == c["connectionGuid"] and x["objectGuid"] == o["instanceGuid"] and x["nodeName"] == node]
                    errors += 0 if back else 1
        return errors
