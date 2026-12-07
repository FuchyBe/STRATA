# SPDX-License-Identifier: GPL-3.0-or-later
"""Full mission briefing: content model (build_brief) + PDF (write_pdf) + condensed in-sim text (sim_text)."""
import os
from datetime import datetime, timedelta, timezone

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from . import airspace as asp

KOFI = "https://ko-fi.com/fabianfuchs"
DISCORD = "https://discord.gg/DM8kzF3gJE"
SUPPORT_EN = (f"Support the project (Ko-fi): {KOFI}", f"Join the Discord (support, bugs, ideas): {DISCORD}")
from reportlab.platypus import Image as RLImage, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import briefcalc as bc
from ..paths import FONT, FONT_BOLD
from .briefdata import BRIEF, CODEWORDS
from .missionhub import bearing, dist_nm

pdfmetrics.registerFont(TTFont("DV", FONT))
pdfmetrics.registerFont(TTFont("DVB", FONT_BOLD))

TAS, GROUND_MIN, CLIMB_MIN, DESCENT_MIN, MIN_ALT = 400, 20, 35, 35, 60000
DEFAULT_DAY = (2026, 12, 15)
SENSOR_TXT = {"ASARS": "ASARS-2B synthetic aperture radar nose (SAR imagery, ground moving target indication)",
              "SYERS": "SYERS-2C multispectral electro-optical nose (long-range oblique imagery, daylight)"}


def _ll(p):
    la, lo = p
    return f"{abs(la):05.2f}{'N' if la >= 0 else 'S'} {abs(lo):06.2f}{'E' if lo >= 0 else 'W'}"


def _eei(name, sensor):
    n = name.lower()
    if "naval" in n or "submarine" in n or "port" in n or "anchorage" in n or "fleet" in n:
        e = "Count and type of surface combatants and submarines alongside or at anchor; vessels absent since last coverage; activity at piers and dry docks."
    elif "air base" in n or "airfield" in n or "air base area" in n:
        e = "Aircraft on aprons and at shelters by type; deployed detachments; runway and fuel-farm activity."
    elif "radar" in n or "sam" in n:
        e = "Radar and launcher positions occupied or vacated; new construction."
    elif "island" in n or "reef" in n or "outpost" in n or "garrison" in n:
        e = "Construction progress, deployed launchers and radars, vessels and aircraft at the outpost."
    elif "terminal" in n:
        e = "Tanker traffic at the terminal, storage activity, security posture."
    else:
        e = "Order of battle and changes since last coverage: vehicles, artillery, field fortifications, logistics movements."
    if sensor == "ASARS":
        e += " Use wide-area search, then spot mode on changes; GMTI on road and rail lines."
    return e


