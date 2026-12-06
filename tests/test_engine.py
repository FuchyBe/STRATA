"""Built-in theaters: every theater flies, and a built mission graph is complete."""
import pytest

from strata import scenario
from strata.engine import planner
from strata.engine.validate import check_mission


def test_every_theater_has_a_duration():
    for p in scenario.presets():
        assert p["hours"], p["key"]


@pytest.mark.parametrize("key", ["korea", "gulf"])
def test_build_is_complete(key):
    h = scenario.presets()[[p["key"] for p in scenario.presets()].index(key)]["hours"][0]
    m, p = planner.build(key, h)
    chk = check_mission(m.to_json())
    assert chk["success_reachable"] and not chk["unreached"]
    assert p["margins"] and min(p["margins"].values()) >= planner.MIN_MARGIN_NM
