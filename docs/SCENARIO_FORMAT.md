# STRATA scenario file (`*.strata.json`)

Made by the mission editor; readable and editable by hand. Positions are `[lat, lon]` in decimal degrees.

| Field | Meaning |
|---|---|
| `format`, `version` | `"strata-scenario"`, `1` |
| `name`, `region` | Mission name and region (briefing) |
| `base` | `{"icao": "LICZ", "runway": "10R"}` — airport with a hard runway of 5,000 ft or more; take-off from the runway threshold |
| `hostile` | Opposing countries (Natural Earth names). Their 12 NM line is the limit of the mission |
| `hostile_label` | Adjective used in the briefing ("Libyan") |
| `sensor` | `ASARS` (radar nose) or `SYERS` (EO/IR nose) |
| `hours`, `date`, `start_hour` | Duration 3–12 h, date `[y, m, d]`, local start hour (empty = automatic) |
| `track` | Two points: start and end of the stand-off leg (30–250 NM) |
| `side`, `alt_offset_nm` | Side of the targets (`auto`, `left`, `right`), offset of the alternate track |
| `outbound`, `inbound` | Route points from the base to the track, and back |
| `targets` | `{"name", "pos", "int": "IMINT" / "SIGINT" / "IMINT+SIGINT", "eei"}` |
| `threats` | SAM sites `{"name", "pos", "range_nm"}` |
| `fighters` | `{"type", "unit", "base", "pos", "qra" (min), "kt"}` — at least one |
| `emitters` | Up to two radar emitters (default: the first threats / SIGINT targets) |
| `notams` | `{"kind": "DANGER"/"RESTRICTED"/"GNSS"/"INFO", "fir", "center", "radius_nm", "lower", "upper" (FL; 0 = SFC, 999 = UNL), "text"}` |
| `brief` | Optional briefing texts: `callsign`, `situation`, `sam`, `ew`, `maritime`, `when`, `how`, `allied_overflight`, `awacs`, `sar`, `tz`, `host`, `friendly_iso` |
