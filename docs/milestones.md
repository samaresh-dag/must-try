# Milestones

Each spec is one module and follows the same loop:
**check the quality bar → build → tests → second-AI review → fix → walkthrough → stop and wait for approval.**

```mermaid
flowchart LR
  M0[M0 Spikes<br/>facts + thresholds] --> M1[M1 Data foundation<br/>schema, gate, CLI, CI]
  M1 --> M2[M2 Usable app<br/>friends form, map, admin]
  M2 --> M3[M3 Bookmarklet + paste-in<br/>Reddit, reels, videos, blogs]
  M3 -.-> M4[M4 Reddit API adapter<br/>only if approved]
  M2 -. usable by friends here .-> U((🍛))
```

| Milestone | Specs | Outcome | Exit check |
|---|---|---|---|
| **M0: Spikes** | 00 | Unknowns turned into numbers | Spike report; D13, D18, D30 decided |
| **M1: Data foundation** | 01 schema, 02a CLI ingest, 03 quality gate, CI | From the command line: load fixture/manual spots → raw → candidates → checks → **approve via CLI** → spots → scores. Every step safe to re-run. | Quality bar for 01, 02a and 03 met; CI green |
| **M2: Usable v1** | 10 phone book, 02b friend form, 04 value score, 05 radar UI, 06 admin UI, 07 freshness and watchdog | You and friends use it on a ride with 20+ spots | Quality bar for 10, 02b and 04–07 met; deployed |
| **M3: Bookmarklet + paste-in** | 08 | One click (or paste) sends text plus its source URL → LLM extract → quality gate. Covers Reddit, Instagram reels, YouTube and blogs (D40). | Precision ≥ provisional target on a held-out set |
| **M4: Reddit API adapter** *(conditional)* | 09 | Scheduled Reddit fetch into the same pipeline; **only if Reddit approves access** (D36) | As M3, plus the 48 h deletion sync |

## Specs

| # | Spec | One-line scope | Milestone |
|---|---|---|---|
| 00 | [spikes](specs/00-spikes.md) | Check limits and terms; measure LLM precision, Nominatim POI hit rate, `pg_trgm` thresholds | M0 |
| 01 | schema | Migrations: all tables, constraints, lookup tables, RLS, `public_spots`, `spot_scores` view, `get_nearby_spots`, `redact_raw`; weekly encrypted backup with restore test (D52) | M1 |
| 02a | cli-ingest | `musttry ingest manual <file>` + fixture loader + Nominatim geocoder with cache and precision | M1 |
| 03 | quality-gate | Row checks, batch gate, `pipeline_runs`/`check_results`, superseding and replay, **admin RPCs (design §6)**, and a `musttry approve` CLI that calls them | M1 |
| 10 | phone-book | OSM monthly Overpass snapshot → load gate → `ref_places` with history; matching rules (proposals only); ref-change flags; ODbL spot-locations export. Owns its own migration (01 creates the nullable `ref_source, ref_source_id` columns on candidates and spots) | M2 |
| 02b | friend-form | `submit_suggestion()` RPC + web form: name, area, optional GPS or pin on an OSM-tile map (rate limit, honeypot) | M2 |
| 04 | value-score | `spot_scores` view logic: value, fame, dishes, spend; `score_version` | M2 |
| 05 | radar-ui | Near-me map, filter pills, spot card, "Open in Google Maps", "data refreshed N days ago" | M2 |
| 06 | admin-ui | Web front end over the admin RPCs: queue, override, merge view, pin, reconfirm, close | M2 |
| 07 | freshness-watchdog | Hide-after-N-days, keep-alive (D18), outside watchdog (D30) | M2 |
| 08 | capture-import | Bookmarklet + `/admin` paste form + CLI: text + source URL (+ optional author handle → hash) → raw → extraction cache → candidates | M3 |
| 09 | reddit-api-adapter | Conditional on D36 approval: scheduled fetch, deletion sync | M4 |

Specs 01–10 are written in detail just before each one is built, so they reflect what the earlier modules taught us.
