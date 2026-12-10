"""Updater: release parsing, channel choice, allowed addresses."""
from strata import update as upd

P = "https://github.com/FuchyBe/STRATA/releases/download/"


def rel(tag, pre=False, asset="STRATA_setup.exe", digest="sha256:" + "a" * 64):
    return {"tag_name": tag, "prerelease": pre, "draft": False, "name": tag, "body": "notes",
            "assets": [{"name": asset, "size": 1000, "digest": digest, "browser_download_url": P + tag + "/" + asset}]}


def test_versions():
    assert upd.parse_version("v0.3.0-beta.2") < upd.parse_version("v0.3.0") < upd.parse_version("v0.3.1")
    assert upd.parse_version("nonsense") is None


def test_channels():
    rels = upd.parse_releases([rel("v0.2.0"), rel("v0.3.0-beta.1", pre=True)])
    assert upd.version_label(upd.pick_update(rels, "0.1.0", "release").version) == "0.2.0"
    assert upd.version_label(upd.pick_update(rels, "0.1.0", "beta").version) == "0.3.0-beta.1"
    assert upd.pick_update(rels, "0.2.0", "release") is None


def test_rejects_foreign_or_unsigned_assets():
    bad_url = rel("v0.4.0")
    bad_url["assets"][0]["browser_download_url"] = "https://evil.example/STRATA_setup.exe"
    no_sum = rel("v0.5.0", digest="")
    assert upd.parse_releases([bad_url, no_sum]) == []


def test_portable_asset():
    rels = upd.parse_releases([rel("v0.2.0", asset="STRATA_portable.zip")], asset=upd.ASSET_PORTABLE)
    assert rels and rels[0].url.endswith(".zip")


def test_url_allowed():
    assert upd.url_allowed("https://api.github.com/repos/FuchyBe/STRATA/releases")
    assert upd.url_allowed("https://objects.githubusercontent.com/x")
    assert not upd.url_allowed("http://github.com/x")
    assert not upd.url_allowed("https://github.com.evil.example/x")
