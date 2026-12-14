# Decisions (settled)

- 2026-12-06 — Name **STRATA**; public repository FuchyBe/STRATA. App built on the U-2 mission generator made with Claude.
- 2026-12-06 — Two ways to make missions: the **built-in theaters** (Korea, Baltic, Black Sea, Arabian Gulf,
  South and East China Seas, Arctic, Gulf of Finland; 4 to 10 h) and **fully custom missions** in the editor.
- 2026-12-06 — Built-in theaters use public, area-level information, including unit names where public sources give them
  (asked by Fabian); threat sites stay notional; NOTAMs are notional.
- 2026-12-06 — The U-2 does not air-refuel: no AAR in missions.
- 2026-12-06 — Stand-off rule: the route never crosses the opposing country's 12 NM line; planned margin at least 10 NM;
  crossing it ends the mission (Mission Failed). Korea: P-518 areas are never entered.
- 2026-12-06 — Collection: ASARS-2 imagery planning range 110 NM, SYERS-2 80 NM, SIGINT (ASIP) 250 NM (real values are
  classified). Coastal anti-ship systems are collection targets, not threats.
- 2026-12-06 — Export: built-in missions in the pack `STRATA_U2_StandoffPack`, custom missions in `STRATA_U2_MyMissions`
  (Mission Hub `work\MissionPacks`). Fixed pack GUIDs so a new export replaces the old one.
- 2026-12-14 — Automatic updates like Charterhouse: check at every start-up (on by default, can be switched off),
  banner "STRATA x.y.z is available - Install and restart" in the header.
- 2026-12-14 — Releases fully automatic (Fabian): a push to `main` with a new VERSION and its release notes publishes it.
- 2026-12-10 — v0.2: per-user installer (Inno Setup) + portable zip; updates from GitHub Releases of FuchyBe/STRATA,
  channels Release / Beta, check on click or once a day at start-up (opt-in), SHA-256 verified.
- 2026-12-07 — No pull requests: Claude works directly on `main` under Fabian's authority (tests green, beta verified first).
  Claude also publishes releases under Fabian's authority (green tests, verified beta), and reports each one.
- 2026-12-07 — Licence of the STRATA code: GPL-3.0-or-later (Fabian Fuchs, copyright holder). Generated missions are not covered.
- 2026-12-06 — Support links: Ko-fi and Discord "Cross-Tell Sim Companion" (Help menu, header, About, README, packs).
