# Spec 00: Spikes (M0)

**Goal:** turn every open question into a measured number or a confirmed fact before any build work. Time box: **3–4 sessions**. S3b and S5 may run alongside spec 01. Results go into `docs/spikes/00-report.md` and design §10.

**Order matters:** S4 runs before S2 (don't fetch Reddit data before confirming it's allowed).

| # | Question | Method | Output |
|---|---|---|---|
| S4 | Reddit Data API terms today, including any deletion-sync duty and the reported 2026-10-31 change | Official Data API terms and wiki | Allowed / not allowed; obligations listed |
| S1 | Gemini model, real free limits, billing isolation | AI Studio rate-limit page; create the key in a separate GCP project with no billing; check which tier it reports; read the free-tier data-use terms | Model in config; RPM/RPD; D13 decided |
| S2 | Can an LLM pull spots out of threads accurately? | 5 threads (only if S4 allows), hand-label, run the extractor | TP/FP/FN per field + 95% Wilson interval; prompt v1; provisional target |
| S3 | Nominatim precision for Indian eateries | ≥ 30 known Bengaluru spots | POI / street / locality hit rates |
| S3b | Dedupe thresholds | ≥ 50 labelled pairs (OSM eateries + S2 output), scored with `pg_trgm similarity()` + `ST_Distance` in local PostGIS | Similarity and radius with counts + interval |
| S5 | YouTube options | Developer policies on captions; test pasting a transcript in by hand | D20 decided |
| S6 | GitHub cron and Supabase keep-alive | GitHub docs: 60-day rule scope, warning email, public-repo minutes. Supabase docs: what counts as activity. Compare free dead-man-switch monitors. | D18, D30 decided |
| S7 | Google Maps free cap for this billing account | GCP console | Quota value to set |

**Not in scope:** production code. Spike scripts live in `spikes/` and are not reused as-is.

**Dependencies to approve before starting:** `google-genai` (Gemini SDK), `httpx` (HTTP), `psycopg` (Postgres). Local tool: Docker with the `postgis/postgis` image (for S3b).
