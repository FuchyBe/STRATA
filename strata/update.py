# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""
STRATA updates, two channels (same safety model as SIGMA and 3AM).

Published in the public repository FuchyBe/STRATA, Releases tab, by the release workflow (tag push):
  - RELEASE channel: normal release, tag "v0.2.0";
  - BETA channel: pre-release, tag "v0.3.0-beta.1".
  Assets: "STRATA_setup.exe" + ".sha256" (installed copy) and "STRATA_portable.zip" + ".sha256" (portable copy).
  A BETA user receives betas AND releases (the newest of both); a RELEASE user only releases.

Rules: no network call without a click, unless the user ticked "check at start-up" (once a day);
HTTPS to api.github.com / github.com / *.githubusercontent.com only; size and SHA-256 checked before
replacing anything; the user's data folder (STRATA_data) is never touched.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import ssl
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, asdict
from pathlib import Path
from urllib.parse import urlsplit

UPDATE_REPO = "FuchyBe/STRATA"
ASSET_SETUP = "STRATA_setup.exe"
ASSET_PORTABLE = "STRATA_portable.zip"
EXE_NAME = ASSET_SETUP          # compatibilité
CHANNELS = ("release", "beta")
CHECK_EVERY_S = 24 * 3600
MAX_API_BYTES = 2_000_000
MAX_EXE_BYTES = 800_000_000
_VER = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-(beta|rc)\.?(\d+))?$", re.I)
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class UpdateError(Exception):
    def __init__(self, kind: str, detail: str = ""):
        super().__init__(f"{kind}: {detail}")
        self.kind, self.detail = kind, detail


def parse_version(tag: str | None):
    """« v0.3.0-beta.2 » → (0, 3, 0, 0, 2) ; une release finale passe après ses bêtas : (0, 3, 0, 1, 0)."""
    m = _VER.match(str(tag or "").strip())
    if not m:
        return None
    a, b, c, pre, n = m.groups()
    return (int(a), int(b), int(c), 0 if pre else 1, int(n or 0))


def version_label(v: tuple) -> str:
    return f"{v[0]}.{v[1]}.{v[2]}" + ("" if v[3] else f"-beta.{v[4]}")


@dataclass
class Release:
    version: tuple
    tag: str
    name: str
    notes: str
    prerelease: bool
    url: str
    size: int
    sha_url: str
    digest: str

    def to_dict(self):
        d = asdict(self)
        d["label"] = version_label(self.version)
        d["channel"] = "beta" if self.prerelease else "release"
        return d


def url_allowed(url: str) -> bool:
    u = urlsplit(url)
    h = (u.hostname or "").lower()
    return u.scheme == "https" and (h in ("api.github.com", "github.com") or h.endswith(".githubusercontent.com"))


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not url_allowed(newurl):
            raise UpdateError("refused", "redirection hors GitHub")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _ctx():
    try:
        import truststore  # magasin de certificats de Windows (si présent)
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        try:
            import certifi
            return ssl.create_default_context(cafile=certifi.where())
        except Exception:
            return ssl.create_default_context()


def _open(url: str, ua: str, timeout: float = 15):
    if not url_allowed(url):
        raise UpdateError("refused", "adresse refusée")
    opener = urllib.request.build_opener(_SafeRedirect, urllib.request.HTTPSHandler(context=_ctx()))
    return opener.open(urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "application/vnd.github+json, */*"}),
                       timeout=timeout)


def parse_releases(data, asset: str = ASSET_SETUP) -> list[Release]:
    if not isinstance(data, list):
        raise UpdateError("bad", "liste attendue")
    prefix = f"https://github.com/{UPDATE_REPO}/releases/download/"
    out = {}
    for r in data:
        if not isinstance(r, dict) or r.get("draft"):
            continue
        v = parse_version(r.get("tag_name"))
        if v is None or v in out:
            continue
        pre = bool(r.get("prerelease"))
        if not pre and v[3] == 0:          # étiquette « -beta » publiée comme release : traitée comme bêta
            pre = True
        assets = {a.get("name"): a for a in r.get("assets") or [] if isinstance(a, dict)}
        exe, sha = assets.get(asset), assets.get(asset + ".sha256")
        if not exe:
            continue
        url, size = str(exe.get("browser_download_url") or ""), exe.get("size")
        if not url.startswith(prefix) or not isinstance(size, int) or not 0 < size <= MAX_EXE_BYTES:
            continue
        digest = str(exe.get("digest") or "")
        digest = digest[7:].lower() if digest.lower().startswith("sha256:") else ""
        digest = digest if _HEX64.match(digest) else ""
        sha_url = str(sha.get("browser_download_url") or "") if sha else ""
        if sha_url and not sha_url.startswith(prefix):
            sha_url = ""
        if not digest and not sha_url:
            continue
        out[v] = Release(v, str(r.get("tag_name")), str(r.get("name") or ""), str(r.get("body") or "")[:4000], pre,
                         url, size, sha_url, digest)
    return [out[k] for k in sorted(out, reverse=True)]


