# STRATA — U-2 missions for Mission Hub

**STRATA** generates and edits U-2 Dragon Lady reconnaissance missions for **Mission Hub by Miltech Simulations**
(Microsoft Flight Simulator 2024). *This app requires Mission Hub by Miltech Simulations and the Miltech U-2.*

- **Missions**: ready-made stand-off sorties in eight theaters (Korea, Baltic, Black Sea, Arabian Gulf, South and East
  China Seas, Arctic, Gulf of Finland), 4 to 10 hours, exported to Mission Hub as one pack.
- **Mission editor**: build your own mission on a map — base and runway, opposing countries (their 12 NM line is the
  limit), stand-off track, routes, targets (IMINT / SIGINT), SAM sites, fighter bases, NOTAM areas — check it, then
  export it to Mission Hub ("My Missions" pack).
- Every mission comes with a briefing card in Mission Hub and a full PDF briefing (threat, reaction times,
  contingencies, diversions, airspace, NOTAMs, collection deck, map).

Simulation only — notional data — not for real-world use.

## Install (beta)
Download `STRATA_setup.exe` from the [Releases](https://github.com/FuchyBe/STRATA/releases) and run it (no administrator
rights needed), or unzip `STRATA_portable.zip` and run `STRATA\STRATA.exe`. Updates: Settings → Updates. Missions are written to
`%APPDATA%\Microsoft Flight Simulator 2024\WASM\MSFS2024\miltechsimulations-missionhub\work\MissionPacks\`
(set another folder in Settings if needed).

## Support
- Support the project (Ko-fi): https://ko-fi.com/fabianfuchs
- Join the Discord (support, bugs, ideas): Cross-Tell Sim Companion — https://discord.gg/DM8kzF3gJE
Licence : GNU GPL v3.0 ou ultérieure (fichier `LICENSE`).

## Licence
Copyright (C) 2026 Fabian Fuchs. STRATA is free software: you can redistribute it and/or modify it under the terms of the
GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your
option) any later version. It comes with no warranty. See `LICENSE`. Missions you generate with STRATA are yours.

## Build from source
Python 3.12 x64: `build.bat` (tests, then PyInstaller). Tests: `pip install -r requirements.txt` then `python -m pytest tests`.

Data credits: Natural Earth, OurAirports (public domain), VATSpy Data Project (CC BY-SA 4.0), Leaflet, OpenStreetMap
contributors (optional tiles). See `licenses/`.

---

**FR** — STRATA génère et édite des missions de reconnaissance U-2 pour Mission Hub de Miltech Simulations (MSFS 2024) :
missions prêtes sur huit théâtres, et éditeur de missions entièrement personnalisées sur carte.
Soutenir le projet (Ko-fi) : https://ko-fi.com/fabianfuchs — Rejoindre le Discord (aide, bugs, idées) :
Cross-Tell Sim Companion — https://discord.gg/DM8kzF3gJE
