# MustTry: Design Doc (v1)

> Status: **Draft for approval** (rev 5: OSM phone book, admin picks the final pin, friend may add GPS/pin, open pin data under ODbL) · Date: 2026-12-11 · Decisions: [decisions.md](decisions.md) · Done criteria: [quality-bar.md](quality-bar.md) · Plan: [milestones.md](milestones.md)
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
    OV[OSM snapshot, monthly<br/>Overpass API, region bboxes]
    RL{Stage + load gate<br/>row count, drop rate}
    REF[(ref_places<br/>history per snapshot)]
  end

  subgraph Pipeline["Pipeline (Python, GitHub Actions cron)"]
    RAW[(raw_documents<br/>append-only, PII hashed)]
    EX[(extractions<br/>cached per raw doc + version)]
    GEO[Propose a location<br/>phone book → Nominatim; friend's GPS/pin kept as a hint]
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

  ADMIN[/admin RPCs<br/>approve + choose pin, override,<br/>merge, pin, reconfirm, close/]
  WEB[Near-me map]
  WD[Outside watchdog<br/>dead-man switch]

  M & F & B & R --> RAW --> EX --> GEO --> CHK --> MT --> CAND
  OV --> RL --> REF --> GEO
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

The phone book (OSM food places in our regions, ~7k in Bengaluru, D54) is **never shown on the map**. It helps us **locate, tell apart and watch** places. A place reaches the map only when **a person vouches for it** (you, a friend, or a pasted thread, reel or video) **and you approve it as worth trying** (D45). Unworthy suggestions are rejected with the reason `not_must_try`, so they never appear.

```
 PHONE BOOK (private)                MUST-TRY SIGNAL (people)                  MAP
 Asha Tiffins            ◄─ match ── "pudi dosa, worth the walk"   ── approve ──► Famous · Best value
 Babai Tiffins (HSR)     ◄─ match ── friend: "best tiffin on HSR"  ── approve ──► Hidden gem · Best value
 The Rameshwaram Cafe    ◄─ match ── reel: "go once for the buzz"  ── approve ──► Famous · Hype
 Srinidhi Sagar (×10)        nobody vouches ────────────────────────────────────► never shown
 112 × "…Udupi…"             nobody vouches ────────────────────────────────────► never shown
```

The phone book's three jobs:
1. **Locate:** proposes exact coordinates for a vouched place. **The admin chooses the final pin** (D55).
2. **Tell apart:** 10 "Srinidhi Sagar"s, 4 Babai places. Matching uses name **and** distance.
3. **Watch:** a later snapshot where the place is gone or tagged closed flags the spot for you to re-check.

**Who sets the pin (D55):** a friend gives name and area, and may add a location: "use my current location" (phone GPS) or a pin dropped on an OSM-based mini-map. That is stored as a **hint**. In `/admin` you see the hint, the phone-book proposal and Nominatim's answer side by side, and you choose the final pin (or drop your own). S3 showed why: typed areas failed for 6 of 25 places, and the two automatic sources disagreed on most of the rest.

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

3. **Propose locations, then row checks.** Inside the Brookefield area (from the `areas` config), the phone book has exactly **one** OSM place whose name and distance pass the matching defaults (D57). It is stored as a **proposal**: `proposed_method='ref_osm'`, `proposed_precision='poi'`. Nominatim's answer is stored beside it (`nominatim_*`), and so is a friend's GPS or pin (`hint_*`). Several phone-book matches → all are listed for you. Nothing is final until you choose the pin in step 5. The row checks pass: the evidence appears word for word in the raw text, the point is inside a configured region (`checks.regions`), and the price is within `checks.price_inr = [10, 5000]`.

4. **Match.** Within `dedupe.radius_m` of the best available point (proposed → Nominatim → friend's hint; POI precision only) there is a live spot with a similar name (`pg_trgm`), `spot_id=42`, so this is a **spatial match**. (Without a precise point it would be a name+area *suggestion* only.) You confirm it in `/admin`. Candidate key: `(extraction_id, item_index)`. A re-run updates this row and never creates another.

5. **Approve and score.** You check the proposed pin on the map and confirm the match.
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
| Reference place | Natural key `(ref_source, ref_source_id)`, e.g. `('osm', 'node/247973288')`; history rows keyed `(ref_source, ref_source_id, valid_from_load)` (`ref_loads.load_id`) | Candidates and spots store the **natural key**, never a version row id, so links survive changes. OSM IDs change when a mapper redraws a node as a building outline (node → way): that looks like a drop plus a new place, which only flags a re-check (never auto-closes). Churn not measured yet (risk, §12). |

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
| `ref_loads` | Reference ops | `load_id, ref_source, run_id, status (staged/published/rejected)`, and per region: `region, osm_base (that response's timestamp), artifact_hash, row_count, dropped_count, gate_status` | One load = all configured regions. Unique `(ref_source, region, osm_base)`: the same snapshot loaded twice is a no-op. A region whose `osm_base` is older than its latest published one is refused. |
| `ref_places` | Reference | `ref_source ('osm' in v1), ref_source_id, name, lat, lon, category (amenity/shop tag), operating_status (from `disused:`/`was:` lifecycle tags), valid_from_load, valid_to_load, is_current, is_dropped` | Type-2 history (SCD2). **A change** = normalised name differs, **or** moved > `ref.move_threshold_m` (default 50), **or** `operating_status` or `category` differs. **Dropped** (ID missing from a snapshot) = `valid_to_load` set, `is_current=false`, `is_dropped=true`. **Never readable by `anon`**, through any table or function. Ways and buildings are stored as their centre point. |
| `candidates` | Staging | spot fields + `ref_source, ref_source_id` (nullable), `run_id, proposed_lat, proposed_lon, proposed_method (ref_osm), proposed_precision, nominatim_lat, nominatim_lon, nominatim_precision, hint_lat, hint_lon, hint_method (friend_gps/friend_pin), status, reject_reason → reject_reasons, matched_spot_id, match_method (spatial/name_area)` | `reject_reason` NOT NULL when `status='rejected'` |
| `spots` | Live | `name, area_name, landmark_hint, location NOT NULL, location_method (final, chosen by the admin: ref_osm / nominatim / friend_gps / friend_pin / admin_gps / admin_pin / osm_coords), format → formats, status (active/closed/moved), closed_at, merged_into_spot_id, last_reconfirmed_at, ref_source, ref_source_id (private: not in `public_spots`), google_place_id, rating_gate (passed/overridden/exempt), rating_gate_reason, *_override columns`. **No Google rating column, by design** (D37). | Written **only** by admin RPCs (§6) |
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
| `approve_new(candidate, location_choice)` | Insert spot + mention | Only for places you judge **worth trying** (D45). **You choose the pin (D55):** the phone-book or Nominatim proposal (POI precision only), the friend's hint, or your own pin; the choice is stored as `spots.location_method` and logged in `spot_events`. Locality-level points are refused. **Rating soft gate (D37):** formats in `rating_gate.exempt_formats` (food_truck, street_cart) → `exempt`. Otherwise the admin UI fetches the Google rating live by `place_id`. If `rating ≥ rating_gate.min_rating (4.0)` and `reviews ≥ rating_gate.min_reviews (50)` → `passed`; else approval needs a `rating_gate_reason` → `overridden`. The rating itself is never stored. |
| `approve_match(candidate, spot)` | Upsert mention only | Approving the same candidate twice does nothing |
| `override(spot, field, value, reason)` | Set the `*_override` column | Reason required |
| `pin(spot_or_candidate, lat, lng, method)` | Set location | `method` ∈ `admin_gps` (phone GPS), `admin_pin` (pin on the OSM-tile map), `osm_coords` (coordinates copied from openstreetmap.org). Never a click on Google tiles or coordinates copied from Google Maps (D7). |
| `reconfirm(spot)` | Set `last_reconfirmed_at = now()` | — |
| `close(spot, status, reason)` | `status = closed/moved`, `closed_at` | Never deleted |
| `reject(candidate, reason)` | Candidate → `rejected` | Reason required, e.g. `not_must_try`, `duplicate`, `spam`, `out_of_region` |
| `flag_ref_change(spot, ref change)` | **No change to `spots`**; writes `spot_events(action='ref_flag')` and adds the spot to your re-check queue | System job. A linked phone-book place that was **dropped or marked closed** flags the spot. It never auto-closes. A re-run for the same snapshot adds no second flag. |
| `relink_ref(spot, ref_source, ref_source_id, reason)` | Point the spot at a different phone-book place | For an OSM ID that changed (node redrawn as a way). The watch job (`ref_job` role) **proposes** a re-link, stored as `spot_events(action='relink_proposal')`, when a dropped linked place has a new place with the same normalised name within `ref.move_threshold_m`; you confirm. Logged in `spot_events` |
| `merge(loser, winner)` | Set `loser.merged_into_spot_id`, re-point mentions (on a primary-key clash, keep the newer evidence) | Shows both records side by side first; mention count after the merge = distinct source items |

## 7. Other rules

| Rule | How |
|---|---|
| **Friend submissions** | Anonymous users can call only `submit_suggestion()`. It validates the fields, limits submissions per IP hash (`friend_form.max_per_hour = 5`), checks a hidden honeypot field, creates the `external_id` UUID, and writes to raw. It returns nothing internal. The IP limit is **best effort**: inside an RPC the IP comes from forwarded headers, and spec 02b checks which header Supabase trusts. Cloudflare Turnstile is the fallback. |
| **Row Level Security (RLS)** | Anonymous users: EXECUTE on `get_nearby_spots` and `submit_suggestion`; SELECT on `public_spots`. Everything else is denied. Admins use the RPCs. The ODbL download (D56) is built **in the browser** from `public_spots` (name, lat, lon only), so it needs no extra anonymous access and is always current. |
| **Geocoding precision** | `proposed_precision` and `nominatim_precision` ∈ {poi, street, locality, none}. Spatial matching only at `poi`. Otherwise match by name + area, shown as a suggestion only. |
| **Freshness** | Hidden from the map when `now() − last_evidence_at > freshness.hide_after_days[format]` (defaults: trucks and street carts 60, others 365). Closed spots are hidden right away. Never deleted. |
| **Time** | All timestamps are `timestamptz`, stored in UTC and shown in Asia/Kolkata. Meal slots: `breakfast, lunch, snacks, dinner, late_night`. Used as a filter only; v1 doesn't promise "open now". |
| **Regions** | `checks.regions`: a list of polygons (Karnataka, plus Tamil Nadu and Kerala ride areas such as Ooty and Wayanad), each with a list of known area names. **With a point:** test the point against the polygons. **Without a point, or at locality precision:** the area text must match a known area name. **No match:** the candidate goes to the queue flagged `region_unverified`; it is not auto-rejected. |
| **Licence and attribution** | The phone book is an OSM extract (ODbL), kept **private**: it is used internally to propose pins and is never published or queryable by the public. **Public spot names and coordinates are offered openly under ODbL** (D56): a "Spot locations" CSV built in the browser from `public_spots` (name, lat, lon of active, fresh spots only) with the ODbL notice. Our own data (labels, dishes, value scores, mentions) is a separate work and stays ours. OSM IDs and tags are never public. The map credits "© OpenStreetMap contributors". This is **our reading** of the [ODbL](https://opendatacommons.org/licenses/odbl/1-0/) and the [OSMF community guidelines](https://osmfoundation.org/wiki/Licence/Community_Guidelines), **not legal advice**. |
| **Friend's location hint** | Optional. "Use my current location" (browser geolocation, when standing at the place) or a pin dropped on an OSM-tile mini-map (Leaflet; dependency approved in spec 02b). Stored as `hint_lat/hint_lon/hint_method`, never published as-is: the admin chooses the final pin (D55). The form asks friends **not** to copy coordinates from Google Maps (D7). |
| **Reference loads (WAP for the phone book)** | Monthly: one Overpass query **per configured region** bbox, for food `amenity`/`shop` tags **and** their lifecycle forms (`disused:amenity`, `was:amenity`, …) so closures are seen, with `out center`. **A response is invalid** if it has a non-empty `remark` (Overpass reports timeouts and out-of-memory there while still returning HTTP 200) or no `osm3s.timestamp_osm_base`. **Every configured region must return a valid response**, or the whole load fails. Elements are de-duplicated by `(type, id)` (bboxes overlap). The raw responses are **gpg-encrypted** (same passphrase as D52) and kept as a GitHub Actions artifact for 90 days; only their hash is in `ref_loads`, so the public repo never exposes the phone book. → staging table → **gate, per region**: row count within `ref.max_delta_pct` (default 10%) of that region's last published load, and dropped IDs ≤ `ref.max_drop_pct` (default 5%) → all regions swap into `ref_places` in one transaction. A failed gate changes 0 rows, writes `ref_loads.status='rejected'` and `check_results`, and fails the run loudly. **First load:** no previous load exists, so the delta check is skipped and that is logged. **Legitimate big upstream change:** `musttry ref publish <load_id> --force --reason "…"` publishes a gated-out load and records the reason in `ref_loads` and `check_results`. |
| **Areas** | `areas` config: per area name (Brookefield, HSR Layout, …) a polygon, or a centroid + `radius_m`. The area of a phone-book place is **worked out at query time** from the config (point in polygon), never stored, so a config change needs no reload. Text candidates are matched inside their area. |
| **Re-running** | Every job is safe to re-run (§5 keys). Tests run each job twice. |
| **Memory** | Sources are read page by page; no full dump is held in memory. |
| **Browser code** | All DB queries live in `web/src/data/`, so a future native app can reuse them. |

## 8. Security and privacy

| Threat | Mitigation |
|---|---|
| Personal data in raw (Reddit usernames, friend IPs) | Usernames become `author_hash` (salted SHA-256; the salt is a secret) before anything is stored. IPs are kept only as hashes in `submission_limits`, with expiry. No emails are collected from friends. |
| Deletion requests / source deletions | `redact_raw(source_type, external_id)` blanks the text **everywhere it was copied**, in one transaction: the raw payload (including any location the friend sent), `extractions.output`, candidate text fields, candidate `hint_*` coordinates and `spot_mentions.evidence_snippet`. Hashes and IDs are kept, and the action is logged. It is the only allowed change to raw data. The Reddit deletion-sync duty is checked in spike S4. |
| Prompt injection in source text | The extractor has no tools. Output must match the JSON schema. The evidence must appear word for word in the raw text. A human approves every candidate. |
| XSS through friend or source text | React escapes all text; raw HTML is never rendered; inputs have length limits. |
| Spam on the friend form | Rate limit, honeypot, and the human queue. Cloudflare Turnstile only if needed (it would need a new decision row). |
| Leaked or overused API keys | Maps key locked to the site, with per-API **quota caps** (budgets only send alerts). Gemini key in a separate GCP project with no billing (D31). Keys live in GitHub and Supabase secrets. CI runs a secret scan. |

## 9. Tech stack

| Layer | Choice | Notes |
|---|---|---|
| DB | Supabase (Postgres + PostGIS + pg_trgm + Auth) | Free plan |
| Pipeline | Python 3.12, uv, pytest, ruff, psycopg, httpx | Runs as a GitHub Actions scheduled job. duckdb stays spike-only (not needed for the OSM phone book). |
| LLM extraction | Gemini API, structured JSON output | Separate GCP project with no billing; model set in config (spike S1) |
| Locating | Proposals stored side by side: unique phone-book (OSM) match and Nominatim (≤ 1 req/s, cached). Friend's GPS/pin as a hint. **Admin chooses the final pin** (D55) | No Google geocoding or Google-copied coordinates (D7) |
| Reference ingest | Overpass API, one query per region bbox, monthly | Bengaluru food places: ~7k elements, ~1.9 MB JSON (S10). Overpass fair use: a few queries a month is far below it |
| Pin map | Leaflet + OSM tiles, for the friend form and `/admin` pin drops | Tile policy checked in spec 02b (§10); dependency approved there |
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
| Google Maps | Dynamic Maps (map loads) = Essentials: **10,000 free/month** (70,000 for accounts eligible for India pricing; eligibility rule not stated). Billing account required. **Per-day quota = hard cap** (requests fail for the rest of the day); budgets only notify | ✅ S7 ([pricing](https://developers.google.com/maps/billing-and-pricing/pricing), [India](https://developers.google.com/maps/billing-and-pricing/pricing-india), [manage costs](https://developers.google.com/maps/billing-and-pricing/manage-costs)) | Quota 300/day (sized on the global cap, so safe either way); set in spec 05 |
| Google Geocoding | Only `place_id` is clearly cacheable; lat/lng caching is limited to 30 days for several Google APIs | ✅ [service terms](https://cloud.google.com/maps-platform/terms/maps-service-terms?authuser=4), [archived 2025](https://cloud.google.com/archive/maps-platform/terms/maps-service-terms-20250501) | Supports D7 |
| Nominatim | ≤ 1 req/s, custom User-Agent; periodic bulk use discouraged | ✅ [policy](https://operations.osmfoundation.org/policies/nominatim/) | Geocode new candidates only (tens per week); cache every result |
| Nominatim precision | Found a POI for 16/25 owner-listed places when searched by name inside the area box; right in 7/8 checked differences | ✅ S3 ([report](spikes/00-report.md)) | Stored alongside the phone book; the admin confirms the pin |
| Overture Maps Places | Missing branches the owner knows (Asha Tiffins and Rameshwaram Cafe in Brookefield; Smash Guys and Alienkind entirely); right in 2/8 checked differences | ✅ S3 ([report](spikes/00-report.md)) | **Not used in v1** (D54); scale-path option |
| OSM Overpass API | Public instances with fair-use limits; data © OSM contributors, ODbL | ✅ used in S10 ([Overpass](https://wiki.openstreetmap.org/wiki/Overpass_API)); exact limits ⚠️ not recorded | Monthly phone-book snapshot |
| OSM tiles (pin map) | Low-volume use with visible attribution and a valid User-Agent/Referer; no bulk downloading | ⚠️ To verify in 02b: [tile usage policy](https://operations.osmfoundation.org/policies/tiles/) | Pin maps only (a few loads a day); fallback: another free OSM tile host |
| OSM licence | Attribution required. A public database that takes a substantial part of OSM (guideline: roughly 100+ features) must be offered under ODbL | ⚠️ Our reading, not legal advice: [ODbL](https://opendatacommons.org/licenses/odbl/1-0/), [OSMF guidelines](https://osmfoundation.org/wiki/Licence/Community_Guidelines) | Spot locations offered under ODbL from day one (D56) |
| Instagram, Zomato, Swiggy, Ownly | No usable automated access (Swiggy: application-only programme) | ✅ S10b | Manual capture only (bookmarklet / paste) |
| Reddit Data API | Self-service closed; new apps need pre-approval; new requests reportedly stopped 2026-10-31; 48 h deletion sync | ❌ S4: [report](spikes/00-report.md) (secondary sources; official pages block fetching) | Automated Reddit ingestion not viable; see D36 |
| YouTube | Data API forbids "new or derived data" (III.E.4.h) and combining different content owners (III.E.2.a); 30-day storage limit | ❌ for automation: [policies](https://developers.google.com/youtube/terms/developer-policies) (S9) | Manual capture only (D20, D42) |
| Google Places rating | Only `place_id` may be cached; other content can't be stored; ratings shown with Google attribution. `rating` = **Place Details Enterprise**; a request bills at its highest field's SKU. **1,000 free/month** (7,000 India). `userRatingCount` tier and the JS `fetchFields` billing mapping not confirmed verbatim | ✅ S8 ([data fields](https://developers.google.com/maps/documentation/places/web-service/data-fields), [usage](https://developers.google.com/maps/documentation/places/web-service/usage-and-billing), [policies](https://developers.google.com/maps/documentation/places/web-service/policies)); ⚠️ the two items noted | Live check at approval only (tens/month); quota 30/day; field mask = `rating,userRatingCount` only |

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
| Phone-book misses (places nobody mapped in OSM) | Phone-book miss rate > `ref.max_miss_rate` (default 30%) over a month | Add Overture as a second source (it has some places OSM lacks; 32% overlap in S10c), or contribute missing places back to OSM |
| Overpass per-region queries | Many regions, or Overpass refusing large queries | Geofabrik regional extract + osmium/DuckDB, filtered locally |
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
| Phone book noise (misplaced or wrong-branch places) | A phone-book point is only a **proposal**; you choose the pin before approving (D55); match rate is logged per run (D43) |
| Phone book gaps (places nobody mapped) | Friend's GPS/pin hint; admin pin; Overture as a second source in the scale path |
| OSM IDs change (node redrawn as a way) | Looks like drop + new; only flags a re-check, never auto-closes; the load gate's drop limit stops mass changes. Churn to be measured after two monthly snapshots |
| ODbL obligations misunderstood | Spot locations offered openly under ODbL; phone book private; OSM attribution on the map (D56); our reading, not legal advice |
| A truncated or failed snapshot looks like mass closures | Load gate (§7): bad loads change 0 rows |
| Loyal customers offended by labels | Only worth-trying places are listed; no negative words in the UI; "Hype" means worth trying for the experience (D39, D45) |
