# Changelog

## V2.6.4 - Daily Workflow UX & Local-First Enforcement

- Reorganized Assistant journee into a local-first daily workflow with explicit steps.
- Replaced the direct Streamlit API-Football history action with local coverage verification by default.
- Added explicit opt-in for API-Football historical fallback to protect the free quota.
- Added preparation signatures based on workflow version, date, selected fixtures, local manifest, alias registry, and options.
- Invalidated stale Streamlit preparation/history/odds results when date, selection, source data, or options change.
- Added French warning labels for main UI while keeping technical codes in details.
- Prevented finished/live/non-prematch fixtures from being selected for prematch preparation.
- Preserved safety invariants: no strategy/scoring change, no automatic stake, no bookmaker order, and `SOFTWARE_APPROVED = 0`.

## V2.6.3 - Local History Daily Integration & Team Alias Registry

- Added audited local-history team alias registry at `data/football_data_history/team_aliases.csv`.
- Added country/league-scoped alias resolution for local Football-Data history.
- Fixed daily preparation fallback order so usable local history remains primary and API-Football history is only a fallback.
- Added diagnostics for API team name, local team name, canonical team name, match method, alias used, and confidence.
- Fixed the real `Hangzhou Greentown - Qingdao Jonoon` case by mapping to `Zhejiang Professional - Qingdao Hainiu`.
- Preserved temporal safety: future matches are excluded before identity resolution and profile generation.
- Preserved safety invariants: no strategy/scoring change, no automatic stake, no bookmaker order, and `SOFTWARE_APPROVED = 0`.

## V2.6.2 - Free Historical Data Rescue

- Added recursive scanner/importer for local Football-Data-style historical CSV/XLSX files.
- Added support for multi-sheet `all-euro-data` workbooks and nation workbooks such as `BRA.xlsx`, `NOR.xlsx`, and `SWE.xlsx`.
- Added normalized local history cache, manifest generation, coverage reports, and validation checks.
- Added CLI modes: `local-history-scan`, `local-history-import`, `local-history-status`, `local-history-coverage`, and `local-history-validate`.
- Added Streamlit controls in **Stats pre-match** for scanning, importing, and checking local historical coverage.
- Stored historical odds separately as `historical_only=True`; they are never used as current market odds.
- Preserved safety invariants: no strategy/scoring change, no automatic stake, no bookmaker order, and `SOFTWARE_APPROVED = 0`.
