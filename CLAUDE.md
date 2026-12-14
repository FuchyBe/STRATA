# STRATA — project rules (read by every agent)

STRATA: Windows application (Python 3.12, PySide6 + Qt WebEngine, PyInstaller) that **generates and edits U-2 missions**
for **Mission Hub by Miltech Simulations** in **Microsoft Flight Simulator 2024** (aircraft: Miltech U-2 Dragon Lady).
Author: Fabian Fuchs (Cross-Tell). Licence: GPL-3.0-or-later (`LICENSE`); keep third-party licences compatible. Status: **BETA**. It is a **game simulation**: notional data, not for real-world use.

Architecture: `strata/engine/` (planner, mission graph, maps, PDF briefing, airspace — testable without Qt),
`strata/scenario.py` (built-in theaters + custom scenarios from the editor), `strata/core.py` (settings, Mission Hub
folders, export), `strata/server.py` (local API), `strata/app.py` (Qt window), `web/` (interface, Leaflet),
`data/` (Natural Earth, OurAirports, VATSpy FIRs, fonts), `tests/`, `docs/`.
The local server listens **only on 127.0.0.1:47830**.

## Fabian decides

- `docs/DECISIONS.md` is settled. A new idea goes to `docs/ROADMAP.md` ("To sort"), never straight into the code.
- Visible interface change: mock-up or screenshots first, Fabian's approval second.
- **No pull requests** (Fabian, 7 Dec 2026): Claude commits and pushes directly to `main` under Fabian's authority, after
  green tests and a verified beta. Claude also publishes releases under Fabian's authority (same conditions), and tells
  him each time what was published.
- Always give Fabian the **direct link to the executable** to test (artifact of the workflow run on `main`).
- Verify every beta before handing it over: run the announced steps on the launched app (screenshots), tests green.

## Rules (non-negotiable)

1. **Mission Hub format only through the documented JSON** (mission files, MissionPackDefinition.json). Never
   decompile or redistribute Mission Hub or the U-2 package; never read their internal files.
2. Every pack/mission description carries: "This Mission Pack requires Mission Hub by Miltech Simulations".
3. Data: public sources only, area-level positions, threat sites notional; licences in `licenses/README.md`
   (VATSpy CC BY-SA 4.0 attribution on every map). Briefings carry "simulation only - notional data".
4. Network: nothing leaves the PC except optional OpenStreetMap tiles in the editor (attribution shown), links the
   user clicks (Ko-fi, Discord) and the update check (automatic at every start-up, can be switched off in Settings;
   HTTPS to GitHub only; size and SHA-256 checked before installing; installing waits for the user's click). No telemetry. The local API refuses actions
   from other origins.
5. Writes only in the Mission Hub `work\MissionPacks\STRATA_*` folders and in STRATA's own data folder.
   Never delete anything else.
6. No personal data (e-mail, user paths) in code, logs or published screenshots.
7. Interface texts exist in English and French (`web/i18n.js`, `strata/app.py`); tests check both.
8. Support links everywhere they are shown: Ko-fi https://ko-fi.com/fabianfuchs and Discord "Cross-Tell Sim Companion"
   https://discord.gg/DM8kzF3gJE.

## Working

- Commit on `main` (no PR); `python -m pytest -q tests` must pass before every push; the workflow builds `STRATA_portable.zip`.
- Version: `VERSION` in `strata/core.py`. Release (automatic, done by Claude): bump `VERSION`, write
  `docs/release-notes/vX.Y.Z.md`, push to `main`. The workflow builds, then creates the tag and the release with the
  installer and the portable zip (`X.Y.Z-beta.N` = pre-release, beta channel). A push without new notes publishes nothing.
- Agents: set effort and model per task (Haiku for simple checks, Sonnet for code, Opus for security review).
