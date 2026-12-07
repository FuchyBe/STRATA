# SPDX-License-Identifier: GPL-3.0-or-later
"""Static check of a mission graph: every object reachable from the start, success end reachable."""


def check_mission(d: dict) -> dict:
    O = {o["instanceGuid"]: o for o in d["ScenarioObjects"]}
    stack = [g for g, o in O.items() if o["attributeMap"].get("Active On Start")]
    seen = set()
    while stack:
        g = stack.pop()
        if g in seen:
            continue
        seen.add(g)
        for conns in O[g]["outputMap"].values():
            stack.extend(c["objectGuid"] for c in conns)
    unreached = [O[g]["objectName"] for g in O if g not in seen and O[g]["definitionName"] != "Spawn"]
    succ = [o for o in O.values() if o["definitionName"] == "End Mission" and "Mission Successful" in o["inputMap"]]
    return {"objects": len(O), "objectives": sum(1 for o in O.values() if o["definitionName"] == "Objective"),
            "unreached": unreached, "success_reachable": bool(succ) and all(e["instanceGuid"] in seen for e in succ)}
