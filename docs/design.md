# MustTry: Design Doc (v1)

> Status: **Draft for approval** (rev 4: Overture-only phone book, friend place picker, only worthy places, review R3 fixes) · Date: 2026-12-09 · Decisions: [decisions.md](decisions.md) · Done criteria: [quality-bar.md](quality-bar.md) · Plan: [milestones.md](milestones.md)
>
> Numbers in `code` with a config key (e.g. `dedupe.radius_m = 150`) are **defaults in `pipeline/config.yaml`**, not fixed values. Spike 00 measures the important ones.

## 1. Problem

Tourists eat at a generic Udupi restaurant because they don't know that **Asha Tiffins**, 300 m away, is famous *and* great value. Map apps rank places by star rating and number of reviews. They don't answer:

- *Is it worth the money?* (Bob's Bar is famous but pricey; Asha Tiffins is famous **and** cheap.)
- *What should I order?* (Asha Tiffins: masala dosa.)
- *What about the unlisted food truck or dhaba that beats both?*

**MustTry** is a trusted local friend in an app. Open it anywhere and it shows the must-try spots near you, tagged by **fame**, **value for money** and **format**, with the dishes to order.

## 2. Goals

| Goal | v1 means |
|---|---|
| **Primary:** data-engineering portfolio piece | A pipeline that is safe to re-run, keeps the raw data it was given, has a batch-level quality gate, keeps lineage for every claim, and has tests and CI |
| **Secondary:** real use by me and friends | "Near me" map for Bengaluru and weekend ride regions |
| Can grow into a product | Layers kept separate and settings in config, so v2 (public app, along-the-route search) is a change, not a rewrite |
| ₹0 running cost | Free tiers only. Billable APIs get hard quotas, and Gemini runs in a project with no billing (D31) |

**Not in v1:**
- Public sign-ups
- Native mobile app
- Along-the-route search
- "Open now" filtering
- BigQuery analytics
- Publishing without human approval

## 3. Architecture

```mermaid
flowchart LR
  subgraph Sources
    M[Admin CLI / form]
    F[Friend form<br/>via submit_suggestion RPC]
    B[Bookmarklet + paste-in<br/>M3: Reddit, reels, videos, blogs]
    R[Reddit API<br/>M4, only if approved]
  end

  subgraph Ref["Phone book (reference layer)"]
    OV[Overture monthly release<br/>DuckDB over S3]
    RL{Stage + load gate<br/>row count, drop rate}
    REF[(ref_places<br/>history per release)]
  end

  subgraph Pipeline["Pipeline (Python, GitHub Actions cron)"]
    RAW[(raw_documents<br/>append-only, PII hashed)]
    EX[(extractions<br/>cached per raw doc + version)]
    GEO[Locate<br/>friend's pick / phone book → Nominatim → pin]
    CHK{Row checks<br/>+ batch gate}
    MT[Match to spot<br/>pg_trgm + PostGIS]
  end

  subgraph DB["Supabase Postgres + PostGIS"]
    CAND[(candidates<br/>pending / rejected /<br/>quarantined / superseded)]
    SPOT[(spots)]
    EVT[(spot_events<br/>audit of every write)]
    MEN[(spot_mentions<br/>one per source item)]
    SC[[spot_scores view<br/>derived, always current]]
    PUB[[public_spots view<br/>override over derived;<br/>active + fresh only]]
    RUNS[(pipeline_runs<br/>+ check_results)]
  end

  ADMIN[/admin RPCs<br/>approve, override, merge,<br/>pin, reconfirm, close/]
  WEB[Near-me map]
  WD[Outside watchdog<br/>dead-man switch]

  M & F & B & R --> RAW --> EX --> GEO --> CHK --> MT --> CAND
  OV --> RL --> REF --> GEO
  REF -. search_places .-> F
  CAND --> ADMIN --> SPOT
  ADMIN --> EVT
  ADMIN --> MEN --> SC --> PUB
  SPOT --> PUB --> WEB
  Pipeline -. every run .-> RUNS
  Pipeline -. ping on success .-> WD
```

### How Write-Audit-Publish (WAP) works here, stated precisely

| Stage | What it is | What it guarantees |
|---|---|---|
| **Write** | Raw docs, extractions and candidates are written, tagged with `run_id` | Nothing is visible to the public yet |
| **Audit (automatic)** | Row checks set `status='rejected'` with a reason. The **batch gate** compares run-level metrics (e.g. extraction schema failure rate, reject rate) to thresholds. A failed gate marks the run `failed` and its candidates `quarantined`. | A bad load never reaches the queue |
| **Audit (human)** | `/admin` approval of `pending` candidates | No unreviewed spot goes live |
| **Publish** | A transactional promote per candidate: `spots` + `spot_mentions` + `spot_events` in one transaction. `spot_scores` is a view, so it reflects the change immediately. | All-or-nothing per approval |

**The public reads only the `public_spots` view** (through `get_nearby_spots`), never the tables.

## 3b. What reaches the map, and what never does

The phone book (~18.6k Overture food places in Bengaluru, D44) is **never shown on the map**. It helps us **locate, tell apart and watch** places. A place reaches the map only when **a person vouches for it** (you, a friend, or a pasted thread, reel or video) **and you approve it as worth trying** (D45). Unworthy suggestions are rejected with the reason `not_must_try`, so they never appear.

```
 PHONE BOOK (private)                MUST-TRY SIGNAL (people)                  MAP
 Asha Tiffins            ◄─ match ── "pudi dosa, worth the walk"   ── approve ──► Famous · Best value
 Babai Tiffins (HSR)     ◄─ match ── friend: "best tiffin on HSR"  ── approve ──► Hidden gem · Best value
 The Rameshwaram Cafe    ◄─ match ── reel: "go once for the buzz"  ── approve ──► Famous · Hype
 Srinidhi Sagar (×10)        nobody vouches ────────────────────────────────────► never shown
 112 × "…Udupi…"             nobody vouches ────────────────────────────────────► never shown
```

The phone book's three jobs:
1. **Locate:** exact coordinates for a vouched place (fixes Nominatim's locality-only results).
2. **Tell apart:** 10 "Srinidhi Sagar"s, 4 Babai places. Matching uses name **and** distance.
3. **Watch:** a later release marking a place closed flags the spot for you to re-check.

It also powers the **place picker**: a friend types "Babai", sees up to 5 nearby matches on a mini-map, and picks the right branch (D46). If the place isn't listed (food trucks, new spots), they drop a pin or use their current location.

**Labels** are worked out from derived and override values (§5), never stored:

"Effective" means `COALESCE(override, derived)`. Only approved (worth-trying) spots get labels at all.

| Label | Rule (thresholds in config) | NULL handling |
|---|---|---|
| **Famous** | effective `is_famous = true` | — |
| **Hidden gem** | `COALESCE(effective is_famous, false) = false` and ≥ 1 approved mention | NULL fame counts as "not famous" **at the label layer only**; the stored value stays NULL |
| **Best value** | effective `value_score ≥ value.best_min` | NULL score → no value label ("value unknown") |
| **Pricey** | effective `value_score ≤ value.pricey_max` (a factual price signal, e.g. Bob's Bar) | as above |
| **Hype** | effective `is_hype = true` (rule in §5: famous and enough distinct authors call it a buzz/experience place). Means "worth trying for the experience" (D39) | — |

**Combinations:** one fame label (Famous or Hidden gem), at most one value label, plus Hype. For example, "Famous · Pricey · Hype" is allowed. The public UI never shows "not worth it", "overrated" or similar words (D39, D45).

## 4. Follow one example through the flow

You paste a Reddit comment (published 2026-11-20) into the `/admin` import form: *"Skip the Udupi place, Asha Tiffins 300m away, pudi masala dosa ₹60, totally worth it."*

1. **Raw.** One raw doc is one **source item**, here one pasted comment, identified by its permalink. The username you type in is replaced by a salted hash.
   ```
   raw_documents(source_type='paste', external_id='reddit.com/r/bangalore/comments/x/_/abc', content_hash='9f2…',
                 author_hash='a7c…', source_published_at='2026-11-20T…+05:30')
   ```
   Same content again: no new row. The comment is later edited: a new row with a new `content_hash` (a new snapshot), and the old row is kept.

2. **Extract (cached).** The LLM is called once per `(raw_document_id, extractor_version)`. A re-run reads the stored output and doesn't call the LLM again, so replays are deterministic. Only `status='ok'` rows count as cached. Errors (429, outage, invalid JSON) are retried on the next run.
   ```
   extractions(raw_document_id=7, extractor_version='gemini-x@prompt-v1', output=[
     {name:'Asha Tiffins', area:'Brookefield', dishes:['Pudi Masala Dosa'],
      price_inr:60, price_kind:'dish', value_signal:'worth_it',
      evidence:'Asha Tiffins 300m away, pudi masala dosa ₹60, totally worth it'}])
   ```

3. **Locate and row checks.** Inside the Brookefield area (from the `areas` config), the phone book has exactly **one** Overture place whose name passes the `pg_trgm` threshold, with confidence ≥ `ref.min_confidence`. So the candidate takes its coordinates: `geocode_precision='poi'`, `location_method='ref_overture'`. (Several matches, or low confidence → a suggestion you resolve in `/admin`. A friend's own pick skips this step.) If the phone book had no match, Nominatim is tried next; if that only finds the locality, you drop a GPS pin. The row checks pass: the evidence appears word for word in the raw text, the point is inside a configured region (`checks.regions`), and the price is within `checks.price_inr = [10, 5000]`.

4. **Match.** Within `dedupe.radius_m` of the point there is a live spot with a similar name (`pg_trgm`), `spot_id=42`, so this is a **spatial match**. (Without a precise point it would be a name+area *suggestion* only.) You confirm it in `/admin`. Candidate key: `(extraction_id, item_index)`. A re-run updates this row and never creates another.

5. **Approve and score.** You confirm the match.
   - The mention is upserted on the source item: `spot_mentions(spot 42, paste, <permalink>)`. An edited comment updates this row; it doesn't add a second one.
   - `spot_events` logs `approve_match`.
   - The `spot_scores` view now sees 4 distinct authors ≥ `fame.min_distinct_authors = 3`, so the spot counts as famous. The value score is high.
   - The map shows **"Famous · Best value · Pudi masala dosa · last evidence 16 days ago"**.

## 5. Data model (finalised in spec 01)

```mermaid
erDiagram
  raw_documents ||--o{ extractions : "extracted (per version)"
  extractions ||--o{ candidates : "one per item"
  pipeline_runs ||--o{ candidates : "last touched by"
  pipeline_runs ||--o{ check_results : logs
  candidates }o--o| spots : "matched / approved as"
  spots ||--o{ spot_mentions : has
  spots ||--o{ spot_events : "audit log"
  spots ||--|| spot_scores : derived
  spots }o--o| spots : "merged_into"
```

### Identity and idempotency (the core rules)

| Concept | Key | Why |
|---|---|---|
| **Source item** (the smallest addressable piece) | `(source_type, external_id)`. Paste import: the normalised source URL (permalink, video URL), which is required; Reddit API (if approved): comment/post id; friend form: UUID created by the server | Stable across edits and re-pastes |
| Raw snapshot | unique `(source_type, external_id, content_hash)` | An edit is a new snapshot; identical content never creates a second row |
| Extraction | unique `(raw_document_id, extractor_version)` | The LLM runs once per version, so replays are deterministic |
| Candidate | unique `(extraction_id, item_index)` | Stable because extractions are stored |
| Mention | PK `(spot_id, source_type, external_id)` | Editing a comment or changing the prompt version can't double-count |
| Reference place | Natural key `(ref_source, ref_source_id)`; history rows keyed `(ref_source, ref_source_id, valid_from_release)` | Overture IDs looked stable across **one** release pair (97.9% of Oct→Nov 2026 Bengaluru food IDs persist, 0 re-IDs; S10d). Candidates and spots store the **natural key**, never a version row id, so links survive changes. |

**Superseding:** when a newer snapshot or a newer `extractor_version` produces candidates for the same source item, the older undecided candidates go to `status='superseded'`.

**Re-runs after a failed run:** the pipeline may change a candidate only while it is `pending`, `quarantined` or auto-`rejected`. Human decisions (`approved`, `merged`, admin-`rejected`) are never overwritten.

**Recovering a quarantined batch.** Raw data is immutable, so the input itself can't be "fixed". There are two ways out:
1. **Retry:** the failure was transient, so the next run retries the `error` extractions.
2. **New version:** the prompt or parser was wrong, so bump `extractor_version`. Old candidates move to `superseded` and new ones are created.

Either way, the batch gate runs again before anything leaves quarantine.

### Tables

| Table | Layer | Key columns | Rules |
|---|---|---|---|
| `raw_documents` | Raw | `source_type, external_id, content_hash, payload jsonb (PII-redacted), author_hash, source_published_at timestamptz, fetched_at` | **Append-only, enforced:** UPDATE and DELETE revoked. The one exception is the `redact_raw()` function, and every use is logged. |
| `extractions` | Raw/derived | `raw_document_id, extractor_version, output jsonb, status (ok/error), error, attempts` | Cache of LLM output, one row per version. Only `ok` rows are cached; `error` rows are retried up to `extract.max_attempts` (config). |
| `pipeline_runs` | Ops | `run_id, job, git_sha, config jsonb, started_at, finished_at, status, counts jsonb` | One row per run, failed runs included |
| `check_results` | Ops | `run_id, check_name, level (row/batch), status, observed, threshold` | Every check logged, pass or fail |
| `ref_loads` | Reference ops | `ref_source, release, artifact_hash, row_count, dropped_count, status (staged/published/rejected), run_id` | One row per attempted load. A release older than the latest published one is refused. |
| `ref_places` | Reference | `ref_source ('overture' in v1), ref_source_id, name, area, lat, lon, category, operating_status, confidence, valid_from_release, valid_to_release, is_current, is_dropped` | Type-2 history (SCD2). **A change** = normalised name differs, **or** moved > `ref.move_threshold_m` (default 50), **or** `operating_status` or `category` differs. **Dropped** (ID missing from a release) = `valid_to_release` set, `is_current=false`, `is_dropped=true`. Not readable by `anon`; reached only through `search_places()` (§7). |
| `candidates` | Staging | spot fields + `ref_source, ref_source_id` (nullable), `run_id, geocode_precision, location_method (ref_overture/friend_pick/nominatim/gps_device/osm_manual), status, reject_reason → reject_reasons, matched_spot_id, match_method (spatial/name_area)` | `reject_reason` NOT NULL when `status='rejected'` |
| `spots` | Live | `name, area_name, landmark_hint, location NOT NULL, location_method, format → formats, status (active/closed/moved), closed_at, merged_into_spot_id, last_reconfirmed_at, ref_source, ref_source_id (private: not in `public_spots`), google_place_id, rating_gate (passed/overridden/exempt), rating_gate_reason, *_override columns`. **No Google rating column, by design** (D37). | Written **only** by admin RPCs (§6) |
| `spot_mentions` | Live | PK above, plus `raw_document_id` (latest snapshot), `author_hash, dishes[], price_inr, price_kind (dish/per_person), value_signal (worth_it/not_worth_it/neutral), is_hype bool, evidence_snippet, source_published_at` | Lineage for every claim |
| `spot_events` | Audit | `event_id, spot_id, action, actor, before jsonb, after jsonb, reason, at` | Append-only; one row per write to `spots` **or** per flag |
| `spot_scores` | Derived (**view** in v1) | `spot_id, value_score_derived, is_famous_derived, is_hype_derived, recheck_flag, dishes_derived[], avg_spend_inr_derived, n_mentions, n_distinct_authors, last_evidence_at, score_version` | Plain SQL view: always current, nothing to rebuild. **Never** holds overrides (D35). |
| `formats`, `reject_reasons` | Lookup | `code, label, active` | Lookup tables, not Postgres ENUMs, so new values need no migration (D29) |
| `submission_limits` | Ops | `ip_hash, window_start, count` | Rate limiting for the friend form; rows expire |
| `admin_users` | Auth | `email` | Allowlist |

**Formats (starting set):** `tiffin, darshini, restaurant, dhaba, food_truck, street_cart, bakery_sweets, bar_cafe`.

### Derived vs override (who wins)

```
public value shown = COALESCE(spots.<field>_override, spot_scores.<field>_derived)
```

- Each override has a derived partner with the **same name stem and type**: `is_famous_override`/`is_famous_derived` (bool), `is_hype_override`/`is_hype_derived` (bool), `value_score_override`/`value_score_derived` (numeric 0–1), `dishes_override`/`dishes_derived` (text[]), `avg_spend_inr_override`/`avg_spend_inr_derived` (int).
- The pipeline never writes override columns. Admins never write `spot_scores`. A rebuild therefore can't wipe a human override.

**Derivation rules** (versioned by `score_version`, thresholds in config):

| Field | Rule | Unknown means |
|---|---|---|
| `is_famous_derived` | `n_distinct_authors ≥ fame.min_distinct_authors` (default 3), counted across distinct threads. Friend and admin mentions have `author_hash = NULL` and **don't count toward fame**. Fame comes from independent public sources or an admin override. | NULL if no public mentions |
| `is_hype_derived` | Effective fame is true, **and** distinct public authors with `is_hype` ÷ distinct public authors ≥ `hype.min_share` (default 0.4), **and** ≥ `hype.min_authors` (default 2) such authors. Friend and admin mentions don't count (same as fame). | Fame false → **false**. Fame NULL → NULL. |
| `recheck_flag` | Distinct public authors saying `not_worth_it` ÷ distinct public authors ≥ `worth.recheck_share` (default 0.5), with ≥ `worth.recheck_min_authors` (default 2) | Never shown publicly; puts the spot in your re-check queue (D45) |
| `avg_spend_inr_derived` | Median of `per_person` prices only; dish prices are never used here | NULL, shown as "price unknown" |
| `dishes_derived` | Top `dishes.max = 3` dishes by number of distinct authors mentioning them | Empty list |
| `value_score_derived` | Defined in spec 04 (price vs regional median for the same format, plus the share of `worth_it` signals) | NULL below `value.min_evidence`, shown as "value unknown" |
| `last_evidence_at` | `GREATEST(max(mention.source_published_at), spots.last_reconfirmed_at)` | NULL |

**Honest NULLs:** a missing price, score or fame value is NULL and is shown as "unknown". It never becomes 0 or a default label.

## 6. Every write path into `spots`

Every write path is an admin-only SECURITY DEFINER function (it runs with the function owner's rights, after checking the caller is an admin). Each one runs in a single transaction and writes a `spot_events` row. The one exception is `flag_ref_change`: a system job running as its own `ref_job` role, which writes a `spot_events` flag but never changes `spots`.

| Action | Effect | Guard |
|---|---|---|
| `approve_new(candidate)` | Insert spot + mention | Only for places you judge **worth trying** (D45). Refused unless `geocode_precision='poi'` (from a unique, confident phone-book match) or `location_method IN ('friend_pick','gps_device','osm_manual')`. **Rating soft gate (D37):** formats in `rating_gate.exempt_formats` (food_truck, street_cart) → `exempt`. Otherwise the admin UI fetches the Google rating live by `place_id`. If `rating ≥ rating_gate.min_rating (4.0)` and `reviews ≥ rating_gate.min_reviews (50)` → `passed`; else approval needs a `rating_gate_reason` → `overridden`. The rating itself is never stored. |
| `approve_match(candidate, spot)` | Upsert mention only | Approving the same candidate twice does nothing |
| `override(spot, field, value, reason)` | Set the `*_override` column | Reason required |
| `pin(spot_or_candidate, lat, lng, method)` | Set location | `method` is phone GPS or coordinates copied from openstreetmap.org. Never a click on Google tiles (D7). |
| `reconfirm(spot)` | Set `last_reconfirmed_at = now()` | — |
| `close(spot, status, reason)` | `status = closed/moved`, `closed_at` | Never deleted |
| `reject(candidate, reason)` | Candidate → `rejected` | Reason required, e.g. `not_must_try`, `duplicate`, `spam`, `out_of_region` |
| `flag_ref_change(spot, ref change)` | **No change to `spots`**; writes `spot_events(action='ref_flag')` and adds the spot to your re-check queue | System job. A linked phone-book place that was **dropped or marked closed** flags the spot. It never auto-closes. A re-run for the same release adds no second flag. |
| `merge(loser, winner)` | Set `loser.merged_into_spot_id`, re-point mentions (on a primary-key clash, keep the newer evidence) | Shows both records side by side first; mention count after the merge = distinct source items |

## 7. Other rules

| Rule | How |
|---|---|
| **Friend submissions** | Anonymous users can call only `submit_suggestion()`. It validates the fields, limits submissions per IP hash (`friend_form.max_per_hour = 5`), checks a hidden honeypot field, creates the `external_id` UUID, and writes to raw. It returns nothing internal. The IP limit is **best effort**: inside an RPC the IP comes from forwarded headers, and spec 02b checks which header Supabase trusts. Cloudflare Turnstile is the fallback. |
| **Row Level Security (RLS)** | Anonymous users: EXECUTE on `get_nearby_spots`, `submit_suggestion` and `search_places`; SELECT on `public_spots`. Everything else is denied. Admins use the RPCs. |
| **Geocoding precision** | `geocode_precision ∈ {poi, street, locality, none}`. Spatial matching only at `poi`. Otherwise match by name + area, shown as a suggestion only. |
| **Freshness** | Hidden from the map when `now() − last_evidence_at > freshness.hide_after_days[format]` (defaults: trucks and street carts 60, others 365). Closed spots are hidden right away. Never deleted. |
| **Time** | All timestamps are `timestamptz`, stored in UTC and shown in Asia/Kolkata. Meal slots: `breakfast, lunch, snacks, dinner, late_night`. Used as a filter only; v1 doesn't promise "open now". |
| **Regions** | `checks.regions`: a list of polygons (Karnataka, plus Tamil Nadu and Kerala ride areas such as Ooty and Wayanad), each with a list of known area names. **With a point:** test the point against the polygons. **Without a point, or at locality precision:** the area text must match a known area name. **No match:** the candidate goes to the queue flagged `region_unverified`; it is not auto-rejected. |
| **Licence and attribution** | Phone book: Overture (CDLA-Permissive-2.0 / Apache-2.0 / CC0 per source). OSM reaches us only per spot, through Nominatim lookups and pasted OSM coordinates: **only per-spot name and lat/lon from OSM are public**, OSM IDs and tags never are, and no OSM extract is stored or redistributed. This is **our reading** of the [OSMF Geocoding Guideline](https://osmfoundation.org/wiki/Licence/Community_Guidelines/Geocoding_-_Guideline), not legal advice. The map credits "© OpenStreetMap contributors" and Overture Maps. (D41) |
| **Place picker (`search_places`)** | Anonymous RPC over current Overture `ref_places`: query ≥ `picker.min_chars` (3) characters, near a point or area, returns ≤ `picker.max_results` (5) rows of Overture ID, name, area and point for a mini-map (open licence). Rate-limited **separately** from the form: `picker.max_per_minute` (default 30) per IP hash, with a 300 ms client debounce; the RPC writes its own minute bucket in `submission_limits`. The friend's pick sets `location_method='friend_pick'` and the natural key; `submit_suggestion` re-checks that the ID exists in current `ref_places`. "Not listed" → drop a pin or use current location (D46). |
| **Reference loads (WAP for the phone book)** | Download the release's regional rows to a local Parquet artifact (hashed, kept as a GitHub Actions artifact, not in Supabase) → load into a staging table → **gate**: row count within `ref.max_delta_pct` (default 10%) of the last published load, and dropped IDs ≤ `ref.max_drop_pct` (default 5%) → swap into `ref_places` in one transaction. A failed gate changes 0 rows, writes `ref_loads.status='rejected'` and `check_results`, and fails the run loudly. **First load:** no previous load exists, so the delta check is skipped and that is logged. **Legitimate big upstream change:** `musttry ref publish <release> --force --reason "…"` publishes a gated-out release and records the reason in `ref_loads` and `check_results`. |
| **Areas** | `areas` config: per area name (Brookefield, HSR Layout, …) a polygon, or a centroid + `radius_m`. `ref_places.area` = the area containing the point, set at load time (NULL if none). Text candidates are matched inside their area. |
| **Re-running** | Every job is safe to re-run (§5 keys). Tests run each job twice. |
| **Memory** | Sources are read page by page; no full dump is held in memory. |
| **Browser code** | All DB queries live in `web/src/data/`, so a future native app can reuse them. |

## 8. Security and privacy

| Threat | Mitigation |
|---|---|
| Personal data in raw (Reddit usernames, friend IPs) | Usernames become `author_hash` (salted SHA-256; the salt is a secret) before anything is stored. IPs are kept only as hashes in `submission_limits`, with expiry. No emails are collected from friends. |
| Deletion requests / source deletions | `redact_raw(source_type, external_id)` blanks the text **everywhere it was copied**, in one transaction: the raw payload, `extractions.output`, candidate text fields and `spot_mentions.evidence_snippet`. Hashes and IDs are kept, and the action is logged. It is the only allowed change to raw data. The Reddit deletion-sync duty is checked in spike S4. |
| Prompt injection in source text | The extractor has no tools. Output must match the JSON schema. The evidence must appear word for word in the raw text. A human approves every candidate. |
| XSS through friend or source text | React escapes all text; raw HTML is never rendered; inputs have length limits. |
| Spam on the friend form | Rate limit, honeypot, and the human queue. Cloudflare Turnstile only if needed (it would need a new decision row). |
| Leaked or overused API keys | Maps key locked to the site, with per-API **quota caps** (budgets only send alerts). Gemini key in a separate GCP project with no billing (D31). Keys live in GitHub and Supabase secrets. CI runs a secret scan. |

## 9. Tech stack

| Layer | Choice | Notes |
|---|---|---|
| DB | Supabase (Postgres + PostGIS + pg_trgm + Auth) | Free plan |
| Pipeline | Python 3.12, uv, pytest, ruff, psycopg, duckdb (+ its httpfs extension) | Runs as a GitHub Actions scheduled job. duckdb is approved for spikes; **production use needs approval** with spec 10. |
| LLM extraction | Gemini API, structured JSON output | Separate GCP project with no billing; model set in config (spike S1) |
| Locating | Friend's pick, or a unique confident phone-book match, then Nominatim (OSM-based; ≤ 1 req/s, cached), then GPS or OSM pin | No Google geocoding (D7) |
| Reference ingest | DuckDB reading Overture GeoParquet straight from S3 (only the region's rows) | Monthly GitHub Actions job. 37 s and 227 MB peak for Bengaluru, measured **on a laptop**, not on a runner (S10c) |
| Map display | Google Maps JS (`@vis.gl/react-google-maps`) | Key locked to the site; hard daily quota |
| Rating soft gate | Maps JS Places library, fetching the rating by `place_id` in `/admin` only | Only `place_id` is stored (cacheable under Google policy); live call per approval |
| Web | React + TypeScript + Vite + Tailwind | One app (D15) |
| Hosting | Cloudflare Pages or Vercel free | Picked in M2 |
| CI | GitHub Actions: lint, unit tests, data tests against a `postgis/postgis` container, secret scan | On every push |
| Watchdog | Healthchecks.io free plan (D30) | Each job pings on success; email if a ping is missing |
| Backups | Weekly encrypted dump as a GitHub Actions artifact, 90 days (D52) | Restore tested in CI |

## 10. External limits (checked 2026-12-06)

| Service | What we rely on | Status | Impact |
|---|---|---|---|
| Supabase Free | 500 MB DB, 5 GB egress, 2 free projects; **paused after ~7 days of low activity** (API calls count; warning email a week before); **no automatic backups** | ✅ S6 ([pausing](https://supabase.com/docs/guides/platform/free-project-pausing), [backups](https://supabase.com/docs/guides/platform/backups)) | Daily keep-alive call (D18); own encrypted backups (D52) |
| GitHub Actions | Free for public repos; scheduled workflows **disabled after 60 days without activity (public repos)**; schedules can be delayed or dropped at the top of the hour; 6 h per job | ✅ S6 ([events](https://docs.github.com/en/actions/writing-workflows/choosing-when-your-workflow-runs/events-that-trigger-workflows), [billing](https://docs.github.com/en/billing/managing-billing-for-your-products/managing-billing-for-github-actions/about-billing-for-github-actions)); "activity" and warnings not documented | Odd-minute schedules; outside watchdog (D30) |
| Gemini API | Free tier per project: works on the AI Studio-created "Gemini Project"; refused (403) for a Cloud Console project | ✅ S1 ([report](spikes/00-report.md), [troubleshooting](https://aistudio.google.com/docs/troubleshooting)) | Model in config (D51); limits not recorded; retry on 429/503 |
| Google Maps | Dynamic Maps is an Essentials SKU: 10k free/month (70k for India-billed accounts) | ⚠️ [pricing (localized)](https://developers.google.com/maps/billing-and-pricing/pricing?hl=hi) | S7: check in the console, then set the quota |
| Google Geocoding | Only `place_id` is clearly cacheable; lat/lng caching is limited to 30 days for several Google APIs | ✅ [service terms](https://cloud.google.com/maps-platform/terms/maps-service-terms?authuser=4), [archived 2025](https://cloud.google.com/archive/maps-platform/terms/maps-service-terms-20250501) | Supports D7 |
| Nominatim | ≤ 1 req/s, custom User-Agent; periodic bulk use discouraged | ✅ [policy](https://operations.osmfoundation.org/policies/nominatim/) | Geocode new candidates only (tens per week); cache every result |
| Nominatim precision | Small Indian eateries often resolve only to the locality | ⚠️ Expected, not measured | Now a fallback after the phone book; S3 still measures it |
| Overture Maps Places | Monthly releases on public S3; CDLA-Permissive-2.0 (+ Apache-2.0, CC0); IDs stable across **one** release pair (Oct→Nov 2026) | ✅ Measured in S10c/S10d ([report](spikes/00-report.md), [places guide](https://docs.overturemaps.org/guides/places/)) | Primary phone book |
| OSM licence | Geocoding results are insubstantial extracts with no share-alike, if only names and lat/lon are kept and the collection isn't systematic; attribution required | ⚠️ Our reading, not legal advice: [OSMF Geocoding Guideline](https://osmfoundation.org/wiki/Licence/Community_Guidelines/Geocoding_-_Guideline) (endorsed 2017); OSM ID storage unclear | D41 rules |
| Instagram, Zomato, Swiggy, Ownly | No usable automated access (Swiggy: application-only programme) | ✅ S10b | Manual capture only (bookmarklet / paste) |
| Reddit Data API | Self-service closed; new apps need pre-approval; new requests reportedly stopped 2026-10-31; 48 h deletion sync | ❌ S4: [report](spikes/00-report.md) (secondary sources; official pages block fetching) | Automated Reddit ingestion not viable; see D36 |
| YouTube | Data API forbids "new or derived data" (III.E.4.h) and combining different content owners (III.E.2.a); 30-day storage limit | ❌ for automation: [policies](https://developers.google.com/youtube/terms/developer-policies) (S9) | Manual capture only (D20, D42) |
| Google Places rating | Only `place_id` may be cached; other content can't be stored; ratings shown with Google attribution, separate from our data. `rating` is billed at Enterprise tier: 1,000 free/month (7,000 India) | ✅ caching ([policies](https://developers.google.com/maps/documentation/places/web-service/policies?authuser=6)); ⚠️ tier, since Google pages disagree ([data fields](https://developers.google.com/maps/documentation/places/web-service/data-fields?authuser=1)) | Check live at approval only (tens/month); S8 confirms the SKU; per-API quota |

## 11. Scale path (what breaks first)

| Breaks first | At about | Switch to |
|---|---|---|
| Approval queue (one human) | > 50 candidates/week | Auto-approve high-confidence spatial matches into mentions; review a random sample of them |
| Nominatim 1 req/s, plus its precision | > a few hundred/day, or poor POI hit rate | Self-hosted Nominatim or a paid geocoder |
| Gemini free daily quota | Backfills | Batch API or a small paid quota (needs approval); the extraction cache means only new docs cost anything |
| GitHub Actions (6 h job limit, 60-day disable) | Long backfills, or a quiet repo | Cloud Run Jobs + Cloud Scheduler (Terraform) |
| Supabase 500 MB | Raw payloads past ~5k threads *(estimate ~50 KB/thread, not measured)* | Raw data to GCS (Parquet); BigQuery for analytics; Postgres only for serving |
| Map loads above the free cap | Public launch | MapLibre + hosted OSM tiles |
| `spot_scores` view too slow | ~10k spots or more *(estimate)* | Materialized view with `REFRESH MATERIALIZED VIEW CONCURRENTLY` after each run |
| Phone-book misses (places only OSM has, e.g. Smash Guys) | Phone-book miss rate > `ref.max_miss_rate` (default 30%) over a month | Add an OSM weekly ingest (Overpass, then Geofabrik + osmium), with the D41 licence rules |
| Overture bbox read from S3 | Many regions | One partitioned local Parquet per release; DuckDB filters it locally |
| Near-me query | Millions of spots | GiST index is still fine; partition by region if needed |

## 12. Risks

| Risk | Mitigation |
|---|---|
| Reddit API access never granted | Paste-in import (M3) covers Reddit, YouTube and blogs by hand; the M4 adapter is built only if approval arrives |
| The LLM makes up spots or follows injected instructions | Evidence must match the raw text word for word; schema-only output; human approval (§8) |
| Wrong merges | Thresholds measured with `pg_trgm` (the production function); name+area matches are suggestions only; merges show both records first and are logged |
| Imprecise geocodes put pins in the wrong place | Publishing requires POI precision or a manual pin |
| Fame inflated by one chatty author, or by spam | Fame counts distinct authors; friend-form rate limits; human queue |
| Scheduler silently disabled → stale data and paused DB | Outside watchdog (D30) + "data refreshed N days ago" in the UI |
| Too little data for a value score | NULL, shown as "value unknown" |
| Supabase Free has no backups; raw data exists only there | Weekly encrypted `db dump` kept off-site (D52) |
| Phone book noise (fake or misplaced places) | A phone-book point is used only for a **unique** match with confidence ≥ `ref.min_confidence`; you see the pin before approving; match rate is logged per run (D43) |
| Phone book gaps (e.g. Smash Guys is in OSM, not Overture) | Friend drops a pin; Nominatim (OSM-based) fallback; OSM ingest in the scale path (D44) |
| A truncated or failed release looks like mass closures | Load gate (§7): bad loads change 0 rows |
| Loyal customers offended by labels | Only worth-trying places are listed; no negative words in the UI; "Hype" means worth trying for the experience (D39, D45) |
| Anyone can list the phone book through `search_places` | It's openly licensed Overture data anyway; ≥ 3 chars, ≤ 5 results, near a point, rate-limited |
