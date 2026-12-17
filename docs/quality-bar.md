# Quality Bar

A spec is **done** only when every box in its section *and* the global section is ticked. Values marked *(config)* live in `pipeline/config.yaml`. Values marked *(set in 00)* come from spike measurements and are **provisional**: they are re-measured in spec 08 when more data exists.

## Global (every spec)

- [ ] Unit tests pass; data tests run against a `postgis/postgis` container in CI
- [ ] CI green on the pushed commit; any failed check exits non-zero
- [ ] **Idempotency test:** running each job twice leaves the same row counts and the same checksum over **business columns** (columns listed in `tests.checksum_exclude`, e.g. `run_id`, `computed_at`, `fetched_at`, are excluded). `pipeline_runs` and `check_results` are append-only and excluded by design.
- [ ] No secret, `.env` file or data dump committed (CI secret scan)
- [ ] No threshold or limit hard-coded: ruff `PLR2004` (magic-value comparison) is enabled in CI, and a test checks that every config key the code reads exists in `config.yaml`
- [ ] Decision log updated for every non-obvious choice
- [ ] Second-AI review against this bar; findings fixed or explained
- [ ] Walkthrough written (picture → one example → proof → soundbite)

## 00: Spikes
- [ ] S4 (Reddit terms) finished **before** S2 fetches any Reddit data
- [ ] Every ⚠️ row in design §10 is either ✅ with a source link, or turned into a stated risk
- [x] Gemini: provisional model chosen; key's project has **no billing** and runs on the free tier (S1). RPM/RPD not recorded (D51)
- [x] Extraction measured on 5 threads (hand-labelled). Report counts (TP/FP/FN) per field plus a 95% Wilson interval. Targets labelled provisional. (S2, D53)
- [x] Locate rate measured on 25 owner-listed spots (target was 30; the owner listed 25) (S3)
- [x] ~~Dedupe: ≥ 50 labelled pairs~~ Dropped (D57): the admin confirms every pin and merge; defaults set from S3, match rate logged per run
- [x] Places `rating` SKU and free cap confirmed from Google's pricing pages (S8); quotas are set in the console in spec 05
- [x] D13, D18, D30 moved to Agreed or changed (D52 added)