def build_brief(m, p):
    t, k, h = p["t"], p["key"], p["hours"]
    B = BRIEF[k]
    DAY = tuple(p["t"].get("date", DEFAULT_DAY))
    ids = bc.mission_ids(k, h, t["name"])
    r = ids["seed"]
    cw = r.sample(CODEWORDS, 5)
    callsign = f"{B['callsign']} {ids['number']}"
    tz = timedelta(hours=B["tz"])
    hour = m.date[3]
    start_l = datetime(*DAY, hour, m.date[4], tzinfo=timezone(tz))
    start_z = start_l.astimezone(timezone.utc)
    takeoff = start_z + timedelta(minutes=GROUND_MIN)
    on_sta = takeoff + timedelta(minutes=CLIMB_MIN + p["transit_out"] / TAS * 60)
    land = start_z + timedelta(hours=h)
    off_sta = land - timedelta(minutes=DESCENT_MIN + p["transit_in"] / TAS * 60)
    esc = on_sta + timedelta(minutes=p["esc_lap"] * p["lap_min"])
    track_mid = ((p["A"][0] + p["B"][0]) / 2, (p["A"][1] + p["B"][1]) / 2)
    rise, sett = bc.sunrise_sunset(*track_mid, datetime(*DAY, tzinfo=timezone.utc))
    moon, _ = bc.moon_illumination(on_sta)
    el_on, el_off = bc.sun(*track_mid, on_sta), bc.sun(*track_mid, off_sta)
    fmt = lambda dt: f"{dt.strftime('%H%M')}Z / {(dt + tz).strftime('%H%M')}L"

    # threat reaction planning
    fighters = []
    for f in B["fighters"]:
        rx = bc.reaction(f, [p["A"], p["B"]])
        fighters.append({**f, **rx})
    # countries overflown and clearances
    route = p["out_pts"] + [p["A"], p["B"], p["B2"], p["A2"], p["AA"], p["BA"]] + p["in_pts"]
    hostile = set(t["hostile"])
    crossed = [(n, iso) for n, iso in bc.overflown(route) if n not in hostile]
    validity = f"{(start_z - timedelta(hours=2)).strftime('%d%H%MZ')} to {(land + timedelta(hours=3)).strftime('%d%H%MZ %b %Y').upper()}"
    clearances = []
    for n, iso in crossed:
        kind = "Host nation (stationing agreement)" if (n in B["host"] or "Sovereign Base" in n) else "Overflight, state aircraft"
        ref = f"DIPCLR {iso if iso != '-99' else 'SBA'}-26-{r.randint(1000, 9999)}"
        clearances.append((n, kind, ref, validity))
    divert_countries = [c for c in B["friendly_iso"]]
    iso_name = {i: n for n, i, _, _ in bc._countries()}
    for iso in B["friendly_iso"]:
        names = {n for n, i in crossed if i == iso}
        if not names:
            clearances.append((iso_name.get(iso, iso), "Diversion only (standby clearance)", f"DIPCLR {iso}-26-{r.randint(1000, 9999)}", validity))
    # diversion airfields per phase
    base_icao = t["base"]["icao"]
    phases = [("Departure / climb", p["out_pts"][1] if len(p["out_pts"]) > 2 else p["out_pts"][0]),
              ("Transit", p["out_pts"][-2] if len(p["out_pts"]) > 2 else p["out_pts"][-1]),
              ("On station", track_mid), ("Return", p["in_pts"][len(p["in_pts"]) // 2])]
    diverts = []
    seen = set()
    for ph, pt in phases:
        for d in bc.diverts(pt, divert_countries, 3, exclude=(base_icao,)):
            if (ph, d["icao"]) in seen:
                continue
            seen.add((ph, d["icao"]))
            diverts.append((ph, d))
    margin = min(p["margins"].values())
    side_dir = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"][round(((t["away"] + 180) % 360) / 45) % 8]

    return {
        "day": DAY, "callsign": callsign, "mission_no": f"U2-{k.upper()}-{DAY[1]:02d}{DAY[2]:02d}-{ids['number']:02d}",
        "B": B, "ids": ids, "cw": {"abort": cw[0], "rtb": cw[1], "move": cw[2], "sensor_safe": cw[3], "threat": cw[4]},
        "times": {"start": start_z, "takeoff": takeoff, "on": on_sta, "off": off_sta, "land": land, "esc": esc},
        "fmt": fmt, "tz": B["tz"], "rise": rise, "set": sett, "moon": moon, "el_on": el_on, "el_off": el_off,
        "fighters": fighters, "clearances": clearances, "diverts": diverts, "margin": margin, "side_dir": side_dir,
        "track_mid": track_mid, "route": route,
        "notams": asp.notams(k, p, DAY, callsign, ids["number"] * 7 + h),
        "firs": asp.firs_crossed(p["out_pts"] + [p["A"], p["B"], p["AA"], p["BA"]] + p["in_pts"], k),
        "firs_track": asp.firs_crossed([p["A"], p["B"], p["B2"], p["A2"], p["AA"], p["BA"]], k),
    }


# ---------------------------------------------------------------- PDF
ST = {
    "h0": ParagraphStyle("h0", fontName="DVB", fontSize=18, leading=22, spaceAfter=2),
    "h1": ParagraphStyle("h1", fontName="DVB", fontSize=12, leading=15, spaceBefore=9, spaceAfter=4, textColor=colors.HexColor("#1a3d6b")),
    "h2": ParagraphStyle("h2", fontName="DVB", fontSize=9.5, leading=12, spaceBefore=6, spaceAfter=2),
    "p": ParagraphStyle("p", fontName="DV", fontSize=8.6, leading=11.2),
    "small": ParagraphStyle("s", fontName="DV", fontSize=7.4, leading=9.2, textColor=colors.HexColor("#555555")),
    "cell": ParagraphStyle("c", fontName="DV", fontSize=7.6, leading=9.4),
    "cellb": ParagraphStyle("cb", fontName="DVB", fontSize=7.6, leading=9.4),
    "banner": ParagraphStyle("b", fontName="DVB", fontSize=8, leading=10, alignment=TA_CENTER, textColor=colors.white),
}


def _tbl(rows, widths, head=True):
    data = [[Paragraph(str(c), ST["cellb"] if (head and i == 0) else ST["cell"]) for c in row] for i, row in enumerate(rows)]
    tb = Table(data, colWidths=[w * mm for w in widths], repeatRows=1 if head else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9aa3ad")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
    if head:
        style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dfe6ee")))
    tb.setStyle(TableStyle(style))
    return tb


def _kv(rows):
    return _tbl([[a, b] for a, b in rows], [42, 138], head=False)


def write_pdf(m, p, bf, path):
    t, B, f = p["t"], bf["B"], bf["fmt"]
    T = bf["times"]
    P = lambda s: Paragraph(s, ST["p"])
    story = []

    def banner(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(colors.HexColor("#2f6b3a"))
        canvas.rect(0, A4[1] - 9 * mm, A4[0], 9 * mm, fill=1, stroke=0)
        canvas.rect(0, 0, A4[0], 8 * mm, fill=1, stroke=0)
        canvas.setFillColor(colors.white)
        canvas.setFont("DVB", 8)
        canvas.drawCentredString(A4[0] / 2, A4[1] - 6 * mm, "EXERCISE - SIMULATION ONLY - NOTIONAL DATA - NOT FOR REAL-WORLD USE")
        canvas.setFont("DV", 7)
        canvas.drawString(12 * mm, 3 * mm, f"{bf['mission_no']}  |  {bf['callsign']}  |  STRATA U-2 for Mission Hub")
        canvas.drawRightString(A4[0] - 12 * mm, 3 * mm, f"ko-fi.com/fabianfuchs  |  discord.gg/DM8kzF3gJE  |  Page {doc.page}")
        canvas.restoreState()

    sensor = t["sensor"]
    story += [Paragraph("MISSION BRIEFING", ST["h0"]),
              Paragraph(f"{t['name']} - {p['hours']} h stand-off reconnaissance", ST["h2"]),
              Spacer(1, 3),
              _kv([("Mission number", bf["mission_no"]), ("Callsign", f"<b>{bf['callsign']}</b> (single ship)"),
                   ("Date", f"{datetime(*bf['day']).strftime('%d %b %Y')}  -  times in Z (UTC) and L (local, UTC{B['tz']:+d})"),
                   ("Aircraft / sensor", f"U-2S - {SENSOR_TXT[sensor]}"),
                   ("Base", f"{t['base']['name']} ({t['base']['icao']}), {B['host']}"),
                   ("Planned duration", f"{p['hours']} h 00 min block time, take-off {f(T['takeoff'])}, landing {f(T['land'])}"),
                   ("Time on station", f"{f(T['on'])} to {f(T['off'])} (latest off-station time)")])]

    # 1 SITUATION
    story += [Paragraph("1. SITUATION", ST["h1"]), Paragraph("1.1 General", ST["h2"]), P(B["situation"]),
              Paragraph("1.2 Threat assessment - who, where, what, when, how", ST["h2"])]
    rows = [["Element", "Who", "Where", "What", "When / how"]]
    for fi in bf["fighters"]:
        rows.append(["Fighters", f"<b>{fi['unit']}</b> - {fi['type']}", f"{fi['base']} ({_ll(fi['pos'])}), {fi['dist']:.0f} NM from the track",
                     f"Quick reaction alert, about {fi['qra']} min to launch", B["how"] if fi is bf["fighters"][0] else "Second alert base; same tactics."])
    for th in t["threats"]:
        rows.append(["SAM", th["name"], _ll(th["pos"]), f"Nominal reach {th['range_nm']} NM", B["when"] if th is t["threats"][0] else "Radars active at all times."])
    rows.append(["Electronic warfare", "Ground jammers", "See theater", "GNSS / radar jamming", B["ew"]])
    rows.append(["Maritime", "Naval and coastal forces", "Coastal waters", B["maritime"], "No threat to an aircraft above 60,000 ft; ship-borne SAMs only if the track is approached. Collection targets."])
    story += [_tbl(rows, [22, 30, 42, 38, 48]), Spacer(1, 3), P(B["sam"]),
              Paragraph("Overall assessment: in peacetime the protection of the mission is international airspace, not distance. "
                        "The most likely reaction is identification and shadowing by fighters; the most dangerous is an unsafe intercept or a SAM engagement "
                        f"if the {t['line_name'].replace('the ', '', 1)} is approached.", ST["p"])]

    story += [Paragraph("1.3 Threat reaction times (planning values)", ST["h2"])]
    rows = [["Unit / base", "Aircraft", "Alert to launch", "Transit to track", "Earliest intercept after alert", "Dist. to track"]]
    for fi in bf["fighters"]:
        rows.append([f"{fi['unit'].split(' (')[0]}, {fi['base']}", fi["type"], f"{fi['qra']} min", f"{fi['transit']:.0f} min at {fi['kt']} kt", f"<b>{fi['total']:.0f} min</b>", f"{fi['dist']:.0f} NM"])
    story += [_tbl(rows, [36, 26, 22, 30, 38, 28]),
              Paragraph("Computed from the distance to the track and a typical alert posture; not intelligence reporting. "
                        "The alert is assumed when you enter radar coverage at the start of the track. The in-game escalation gives you 15 minutes to reach the alternate track.", ST["small"])]

    story += [Paragraph("1.4 Friendly forces", ST["h2"]),
              _kv([("Air surveillance / control", B["awacs"]), ("Search and rescue", B["sar"]),
                   ("Air traffic services", ", ".join(B["firs"])), ("Allied airspace", B["allied_overflight"])])]

    story += [Paragraph("1.5 Weather and ephemeris", ST["h2"]),
              _kv([("Weather", "Live weather in the simulator - check the departure, station and diversion forecasts before step. Watch for icing in the climb and turbulence near the tropopause."),
                   ("Sun at the track", (f"Sunrise {f(bf['rise'])}, sunset {f(bf['set'])}" if bf["rise"] and bf["set"] else "Polar night - no sunrise") +
                    f". Sun elevation {bf['el_on']:.0f} deg at on-station, {bf['el_off']:.0f} deg at off-station."),
                   ("Moon", f"{bf['moon']}% illuminated."),
                   ("Sensor note", "SYERS needs daylight and a clear line of sight: plan collection between sunrise and sunset." if sensor == "SYERS"
                    else "ASARS is unaffected by darkness and cloud.")])]

    # 2 MISSION
    story += [Paragraph("2. MISSION", ST["h1"]),
              P(f"<b>{bf['callsign']}</b> conducts high-altitude stand-off {sensor} collection over the {t['region']} from {f(T['on'])} to {f(T['off'])}, "
                f"remaining in international or friendly airspace, in order to update the order of battle and detect changes in the areas below."),
              Paragraph("2.1 Collection deck and essential elements of information", ST["h2"])]
    from .planner import IMINT_NM, SIGINT_NM, target_range
    rows = [["Pri", "Target", "Position", "Range", "Discipline", "Essential elements of information"]]
    for i, x in enumerate(t["targets"], 1):
        d = target_range(x, p)
        disc = []
        if "IMINT" in x["int"]:
            disc.append(f"IMINT ({'ASARS-2' if sensor == 'ASARS' else 'SYERS-2'})" if d <= IMINT_NM[sensor] else "IMINT out of range")
        if "SIGINT" in x["int"] or d > IMINT_NM[sensor]:
            disc.append("SIGINT (ASIP)")
        rows.append([str(i), x["name"], _ll(x["pos"]), f"{d:.0f} NM", "<br/>".join(disc), x["eei"]])
    story += [_tbl(rows, [8, 38, 22, 13, 24, 75]),
              Paragraph(f"Planning ranges (the real ones are classified): {'ASARS-2' if sensor == 'ASARS' else 'SYERS-2'} imagery up to about {IMINT_NM[sensor]} NM "
                        f"from the track; SIGINT (ASIP) line of sight up to about {SIGINT_NM} NM at 70,000 ft. The ASIP signals payload runs during the whole "
                        "time on station; the collection windows in the simulator are the imagery passes. Coastal anti-ship missile systems are collection targets, "
                        "not threats to the aircraft.", ST["small"])]

    import tempfile

    from . import maps as images2
    mp = os.path.join(tempfile.mkdtemp(), "map.jpg")
    images2.big_map(p, mp)
    story += [KeepTogether([Paragraph("2.2 Mission map", ST["h2"]), RLImage(mp, width=180 * mm, height=180 * mm * 1500 / 1900),
              Paragraph("Targets are numbered as in the collection deck. Airspace and NOTAM areas are shown at simulation accuracy; "
                        "FIR boundaries are approximate.", ST["small"])])]

    # 3 EXECUTION
    story += [Paragraph("3. EXECUTION", ST["h1"]), Paragraph("3.1 Timeline", ST["h2"])]
    s = T["start"]
    tl = [("Mission brief", s - timedelta(minutes=150)), ("Physiological check, suit-up", s - timedelta(minutes=90)),
          ("Pre-breathing 100% oxygen (60 min minimum)", s - timedelta(minutes=80)), ("Step to the aircraft", s - timedelta(minutes=20)),
          ("Engine start (mission start in the simulator)", s), ("Take-off", T["takeoff"]),
          ("Top of climb above 60,000 ft (approx.)", T["takeoff"] + timedelta(minutes=CLIMB_MIN)), ("On station - track entry", T["on"]),
          ("Expected fighter reaction / move to alternate track", T["esc"]), ("Latest off-station time (bingo)", T["off"]),
          ("Landing", T["land"]), ("Debrief and sensor data hand-off", T["land"] + timedelta(minutes=45))]
    story += [_tbl([["Event", "Time"]] + [[e, f(x)] for e, x in tl], [120, 60])]

    story += [Paragraph("3.2 Route", ST["h2"])]
    pts = [(t["base"]["icao"], t["base"]["pos"], "Departure")] + [(i, q, "Transit, climb above 60,000 ft") for i, q in t["outbound"]] + \
          [("TRKA", p["A"], "Track start"), ("TRKB", p["B"], "Track end"), ("TRKB2", p["B2"], "Racetrack return leg"), ("TRKA2", p["A2"], "Racetrack return leg"),
           ("ALTA", p["AA"], "Alternate track"), ("ALTB", p["BA"], "Alternate track")] + [(i, q, "Return") for i, q in t["inbound"]] + [(t["base"]["icao"], t["base"]["pos"], "Recovery")]
    rows = [["Point", "Position", "Leg", "Course", "Remarks"]]
    for i, (ident, q, rem) in enumerate(pts):
        if i == 0:
            rows.append([ident, _ll(q), "-", "-", rem])
        else:
            prev = pts[i - 1][1]
            rows.append([ident, _ll(q), f"{dist_nm(prev, q):.0f} NM", f"{bearing(prev, q):03.0f} T", rem])
    story += [_tbl(rows, [18, 34, 18, 18, 92])]

    story += [Paragraph("3.3 Collection plan", ST["h2"]),
              P(f"Racetrack of two {p['leg_nm']:.0f} NM legs, 10 NM apart, flown {p['laps']} times ({2 * p['laps']} collection legs). "
                f"Each leg is a strip 6 NM wide: inside it, above {MIN_ALT:,} ft MSL and wings level for <b>{p['window']} continuous minutes</b>. "
                f"The targets lie to the {bf['side_dir']}; the sensor looks across the track toward them. After the fighter reaction, "
                f"continue the laps on the alternate track, {t['alt_offset_nm']} NM further out. Legs are tasked in the order of the collection deck, cycling.")]

    story += [Paragraph("3.4 Rules of engagement and airspace", ST["h2"]),
              _kv([("Posture", "Peacetime. Unarmed reconnaissance; self-protection by manoeuvre and stand-off only."),
                   ("Limit", f"Never cross {t['line_name']}. Planned minimum margin beyond that line: <b>{bf['margin']:.0f} NM</b>. Crossing it ends the mission."),
                   ("International airspace", "Over international waters the flight operates under the due regard provision for state aircraft, with its own separation and surveillance by the controlling agency."),
                   ("Radio challenges", "Do not enter into discussion. If a reply is directed: \"This is a United States military aircraft operating in international airspace, conducting lawful activities.\""),
                   ("Intercepts", "Maintain heading, altitude and speed; no abrupt manoeuvre. Report to the controller. If the intercept becomes unsafe, call the abort codeword and leave the area away from the threat.")])]

    track_firs = ", ".join(f"{i} {n}" for i, n in bf["firs_track"] if i != "----")
    hostile_fir = [i for i, _ in bf["firs_track"] if i in asp.HOSTILE_FIR]
    rows = [["FIR crossed (in route order)", "Status for this flight"]]
    for i, n in bf["firs"]:
        if i == "----":
            continue
        st = ("Over international waters: due regard, no ATC service requested" if i in asp.HOSTILE_FIR
              else "Flight plan filed (STS/STATE), operational air traffic under military control")
        rows.append([f"{i} - {n}", st])
    special = []
    for a in asp.PROHIBITED.get(p["key"], []):
        special.append((a["name"], "Prohibited area: do not enter. The route keeps south of its southern limit."))
    for a in asp.ADIZ.get(p["key"], []):
        special.append((a["name"], a["rule"] + " The track lies inside the zone: expect identification requests and intercepts."))
    story += [Paragraph("3.5 Airspace", ST["h2"]),
              P(f"On station the U-2 flies between FL600 and FL700, above all civil traffic. The track lies in: <b>{track_firs}</b>"
                + (f". Over international waters inside the {', '.join(hostile_fir)} FIR, the flight operates under due regard: no clearance is requested from that state." if hostile_fir else ".")
                + " Controlled airspace normally ends at FL660 (check each AIP); above it the flight stays on the mission frequency with the controlling agency. "
                "Climb and descent cross civil traffic: the flight plan carries STS/STATE and RMK/ALTRV."),
              _tbl(rows, [70, 110])]
    if special:
        story += [Spacer(1, 3), _kv(special)]
    rows = [["NOTAM", "FIR", "Type", "Area", "Levels", "Validity (UTC)", "Text", "Effect on the mission"]]
    for n in bf["notams"]:
        rows.append([n["id"], n["fir"], n["kind"], n["where"], f"{n['lower']} - {n['upper']}", f"{n['b']} - {n['c']}", n["text"],
                     f"<b>{n['rel']}</b>"])
    story += [Paragraph("3.6 NOTAMs (notional, for simulation)", ST["h2"]),
              _tbl(rows, [17, 11, 16, 24, 17, 22, 50, 23]),
              Paragraph("Modelled on recurring real NOTAM types (GNSS interference, firing areas, conflict-zone advisories); not real NOTAMs. "
                        "Danger areas are drawn on the mission map. Keep at least 5 NM from an active danger area.", ST["small"])]

    story += [Paragraph("3.7 Diplomatic clearances", ST["h2"])]
    rows = [["Country", "Type", "Reference (fictitious)", "Validity"]] + [list(c) for c in bf["clearances"]]
    story += [_tbl(rows, [36, 48, 40, 56]),
              Paragraph("Generated from the countries actually crossed by the route (Natural Earth borders). Sea legs outside territorial waters need no clearance.", ST["small"])]

    story += [Paragraph("3.8 Contingencies - reactions in case of", ST["h2"])]
    cw = bf["cw"]
    rows = [["Event", "Indications", "Immediate action", "Then"],
            ["Fighters launched", f"Controller call \"{cw['threat']}\" with bearing and range", f"Acknowledge. Move to the alternate track within 15 min (codeword {cw['move']}).", "Continue collection on the alternate track; report every change."],
            ["Fighters inside 40 NM and closing", "Controller call or visual", "Turn away from the threat, keep altitude and speed.", "Resume the track only when cleared by the controller."],
            ["Unsafe intercept", "Close pass, wake turbulence, fuel dumping, flares", f"Call {cw['abort']}. Sensor safe ({cw['sensor_safe']}). Leave the area away from the threat.", "Return to base or divert; record times and details for the report."],
            ["SAM radar lock-on", "RWR / Senior Spear warning", "Report. Check the margin to the 12 NM line; move out 10 NM.", f"If tracking persists: {cw['rtb']} (return to base)."],
            ["GNSS jamming or spoofing", "GPS loss, position jumps, EGI/INS disagreement", "Navigate on the INS; cross-check with radar fixes. Add 5 NM to the stand-off margin.", "Report the area and time of the interference."],
            ["Radio challenge on guard", "Call from a foreign station", "Do not change course. Reply only if directed (see 3.4).", "Log the time, frequency and content."],
            ["Lost communications", "No contact with the controller for 10 min", f"Squawk 7600. Complete the current leg, then fly the planned profile; off station at {f(T['off'])}.", "Recover at base at the planned time; divert if the weather requires."],
            ["Cabin pressure loss", "Suit inflation, cabin altitude warning", "Suit protects you: descend immediately, away from the threat, squawk 7700.", "Nearest suitable diversion airfield (3.7)."],
            ["Engine flameout", "Engine parameters, loss of thrust", "Turn toward friendly territory, glide, relight per checklist when below the relight altitude. Squawk 7700.", "Land at the nearest suitable airfield."],
            ["Electrical / sensor failure", "Cautions, sensor fault", "Sensor failure: report, RTB unless retasked. Generator failure: shed loads, RTB.", "Divert if the failure affects navigation or communications."],
            ["Physiological problem", "Hypoxia, fatigue, cramps, dehydration", "100% oxygen, check the suit connections, hydrate, eat.", "Abort if symptoms persist."],
            ["Weather at base below minima", "Forecast or ATIS", "Hold above if fuel allows.", "Divert to the first suitable airfield in 3.7."],
            ["Ejection", "-", "Squawk 7700, mayday on guard if possible.", f"SAR: {B['sar']}."]]
    story += [_tbl(rows, [32, 36, 62, 50])]

    story += [Paragraph("3.9 Emergency and diversion airfields", ST["h2"])]
    rows = [["Phase", "ICAO", "Airfield", "Country", "Longest hard runway", "Dist / brg", "Type"]]
    for ph, d in bf["diverts"]:
        rows.append([ph, d["icao"], d["name"], d["iso"], f"{d['rwy']}  {d['len']:,} ft", f"{d['dist']:.0f} NM / {d['brg']:03.0f}", "Military" if d["mil"] else "Civil"])
    story += [_tbl(rows, [26, 13, 50, 13, 30, 24, 16]),
              Paragraph("Nearest airfields with a hard runway of 7,000 ft or more in friendly countries, measured from a reference point of each phase (OurAirports data). "
                        "The U-2 lands on short runways, but a long runway gives margin with crosswind and without the chase car.", ST["small"])]

    story += [Paragraph("3.10 Fuel and endurance", ST["h2"]),
              _kv([("Planned block time", f"{p['hours']} h 00 min"), ("Latest off-station time", f"{f(T['off'])} - leave earlier if the fuel is below plan"),
                   ("Reserve on landing", "45 minutes minimum, plus the fuel to the first diversion airfield"),
                   ("Pilot endurance", "Plan meals and water from the food tubes every 2 to 3 hours on long sorties.")])]

    # 4 COMMAND AND SIGNAL
    ids = bf["ids"]
    story += [Paragraph("4. COMMAND AND SIGNAL", ST["h1"]),
              _kv([("Callsign", bf["callsign"]), ("Controller", B["awacs"]),
                   ("Frequencies (notional)", f"Primary UHF {ids['uhf_primary']} - backup UHF {ids['uhf_backup']} - {ids['satcom']} - guard 243.000"),
                   ("Transponder", f"Mode 3/A {ids['squawk']}, Mode 5 on; ADS-B as directed by the theater (normally off on station)"),
                   ("Codewords", f"Abort: {cw['abort']} - Return to base: {cw['rtb']} - Move to alternate track: {cw['move']} - Sensor safe: {cw['sensor_safe']} - Fighters launched: {cw['threat']}"),
                   ("Authentication", "Challenge and reply from the day's authentication table (simulation: not used)")])]

    # 5 ADMIN
    story += [Paragraph("5. ADMINISTRATION AND LOGISTICS", ST["h1"]),
              _kv([("Life support", "Full pressure suit, pre-breathing 60 minutes, liquid oxygen serviced and checked on the EFB."),
                   ("Ground", "Ground power, oxygen cart, pogo wheels (removed at take-off), chase car at both ends."),
                   ("Sensor data", "Collection data handed to the exploitation cell after landing (debrief)."),
                   ("Reports", "Post-flight report: collection achieved per leg, threat reactions with times, GNSS interference, radio challenges.")]),
              Spacer(1, 6),
              Paragraph("Notional data: threat positions are area-level public information; frequencies, codewords, clearance numbers and the callsign are fictitious. "
                        "Distances, airfields, sunrise and reaction times are computed. For simulation with Miltech Mission Hub only.", ST["small"])]

    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=13 * mm,
                            title=f"{bf['mission_no']} {bf['callsign']}", author="STRATA")
    story += [Spacer(1, 8), Paragraph("SUPPORT", ST["h2"]),
              P(f'<a href="{KOFI}" color="blue">Support the project (Ko-fi)</a>: {KOFI}<br/>'
                f'<a href="{DISCORD}" color="blue">Join the Discord (support, bugs, ideas)</a>: Cross-Tell Sim Companion, {DISCORD}')]
    doc.build(story, onFirstPage=banner, onLaterPages=banner)


def sim_text(m, p, bf):
    """Condensed briefing for the Mission Hub briefing panel."""
    t, B, f, T, cw = p["t"], bf["B"], bf["fmt"], bf["times"], bf["cw"]
    fi = "; ".join(f"{x['unit'].split(' (')[0]} ({x['type']}) from {x['base']}, ~{x['total']:.0f} min after alert" for x in bf["fighters"])
    dv = []
    for ph, d in bf["diverts"]:
        if d["icao"] not in dv:
            dv.append(d["icao"])
    return (
        f"{bf['mission_no']} - CALLSIGN {bf['callsign']} - full briefing in the pack (PDF).\n\n"
        f"MISSION: {t['sensor']} stand-off collection over the {t['region']}, on station {f(T['on'])} to {f(T['off'])}. "
        f"Fit the {'ASARS-2B' if t['sensor'] == 'ASARS' else 'SYERS-2C'} nose and allow for the warm-up.\n\n"
        f"COLLECTION: {2 * p['laps']} legs, each {p['window']} continuous minutes in the strip above {MIN_ALT:,} ft MSL. "
        f"Targets to the {bf['side_dir']}: " + "; ".join(f"{x['name']} ({x['int']})" for x in t["targets"]) + ".\n\n"
        f"THREAT: {fi}. {B['sam']} {B['ew']}\n\n"
        f"ROE: peacetime. Never cross {t['line_name']} (planned margin {bf['margin']:.0f} NM). Intercepts: hold heading, altitude and speed. "
        f"On '{cw['threat']}' move to the alternate track within 15 min. Abort: {cw['abort']}. RTB: {cw['rtb']}.\n\n"
        f"NOTAMS: " + "; ".join(f"{n['id']} {n['fir']} {n['kind']} ({n['rel']})" for n in bf["notams"] if n["kind"] != "INFO") + ".\n\n"
        f"DIVERSIONS: {', '.join(dv[:6])}. SAR: {B['sar']}.\n\n"
        f"TRANSPONDER {bf['ids']['squawk']}. Controller: {B['awacs']}. Latest off-station {f(T['off'])}, land {f(T['land'])} with 45 min reserve.\n\n"
        f"{SUPPORT_EN[0]}\n{SUPPORT_EN[1]}"
    )
