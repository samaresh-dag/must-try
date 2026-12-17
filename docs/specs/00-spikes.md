# Spec 00: Spikes (M0)

**Goal:** turn every open question into a measured number or a confirmed fact before any build work. Time box: **3–4 sessions**. S5 was settled by D20/D36 and S3b was dropped (D57). Results go into `docs/spikes/00-report.md` and design §10.

**Order matters:** S4 ran first. ✅ Done: automated Reddit is not viable (see [report](../spikes/00-report.md)).

| # | Question | Method | Output |
|---|---|---|---|
| S4 | Reddit Data API terms today, including any deletion-sync duty and the reported 2026-10-31 change | Official Data API terms and wiki | Allowed / not allowed; obligations listed |
| S1 | Gemini model, real free limits, billing isolation | AI Studio rate-limit page; create the key in a separate GCP project with no billing; check which tier it reports; read the free-tier data-use terms | Model in config; RPM/RPD; D13 decided |
| S2 | ✅ Can an LLM pull spots out of threads accurately? | 5 texts the owner pastes in (Reddit threads read in a browser, blog posts, a vlog transcript), hand-labelled; run the extractor | TP/FP/FN per field + 95% Wilson interval; prompt v1; provisional target |
| S3 | ✅ Locate rate | 25 owner-listed spots (target 30): phone book (Overture at the time) and Nominatim, owner-checked | Share located at each step; POI / street / locality hit rates |
| S3b | ~~Matching thresholds~~ Dropped (D57) | ≥ 50 labelled candidate→phone-book pairs and spot↔spot pairs, scored with `pg_trgm similarity()` + `ST_Distance` in local PostGIS | Similarity and radius on **OSM** data (D54) with counts + interval; must reject near-misses like "Sri Someshwaram Cafe" for "Rameshwaram cafe" |
| S5 | ~~YouTube options~~ | Settled by D20/D36: paste-in only | — |
| S6 | ✅ GitHub cron and Supabase keep-alive | GitHub docs: 60-day rule scope, warning email, public-repo minutes. Supabase docs: what counts as activity. Compare free dead-man-switch monitors. | D18, D30 decided |
| S7 | ✅ Google Maps free cap for this billing account | GCP console | Quota value to set |
| S9 | ✅ Automated sources (YouTube API, blog RSS) | Done: neither usable ([report](../spikes/00-report.md)) | D40, D42 |
| S10 | ✅ Phone book: OSM vs Overture vs Foursquare | Done ([report](../spikes/00-report.md)); revisited by S3 | D38 → D44 → D54, D56 |
| S11 | Bookmarklet feasibility | Try a prefilled-form bookmarklet on reddit.com and instagram.com, desktop and mobile; check the share-target alternative for mobile | Works / limits recorded |
| S8 | ✅ Places `rating` SKU tier and free cap | Places data-fields page + console | Quota for the rating gate |

**Not in scope:** production code. Spike scripts live in `spikes/` and are not reused as-is.

**Dependencies to approve before starting:** `google-genai` (Gemini SDK), `httpx` (HTTP), `psycopg` (Postgres). Local tool: Docker with the `postgis/postgis` image (used for S3).
