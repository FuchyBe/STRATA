"""Interface texts: every key used in the page exists in English and French."""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"


def keys(lang):
    src = (WEB / "i18n.js").read_text(encoding="utf-8")
    block = src.split(f"  {lang}: {{", 1)[1].split("\n  }", 1)[0]
    return set(re.findall(r"(?:^|,)\s*(\w+):\s*\"", block, re.M))


def test_languages_match():
    assert keys("en") == keys("fr")


def test_page_keys_exist():
    used = set(re.findall(r'data-t="(\w+)"', (WEB / "index.html").read_text(encoding="utf-8")))
    used |= set(re.findall(r"\bt\(\"(\w+)\"[,)]", (WEB / "app.js").read_text(encoding="utf-8")))
    assert used <= keys("en"), used - keys("en")


def test_support_links():
    en = (WEB / "i18n.js").read_text(encoding="utf-8")
    assert "Support the project (Ko-fi)" in en and "Soutenir le projet (Ko-fi)" in en
    assert "Join the Discord (support, bugs, ideas)" in en and "Rejoindre le Discord (aide, bugs, idées)" in en