def fetch_releases(ua: str, timeout: float = 15, asset: str = ASSET_SETUP) -> list[Release]:
    try:
        with _open(f"https://api.github.com/repos/{UPDATE_REPO}/releases?per_page=30", ua, timeout) as r:
            raw = r.read(MAX_API_BYTES + 1)
    except UpdateError:
        raise
    except Exception as e:  # noqa: BLE001
        raise UpdateError("offline", type(e).__name__) from None
    if len(raw) > MAX_API_BYTES:
        raise UpdateError("bad", "réponse trop grande")
    try:
        return parse_releases(json.loads(raw.decode("utf-8")), asset)
    except ValueError:
        raise UpdateError("bad", "JSON") from None


def pick_update(releases: list[Release], current: str, channel: str) -> Release | None:
    cur = parse_version(current) or (0, 0, 0, 1, 0)
    ok = [r for r in releases if r.version > cur and (channel == "beta" or not r.prerelease)]
    return max(ok, key=lambda r: r.version) if ok else None


def should_check_on_start(settings: dict, now: float | None = None) -> bool:
    if not settings.get("update_check_on_start"):
        return False
    now = time.time() if now is None else now
    last = float(settings.get("update_last_check") or 0)
    return last > now or now - last >= CHECK_EVERY_S


def file_sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_verified(rel: Release, dest_dir: Path, ua: str, progress=None, timeout: float = 30) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    ext = ".zip" if rel.url.lower().endswith(".zip") else ".exe"
    final = dest_dir / f"STRATA-{version_label(rel.version)}{ext}"
    part = final.with_name(final.name + ".part")
    ok = False
    try:
        h, got = hashlib.sha256(), 0
        with open(part, "wb") as out, _open(rel.url, ua, timeout) as r:
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                got += len(chunk)
                if got > rel.size:
                    raise UpdateError("corrupt", "plus d'octets que prévu")
                out.write(chunk)
                h.update(chunk)
                if progress:
                    progress(got, rel.size)
        if got != rel.size:
            raise UpdateError("corrupt", "taille différente")
        sums = set()
        if rel.digest:
            sums.add(rel.digest)
        if rel.sha_url:
            with _open(rel.sha_url, ua, timeout) as r:
                m = re.search(r"[0-9a-fA-F]{64}", r.read(4096).decode("ascii", "replace"))
                if m:
                    sums.add(m.group(0).lower())
        if len(sums) != 1 or h.hexdigest() not in sums:
            raise UpdateError("corrupt", "SHA-256 absent ou différent")
        os.replace(part, final)
        ok = True
        return final
    except UpdateError:
        raise
    except OSError as e:
        raise UpdateError("disk", type(e).__name__) from None
    except Exception as e:  # noqa: BLE001
        raise UpdateError("offline", type(e).__name__) from None
    finally:
        if not ok and part.exists():
            try:
                part.unlink()
            except OSError:
                pass


def apply_and_relaunch(pkg: Path) -> None:
    """
    Install the verified update, then quit (the caller closes STRATA):
      - installer (.exe): run silently, it replaces STRATA and relaunches it;
      - portable zip: extracted next to it, then a small script waits for STRATA to close, copies the files
        (the STRATA_data folder is never touched) and relaunches STRATA.exe.
    """
    if not getattr(sys, "frozen", False):
        raise UpdateError("notfrozen", "only STRATA.exe can update itself")
    app_dir = Path(sys.executable).resolve().parent
    flags = {"creationflags": 0x00000008 | 0x00000200} if os.name == "nt" else {"start_new_session": True}
    if pkg.suffix.lower() == ".exe":
        subprocess.Popen([str(pkg), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS",
                          "/RELAUNCH=1"], close_fds=True, **flags)
        return
    import zipfile
    stage = pkg.with_suffix("")
    if stage.exists():
        import shutil
        shutil.rmtree(stage)
    with zipfile.ZipFile(pkg) as z:
        for n in z.namelist():                      # refuse les chemins hors du dossier (« zip slip »)
            p = (stage / n).resolve()
            if stage.resolve() not in p.parents and p != stage.resolve():
                raise UpdateError("corrupt", "chemin interdit dans le zip")
        z.extractall(stage)
    root = stage / "STRATA" if (stage / "STRATA" / "STRATA.exe").exists() else stage
    if not (root / "STRATA.exe").exists():
        raise UpdateError("corrupt", "STRATA.exe missing from the zip")
    script = pkg.with_suffix(".cmd")
    script.write_text(
        "@echo off\r\n"
        f"set APP={app_dir}\r\n"
        ":wait\r\n"
        "timeout /t 1 /nobreak >nul\r\n"
        "tasklist /fi \"imagename eq STRATA.exe\" | find /i \"STRATA.exe\" >nul && goto wait\r\n"
        f"robocopy \"{root}\" \"%APP%\" /E /XD STRATA_data /R:3 /W:1 >nul\r\n"
        "start \"\" \"%APP%\\STRATA.exe\"\r\n", encoding="ascii", errors="replace")
    subprocess.Popen(["cmd.exe", "/c", str(script)], close_fds=True, cwd=str(stage), **flags)


def cleanup_after_restart() -> None:
    """Nothing to clean in STRATA's folder (downloaded packages stay in STRATA_data/updates)."""
    return None