## 01: Schema
- [ ] Migrations apply from scratch in CI; re-applying them is harmless
- [ ] Constraints tested: `reject_reason` NOT NULL when rejected; `spots.location` NOT NULL; format and reason foreign keys to lookup tables
- [ ] **Raw append-only enforced:** UPDATE and DELETE on `raw_documents` fail for every role except through `redact_raw()`, which writes a log row (tested)
- [ ] RLS tested as `anon`: SELECT on any table except `public_spots` is denied; INSERT is denied everywhere; only `get_nearby_spots` and `submit_suggestion` can be executed (the ODbL CSV is built in the browser from `public_spots`, so it adds nothing here)
- [ ] **Redaction reaches every copy:** after `redact_raw()`, the original text and any friend-sent location appear in no table (search test across raw, extractions, candidates incl. `hint_*`, and mentions)
- [ ] Every `*_override` column has a derived partner with the same name stem and type (catalog test)
- [ ] `public_spots` excludes closed, merged and stale spots (fixture with one of each)
- [ ] `get_nearby_spots` returns correct order and distances on a 10-row fixture (Asha Tiffins and Bob's Bar included)
- [ ] `EXPLAIN` shows the GiST index used
- [ ] **Backup (D52):** weekly job produces an encrypted dump; `pg_dump` major version ≥ the server's (checked with `select version()`); a CI job decrypts it, restores it into a scratch Postgres and row counts match the source

## 02a: CLI ingest (M1)
- [ ] `ingest manual` writes raw → candidates only; never `spots`
- [ ] Geocoder: ≤ 1 req/s (tested with a fake clock), custom User-Agent, every result cached; records `nominatim_precision`; a miss gives `nominatim_lat/lon = NULL`, not an error
- [ ] Ingesting the same file twice creates no new raw docs or candidates
- [ ] Ingesting an edited entry creates a new snapshot and supersedes the old undecided candidate

## 03: Quality gate
- [ ] Each row check has a pass and a fail unit test
- [ ] Batch gate: a fixture above the failure threshold *(config)* marks the run `failed` and its candidates `quarantined`; they never show in the queue
- [ ] **Replay after failure (retry):** a fake extractor fails, then succeeds. The `error` extractions are retried and the candidates leave quarantine, with no duplicates.
- [ ] **Replay after failure (new version):** bumping `extractor_version` moves old candidates to `superseded` and creates new ones; mentions are not duplicated
- [ ] Only `status='ok'` extractions are reused; `error` rows stop retrying after `extract.max_attempts`
- [ ] RLS tested as a logged-in non-admin: admin RPCs are refused
- [ ] The pipeline never changes a human-decided candidate (`approved`, `merged`, admin-`rejected`) (tested)
- [ ] Every run writes `pipeline_runs` plus one `check_results` row per check, failed runs included
- [ ] Approve is atomic (`spots` + `spot_mentions` + `spot_events`, or nothing); approving twice changes nothing (tested)
- [ ] `approve_new` requires an explicit location choice (phone-book or Nominatim proposal at POI precision, friend hint, or admin pin), stores it as `location_method` and logs it; locality-level points are refused (D55). A 2-match fixture gives two proposals and no automatic choice (tested)
- [ ] `reject` requires a reason; `not_must_try` exists in `reject_reasons`
- [ ] Rating soft gate: a non-exempt format below `min_rating`/`min_reviews` can't be approved without `rating_gate_reason`; exempt formats skip it (tested with a fake rating provider)
- [ ] No column anywhere stores a Google rating or review count (schema catalog test)
- [ ] A replay with a new `extractor_version` creates no duplicate mentions (tested with a fake extractor)

## 10: Phone book (reference layer)
- [ ] Loading the same OSM snapshot twice changes nothing (row counts + business checksum); `ref_loads` records both attempts
- [ ] **Load gate:** a truncated fixture (e.g. 50% of rows) fails the gate, changes **0** rows in `ref_places`, writes `ref_loads.status='rejected'` and `check_results`, and exits non-zero
- [ ] A region whose `osm_base` is older than its latest published one is refused
- [ ] History: a two-snapshot fixture gives the right new / changed (name, move > `ref.move_threshold_m`, status, category) / dropped rows with `valid_from_load/valid_to_load`; a node redrawn as a way shows as drop + new and flags, never closes
- [ ] **Watch:** in a two-snapshot fixture where a linked place is dropped and another becomes `disused:amenity=restaurant`, exactly 2 `ref_flag` events are written; a re-run writes 0 more; `spots` is unchanged
- [ ] A node redrawn as a way (same name, < `ref.move_threshold_m`) yields a re-link **proposal**; `relink_ref` changes the link and logs it (test)
- [ ] Snapshot read is bounded: one Overpass query per region, peak RSS ≤ `ref.max_rss_mb` (default 512), measured **on a GitHub Actions runner**; Overpass errors, HTTP 200 with a `remark`, a missing `osm_base`, or a missing region each fail the run loudly with 0 rows changed (fixtures); overlapping bboxes give no duplicate rows; the gate runs per region (a fixture where one small region comes back empty fails); the artifact is encrypted and only its hash is stored
- [ ] `anon` can't SELECT `ref_places` or `ref_loads` and can EXECUTE no function that reads them (RLS + catalog test)
- [ ] **"Public" defined:** the columns of `public_spots`, the outputs of `get_nearby_spots`, and the spot-locations export. A catalog test checks none is an OSM ID, OSM tag or ref key
- [ ] **ODbL export (D56):** the browser-built CSV has exactly name, lat, lon for the spots in `public_spots`, plus the ODbL notice and OSM attribution (unit test in `web/src/data/`)
- [ ] Matching only **proposes**: no candidate gets a final location without an admin choice (test)
- [ ] First load publishes without a delta check (logged); `ref publish <load_id> --force --reason` publishes a gated-out load and records the reason
- [ ] Match rate and miss rate logged per run in `check_results`

## 02b: Friend form
- [ ] Only path in is `submit_suggestion()`; the request is validated server-side (lengths, required fields, region)
- [ ] The 6th submission within an hour from one IP is refused *(config)*. The trusted IP header is documented, and the limit is labelled best effort. A filled honeypot → stored as rejected with reason `spam`
- [ ] Location is optional. If given, it comes only from browser geolocation or a pin on the OSM-tile map, is stored as `hint_*` with its method, and is never published without an admin choice (test). The mini-map shows "© OpenStreetMap contributors" (test). The form tells friends not to copy coordinates from Google Maps
- [ ] No plain IPs or emails stored anywhere (schema check + test)
- [ ] Text with `<script>` is shown escaped in the admin UI (test)

## 04: Value score
- [ ] Formula and fame rule written in the spec with `score_version`
- [ ] NULL below `value.min_evidence` *(config)*; tested to never default to 0 or "good"
- [ ] `avg_spend_inr_derived` uses `per_person` prices only (test with a dish-price-only spot → NULL)
- [ ] Fame counts distinct authors: 5 mentions from 1 author ≠ famous (test)
- [ ] `spot_scores` is a view; reading it never changes `*_override` columns; `public_spots` prefers the override (test)
- [ ] Friend and admin mentions (author_hash NULL) don't count toward fame (test)
- [ ] Hype counts distinct public authors: 1 author with 5 hype mentions → not Hype; overridden fame → Hype follows the effective fame (tests)
- [ ] Hidden gem: a friend-only spot (fame NULL) → "Hidden gem" (fixture); label combinations match design §3b
- [ ] `recheck_flag` raised when the not-worth-it author share crosses the threshold; never visible in any public output (test)
- [ ] No public label or UI string contains negative words ("overrated", "not worth") (string test). Fixture: Rameshwaram-like spot → "Famous · Hype"
- [ ] On the fixture, Asha Tiffins scores above Bob's Bar

## 05: Radar UI
- [ ] LCP ≤ 2.5 s on the Lighthouse **mobile** preset, median of 3 runs (report attached)
- [ ] Card shows the label, dishes, price (or "price unknown"), last evidence date, and an "Open in Google Maps" link
- [ ] Header shows "data refreshed N days ago"
- [ ] Maps key locked to the site; per-API daily quota set (console screenshot)
- [ ] Location permission denied → area search still works
- [ ] Map shows "© OpenStreetMap contributors" and links the ODbL spot-locations download

## 06: Admin UI
- [ ] Only allowlisted emails can open `/admin` (tested with a non-admin account)
- [ ] Every action goes through the spec 01 RPCs; each writes `spot_events` (test)
- [ ] Merge view shows both records side by side; after a merge, mention count = distinct source items (test)
- [ ] Pin accepts only phone GPS, a pin on the OSM-tile map, or pasted openstreetmap.org coordinates; stored as `admin_gps` / `admin_pin` / `osm_coords`. The pin map shows "© OpenStreetMap contributors" (test)

## 07: Freshness and watchdog
- [ ] Spots past `freshness.hide_after_days[format]` are hidden, still in the DB, and come back after `reconfirm`
- [ ] Keep-alive API call runs as the last step of the daily job, at an odd minute (D18)
- [ ] Outside watchdog alerts when no successful run arrives within N days *(config)*. Tested by skipping a ping.

## 08: Capture import (bookmarklet + paste-in) / 09: Reddit API adapter (conditional)
- [ ] 08: bookmarklet opens `/admin/import` **behind the admin login** with the page URL only; the selected text is sent by form POST (or `postMessage`), **never in the URL**; it holds no token or secret; it never fetches anything by itself
- [ ] 08: tested on reddit.com and instagram.com in desktop and mobile browsers (result recorded, including any CSP or in-app limits)
- [ ] 08: source URL required and normalised; pasting the same item twice creates nothing new; an optional author handle is stored only as a hash
- [ ] 09: built only if Reddit approves access; deleted or removed items are redacted within 48 h *(config)* (tested with a fake API)
- [ ] Reads page by page: peak RSS on a 100-thread backfill ≤ 1.2× peak on 10 threads
- [ ] Every candidate's evidence appears word for word in its raw text (automatic check)
- [ ] Precision ≥ provisional target on a held-out labelled set; target re-measured and logged
- [ ] Backfill of a date range is safe to re-run; the extraction cache prevents repeat LLM calls (call count asserted)
- [ ] Authors stored only as `author_hash`
