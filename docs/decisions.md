# Decision Log

Every non-obvious choice gets a row. Status: **Agreed** (confirmed by the owner), **Proposed** (waiting for approval or for a spike result), **Superseded**.

| ID | Date | Decision | Chosen | Instead of | Why | Cost | Status |
|---|---|---|---|---|---|---|---|
| D1 | 2026-12-06 | Project priority | Data engineering first in v1, built to grow into a product | Polished app first | Portfolio is the main goal | Plain UI in v1 | Agreed |
| D2 | 2026-12-06 | v1 use case | Near me | Along my route | Simplest query; proves the pipeline | Bike-route use waits for v2 | Agreed |
| D3 | 2026-12-06 | Source order | Manual → Reddit → YouTube; OSM for coordinates | All at once | Small specs; app usable before any LLM work | Slower to reach scale | Agreed |
| D4 | 2026-12-06 | Who decides value | Pipeline score + human approve/override | Human only / score only | Data-driven, but safe with little data | Approval effort | Agreed |
| D5 | 2026-12-06 | Tagging | Fame + value score + format, labels worked out | Single `value_tier` | A spot can be famous *and* good value | More UI logic | Agreed |
| D6 | 2026-12-06 | Mention counting | `spot_mentions` table, count = rows | `mention_count += 1` | Safe to re-run; lineage | Extra table | Agreed (key refined by D21) |
| D7 | 2026-12-06 | Coordinate source | Nominatim + GPS/OSM pins | Google Geocoding | Coordinates we can keep forever; Google limits caching | Lower precision (see D25) | Agreed |
| D8 | 2026-12-06 | Map display | Google Maps JS, locked key + quota | MapLibre | Familiar look; same amount of code | Billing account; quota setup | Agreed |
| D9 | 2026-12-06 | Pipeline runner | GitHub Actions cron | Cloud Run + Scheduler | Fewer moving parts | 60-day disable rule (see D30) | Agreed |
| D10 | 2026-12-06 | Freshness | Show age; hide after N days by format | Always show | Trucks move, shops close | Re-verification effort | Agreed |
| D11 | 2026-12-06 | Friend input | Suggestion form → staging | Admin only | More data, same gate | Spam handling (D23) | Agreed |
| D12 | 2026-12-06 | Database | Supabase Postgres + PostGIS | BigQuery / DuckDB | Spatial queries + auth + free hosting; new resume skill | 500 MB, 1-week pause | Agreed |
| D13 | 2026-12-06 | LLM extraction | Gemini, structured output, version stored | Regex / other LLMs | Free; replayable | Quota; free-tier data terms | **Proposed** until S1 |
| D14 | 2026-12-06 | Raw storage | Append-only Postgres table | GCS | One less service at v1 volume | Uses DB space | Agreed |
| D15 | 2026-12-06 | Frontend shape | One React app; queries in `src/data/` | Monorepo + Capacitor/Expo | Don't build for scale we don't have | Small refactor later | Agreed |
| D16 | 2026-12-06 | Python tools and data checks | uv, pytest, ruff, psycopg; checks in SQL + pytest | Great Expectations / Soda | Fewest dependencies | Hand-written check runner | Agreed |
| D17 | 2026-12-06 | Project CLAUDE.md | Short, project facts only | Long Gemini draft | Global file covers how we work | — | Agreed |
| D18 | 2026-12-06 | Supabase keep-alive | Heartbeat twice a week | Rely on weekly pipeline | Free projects pause after 1 week | Shares GitHub Actions failure point (D30) | Proposed (S6) |
| D19 | 2026-12-06 | Visible staleness | "Data refreshed N days ago" in UI | Nothing | User sees stale data | Small UI element | Agreed |
| D20 | 2026-12-06 | YouTube source | Transcripts only through paste-in import (D36) | Automated transcript scraping | Terms unclear; paste-in covers it | Manual effort per video | Agreed |
| D21 | 2026-12-06 | Raw grain and identity | One raw doc = one source item `(source_type, external_id)`; snapshots by `content_hash`; mentions keyed on the source item | Mentions keyed on raw row | Edits or re-fetches must not double-count | Superseding logic | Agreed |
| D22 | 2026-12-06 | Extraction cache | `extractions` unique per `(raw_doc, extractor_version)`; candidate key `(extraction_id, item_index)` | Call the LLM on every run | LLM output varies between calls; caching makes replays deterministic and free | Extra table | Agreed |
| D23 | 2026-12-06 | Friend submissions | `submit_suggestion()` SECURITY DEFINER RPC: validate, rate-limit by IP hash, honeypot | Anonymous insert / Edge Function | Only safe server-side path without extra infra | Rate-limit table | Agreed |
| D24 | 2026-12-06 | Writes to `spots` | Admin RPCs only, each logs `spot_events`; overrides in `*_override` columns; derived values in `spot_scores` | Direct updates; separate override table | Audit trail; rebuilds can't wipe human overrides; minimal tables | More functions | Agreed |
| D25 | 2026-12-06 | Location precision gate | Publish only with POI-level geocode or manual pin; non-POI matched by name+area as a suggestion | Trust any geocode | Locality-level coordinates can be about 1 km off | More manual pinning | Agreed |
| D26 | 2026-12-06 | Fame rule | Derived: distinct authors ≥ N (config), human override | Admin-only flag / raw mention count | One chatty author can't make a spot famous | Author hashing needed | Agreed |
| D27 | 2026-12-06 | Dish and price lineage | Stored per mention with `price_kind`; spot values derived | Fields on `spots` | Lineage for every claim; dish price ≠ spend per person | Derivation logic | Agreed |
| D28 | 2026-12-06 | Personal data | Hash authors and IPs at ingest; logged `redact_raw()` is the only exception to append-only | Store raw usernames | Privacy; deletion requests | Small break in raw immutability (logged) | Agreed |
| D29 | 2026-12-06 | Enumerations | Lookup tables (`formats`, `reject_reasons`) | Postgres ENUM types | Values will change (dhaba, street cart, …) | One join | Agreed |
| D30 | 2026-12-06 | Outside watchdog | Free dead-man-switch monitor pinged on each successful run | Checks running on the same cron | The cron is the thing that fails silently | New external service *(choose in S6, needs approval)* | Proposed (S6) |
| D31 | 2026-12-06 | Gemini billing isolation | Gemini key in a separate GCP project with no billing; per-API quota caps on Maps | One project with billing | Budgets only alert; they don't cap spend | Two projects to manage | Agreed |
| D32 | 2026-12-06 | Public read path | Anonymous users read only the `public_spots` view via `get_nearby_spots` | SELECT on `spots` | Closed, stale and merged spots can't leak | One view | Agreed |
| D33 | 2026-12-06 | Region check | Config list of region polygons (KA + TN/Kerala ride areas) | "Inside Karnataka" | Ride routes cross state lines | Polygon config | Agreed |
| D35 | 2026-12-06 | `spot_scores` form | Plain SQL view in v1 | Table rebuilt each run | ~200 spots: always current; no rebuild or concurrency issues | Computed on every read; becomes a materialized view at scale | Proposed |
| D34 | 2026-12-06 | Threshold tuning tool | Measure with `pg_trgm` in local PostGIS | rapidfuzz | Same function as production, so thresholds carry over; one fewer dependency | Needs local Docker | Agreed |
| D36 | 2026-12-06 | Replacement for automated Reddit source (S4) | M3 = paste-in import (text + source URL) for Reddit, YouTube and blogs. Also apply for Reddit API approval; build the M4 adapter only if granted. | Wikivoyage (owner found Bengaluru listings inaccurate); RSS/.json endpoints or scrapers (grey-zone or against the terms) | Self-service API closed; new requests reportedly stopped 2026-10-31 | Ingestion is manually triggered until approval | Agreed |
| D37 | 2026-12-06 | Google rating as a quality floor (owner's idea) | **Soft gate** at approval: live rating by `place_id`; below 4.0 or under 50 reviews needs a written reason; food trucks and street carts exempt; rating never stored | Hard "4+ or excluded" gate; no gate | A hard gate drops hidden gems and doesn't separate value; Google allows caching only `place_id` | One live Enterprise-tier call per approval; `rating_gate` status is our own decision record, not Google content | Agreed |
| D38 | 2026-12-07 | Reference layer ("phone book") | Overture Maps Places (monthly, DuckDB) + OSM (weekly, Overpass); private; history per release | One source only; Nominatim only | S10c: Overture 18,581 places, 19/20 known spots; OSM 7,052, 18/20; only 32% overlap; Smash Guys only in OSM | Two ingest jobs; licence rules (D41) | Agreed |
| D39 | 2026-12-07 | Wording for over-popular places | Mention signal `hype` and label **"Hype"** (worth trying for the experience) | `overrated` signal / negative label | Owner: negative words may hurt loyal customers' feelings | Less critical tone | Agreed |
| D40 | 2026-12-07 | Capturing human-only sources | Bookmarklet ("Send to MustTry") + paste-in for Reddit, Instagram reels, YouTube, blogs | Scraping / unofficial APIs | Every platform guards its data (S4, S9, S10b); a human reading the page is allowed | Manual effort per item | Agreed |
| D41 | 2026-12-07 | OSM licence posture | Public spots keep only name and lat/lon from OSM; OSM IDs and tags private; public typeahead uses Overture only; credit OSM on the map | Publish OSM IDs/tags; treat as share-alike | OSMF Geocoding Guideline: insubstantial extracts have no share-alike impact | Two lookup paths (public vs admin) | Agreed |
| D42 | 2026-12-07 | YouTube Data API | Not used for automation | Scheduled extraction from vlogger descriptions | Policies forbid derived data and combining owners (S9) | Manual capture only | Agreed |
| D43 | 2026-12-07 | Phone-book precision check | Log match rate per run instead of a manual 30-place check now | Manual spot check before building | The phone book is never shown by itself, so its noise can't reach users; the metric measures it continuously | Noise level is unknown until candidates flow | Agreed |
