"""Custom scenarios made in the editor."""
import copy

import pytest

from strata import core, scenario
from strata.engine.validate import check_mission

LIBYA = {
    "format": "strata-scenario", "version": 1, "name": "Libya coast", "region": "Central Mediterranean",
    "base": {"icao": "LICZ"}, "hostile": ["Libya"], "sensor": "ASARS", "hours": 8,
    "track": [[34.0, 19.0], [33.8, 21.2]], "outbound": [[35.5, 16.5]], "inbound": [[35.2, 17.5]],
    "targets": [{"name": "Benghazi port", "pos": [32.1, 20.1], "int": "IMINT+SIGINT", "eei": ""}],
    "threats": [{"name": "SAM", "pos": [32.2, 20.3], "range_nm": 40}],
    "fighters": [{"type": "MiG-29", "base": "Benina", "pos": [32.1, 20.27]}],
    "notams": [{"kind": "DANGER", "center": [34.6, 20.0], "radius_nm": 10, "lower": 0, "upper": 999, "text": "firing"}],
}


def test_custom_builds():
    r = scenario.check(LIBYA)
    assert r["ok"], r
    m, p, warn = core.build_custom(LIBYA)
    chk = check_mission(m.to_json())
    assert chk["success_reachable"] and not chk["unreached"]
    assert p["t"]["base"]["spawn"]["type"] == "Runway"


def test_preset_round_trip():
    doc = scenario.preset_as_scenario("baltic")
    doc["name"] = "Baltic copy test"
    assert scenario.check(doc)["ok"]


@pytest.mark.parametrize("change,msg", [
    (lambda d: d.update(hostile=[]), "opposing country"),
    (lambda d: d.update(track=[[34.0, 19.0], [34.0, 19.1]]), "Track length"),
    (lambda d: d.update(base={"icao": "ZZZZ"}), "Unknown airport"),
    (lambda d: d.update(targets=[]), "target"),
    (lambda d: d.update(fighters=[]), "fighter"),
])
def test_invalid(change, msg):
    d = copy.deepcopy(LIBYA)
    change(d)
    with pytest.raises(scenario.ScenarioError, match=msg):
        scenario.to_theater(d)


def test_too_close_is_refused():
    d = copy.deepcopy(LIBYA)
    d["name"] = "Too close"
    d["track"] = [[33.3, 19.0], [33.0, 21.2]]
    r = scenario.check(d)
    assert not r["ok"] and "margin" in r["error"]


def test_notam_on_route_warns():
    d = copy.deepcopy(LIBYA)
    d["name"] = "Notam warn"
    d["notams"][0]["center"] = [33.9, 20.1]
    r = scenario.check(d)
    assert r["ok"] and any("NOTAM" in w for w in r["warnings"])


def test_export_custom(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "hub_work_dir", lambda: (tmp_path, True))
    r = core.export_custom(LIBYA)
    folder = tmp_path / "MissionPacks" / core.CUSTOM_PACK
    assert (folder / "MissionPackDefinition.json").exists()
    assert (folder / r["mission"]["file"]).exists()
    text = (folder / "MissionPackDefinition.json").read_text(encoding="utf-8")
    assert core.KOFI in text and core.DISCORD in text
    assert core.list_custom()[0]["file"] == r["mission"]["file"]
    core.delete_custom(r["mission"]["file"])
    assert not (folder / r["mission"]["file"]).exists()
