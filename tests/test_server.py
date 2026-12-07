"""Local server: read-only API, actions refused from other origins."""
import json
import urllib.error
import urllib.request

import pytest

from strata import server


@pytest.fixture(scope="module")
def srv():
    h = server.serve()
    yield f"http://{server.HOST}:{server.PORT}"
    h.shutdown()


def get(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.loads(r.read())


def test_info_and_presets(srv):
    assert get(srv + "/api/info")["app"] == "STRATA"
    assert len(get(srv + "/api/presets")) == 8
    assert get(srv + "/api/airports?q=EGVA")[0]["icao"] == "EGVA"


def test_static_no_escape(srv):
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(srv + "/../strata/core.py", timeout=10)


def test_foreign_origin_refused(srv):
    req = urllib.request.Request(srv + "/api/settings", data=b"{}", headers={"Origin": "https://evil.example", "Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req, timeout=10)
    assert e.value.code == 403


def test_only_known_links(srv):
    req = urllib.request.Request(srv + "/api/open", data=json.dumps({"kind": "link", "link": "https://evil.example"}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        assert json.loads(r.read())["ok"] is False
