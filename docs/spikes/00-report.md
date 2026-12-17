# Spike 00 Report

## S4: Reddit Data API terms (2026-12-06)

**Verdict: automated Reddit ingestion is NOT viable for v1.** The rules below come from secondary sources. The official pages refuse automated fetching (redditinc.com, reddithelp.com and reddit.com all returned 403 or blocked), so **the owner must read them in a browser to confirm.**

### Findings

| Question | Answer | Confidence | Sources |
|---|---|---|---|
| Can a new hobby app get API access? | **Self-service keys closed since ~Nov 2025** ("Responsible Builder Policy"); every new app needs manual pre-approval. Several sources report that **new public access requests stopped on 2026-10-31**, and one says public access ends for remaining apps in March 2027. | Medium: many secondary sources agree on pre-approval; the dates conflict | [molehill.io](https://molehill.io/blog/reddit_killed_self-service_api_keys_your_options_for_automated_reddit_integration), [fetchlayer.dev](https://fetchlayer.dev/blog/reddit-api-closed-2026), [mentio.dev](https://mentio.dev/blog/reddit-api-pricing/), [redditapis.com](https://www.redditapis.com/blogs/reddit-data-api-2026) |
| Free rate limit if approved | 100 queries/min per OAuth client (10-minute average); unique User-Agent required | Medium | [data365](https://data365.co/blog/reddit-api-pricing), [painpointmap](https://www.painpointmap.com/blog/reddit-api-pricing) |
| AI / LLM use | Training models on the content is prohibited without permission. Some sources say pipelines that **keep** the content (RAG-style) may also break the terms. Sending text to an LLM only to extract facts isn't clearly addressed. | Low–medium | [aublr.org](https://aublr.org/2024/03/the-google-reddit-ai-deal-strategic-move-or-a-harbinger-of-licensing-agreements-to-come/), [prowlo.com](https://prowlo.com/blog/reddit-data-api) |
| Deletion duty | Content that users delete or moderators remove must be deleted from your store; **within 48 hours** is "strongly recommended" | Medium | [gologin](https://gologin.com/blog/reddit-data-api/), [prowlo.com](https://prowlo.com/blog/reddit-data-api) |
| Scraping as a fallback | Not acceptable (violates the terms; also against our own rules) | High | [vorplabs](https://vorplabs.com/agent-tools/reddit-data-api) |

### Impact on the design

- M3 as written ("Reddit fetch → raw → …") depends on access we probably **cannot get**.
- The deletion-sync duty would also need a 48-hour delete job, which adds scope.
- The design already has the right defence: M2 doesn't depend on Reddit, and sources sit behind adapters.

### Owner actions

1. Open https://redditinc.com/policies/data-api-terms and https://support.reddithelp.com/hc/en-us/articles/16160319875092-Reddit-Data-API-Wiki in a browser and confirm (or correct) the rows above.
2. Choose a replacement for M3 (see D36 in decisions.md).

## S9: Legitimate automated sources (2026-12-07)

**Verdict: neither YouTube nor blog RSS gives a usable automated source of Bengaluru budget eats.** Human-in-the-loop capture (bookmarklet, paste-in, friends) stays the main source. A scheduled pipeline needs a different kind of source (see "Proposal").

### YouTube Data API: ❌ for automated extraction
Quotes from the official [Developer Policies](https://developers.google.com/youtube/terms/developer-policies) and [quota docs](https://developers.google.com/youtube/v3/determine_quota_cost):

| Rule | Quote | Effect |
|---|---|---|
| III.E.4.h | "must not … access or use API Data to create new or derived data or metrics" | LLM extraction of restaurant names from descriptions is derived data |
| III.E.2.a | "must not combine API Data from the different content owners" | A map built from many vloggers' channels combines owners |
| III.E.4.d | Non-Authorized Data stored "not longer than 30 calendar days" | Would break append-only raw data |
| Quota | 10,000 units/day; list calls cost 1 unit | Quota is not the problem; the policy is |

Scraping as a fallback is also prohibited (III.I.14). **YouTube stays manual only:** you watch a video and paste or bookmarklet what you learned.

### Food-blog RSS: ⚠️ allowed but too thin
17 blogs from [Feedspot's Bangalore list](https://bloggers.feedspot.com/bangalore_food_blogs/), one robots.txt request and one feed request each:

| Result | Blogs |
|---|---|
| Feed active in 2026 **and** about Bengaluru food | 1: manuscrypts (~1 post/month; breweries and pubs, not budget eats; excerpt only) |
| Active in 2026 but off-topic | 1: travelbooksfood (international travel) |
| Feed works but dormant (last post 2014–2023) | 9 |
| No feed / feed not parseable | 6: thenodmag, goya, meinblogland, sahilk, explocity, rohitdassani (parse errors not investigated) |
| robots.txt blocks AI crawlers (GPTBot, ClaudeBot, CCBot…) | goya (excluded on principle) |

About 1 relevant post a month is not worth a scheduled pipeline. Dormant blogs could be a **one-off backfill** of older spots, but freshness rules would hide most of them.

### Proposal: OpenStreetMap as the scheduled "reference data" pipeline
OSM can't say what's *must-try*, but it can say **what exists, where, and whether it closed**. That is the backbone the other sources match against.
- Fixes the Nominatim precision problem (D25): candidates match against OSM eateries, which have exact coordinates.
- Real DE work: scheduled incremental ingest, slowly-changing-dimension history (opened / closed / renamed), memory-bounded processing of an extract.
- Licence: ODbL (attribution required; share-alike may apply to a *publicly distributed derived database* *(check before M3)*).
- Sizes, extract options and the Overpass vs Geofabrik choice are not checked yet.

## S10: OpenStreetMap as the reference layer (2026-12-07)

**Verdict: ✅ viable for v1.** One Overpass query covers Bengaluru (bbox `12.83,77.45,13.14,77.78`): **2.1 MB, 33 s**, a single request.

| Metric | Value |
|---|---|
| Active eateries (restaurant, fast_food, cafe, pub, bar, ice_cream, food_court) | **7,052** |
| Tagged as disused/closed | 109 |
| Has `name` | 98% |
| Has `cuisine` | 45% |
| Has `opening_hours` | 12% |
| Has `check_date` (someone confirmed it recently) | 25% |
| **Known-spot coverage** (20 well-known places, name regex) | **18/20**. Missing: Halli Mane, Shivaji Military Hotel |

**Caveats:**
- The known-spot list is biased toward famous places, which are more likely to be mapped. Coverage of small darshinis and stalls will be lower *(not measured)*.
- Several names match many places (e.g. "Empire": 34, "SLV": 20), so **name alone is useless for matching**. Name + distance is required, as designed.
- Food trucks are rarely in OSM. GPS pins remain the source for them.

**Decisions this supports:**
- v1 uses Overpass (one small weekly query per region). Geofabrik extracts + streaming (osmium) are the scale path when ride regions grow.
- Licence: ODbL. Attribution is required. **Whether share-alike applies to our public spot data (OSM coordinates on matched spots) must be checked before building** (OSMF community guidelines on geocoding and collective databases).

**Not yet measured (needs `duckdb` approval):** Overture Maps Places and Foursquare Open Source Places coverage on the same 20 spots. Both have permissive licences reported (CDLA-Permissive-2.0 / Apache-2.0 per [Overture places guide](https://docs.overturemaps.org/guides/places/)), which could avoid the ODbL question.

## S10b: Other platforms (2026-12-07)

| Platform | Automated use allowed? | Evidence | Manual capture (bookmarklet / paste) |
|---|---|---|---|
| Instagram Reels | ❌ | oEmbed content "for any purpose other than providing a front-end view … is strictly prohibited" ([Meta docs](https://developers.facebook.com/docs/instagram-platform/oembed)); Graph API covers only your own business/creator account; terms reportedly ban scraping *(not checked directly)* | ✅ Caption text + link, by you |
| Zomato | ❌ | Public API discontinued; official MCP server is for ordering by the logged-in user, and third-party apps reportedly need discussion with Zomato ([registry PR](https://github.com/tinyhumansai/tinymcp/pull/81), [AIM](https://analyticsindiamag.com/ai-features/how-zomato-lets-you-order-food-using-chatgpt-claude)) | ✅ Your own notes |
| Swiggy | ⚠️ Application-only | "Swiggy Builders Club": application-based MCP/API access since Jun 2026 ([ChatForest](https://chatforest.com/reviews/food-restaurant-mcp-servers/)); terms not read | ✅ Your own notes |
| Ownly (Rapido) | ❌ No API found | Zero-commission delivery app, ~20k Bengaluru restaurants; no developer programme found ([Business Today](https://www.businesstoday.in/latest/trends/story/no-platform-fees-20000-restaurants-rapidos-ownly-food-delivery-goes-live-within-the-main-app-545689-2026-07-28)) | — |

## S10c: OSM vs Overture vs Foursquare (2026-12-07)

**Verdict: Overture Maps Places is the better reference layer for v1.** It has 2.6× the coverage and a permissive licence (no share-alike). OSM adds a different ~68% of its places that Overture lacks, but it brings the ODbL question.

Script: [spikes/s10_compare.py](../../spikes/s10_compare.py). Overture release `2026-11-18.0`, read from S3 with DuckDB. Same Bengaluru bbox as S10.

| Metric | OSM (Overpass) | Overture (2026-11-18.0) |
|---|---|---|
| Food & drink places | 7,052 (6,915 named) | **18,581** |
| Known spots found (same 20) | 18/20 | **19/20** |
| Missing | Halli Mane, Shivaji Military Hotel | Veena Stores |
| Fetch | 33 s, 2.1 MB, 1 request | 37 s, peak RSS **227 MB**, 14.7 MB Parquet (all 209k places in bbox) |
| Licence | ODbL (share-alike question open) | CDLA-Permissive-2.0 (17,784); + Apache-2.0 (633 Foursquare-sourced); + CC0 (164) |
| Main upstream | Volunteer mappers | Meta (16,480), Microsoft (1,083), Foursquare (633) |
| Closure signal | `disused:*` tags (109), `check_date` on 25% | `operating_status`: 193 open, 4 closed, rest NULL |
| Confidence | — | median 0.57 for places only Overture has |
| Same-name duplicates within ~50 m | 54 | 19 |
| Update cadence | Continuous | Monthly releases (2026-10-21, 2026-11-18) |

**Overlap** (same place = ≤ 75 m and Jaro-Winkler name similarity ≥ 0.85): only **32% of OSM's named eateries** appear in Overture (37% at similarity ≥ 0.75), and 12% of Overture's appear in OSM. The two are largely **complementary**: union ≈ 23k places, combined known-spot coverage 20/20.

**Unknown, needs measuring:** precision of Overture-only places. The sample includes real-looking small eateries ("Sai Brundavan Fast Food", "Al-Ameen Rolls Corner") but also likely noise ("Vijayalakshmi Store", "Satellite Club"). A ground-truth check of ~30 random Overture-only places (by hand, on Google Maps) would settle it.

**Foursquare OS Places:** moved from S3 to Hugging Face (`foursquare/fsq-os-places`, Apache-2.0, release 2026-11-17). It is **gated** (needs an HF account and token). 633 Foursquare-sourced places already arrive through Overture. Not compared directly.

**Not yet checked:** whether Overture IDs stay stable across monthly releases (needed for change history between releases).

## S10d: Overture ID stability and OSM licence (2026-12-07)

**ID stability** (Bengaluru food places, release `2026-10-21.0` vs `2026-11-18.0`):

| | Count |
|---|---|
| October places | 18,194 |
| Same ID in November | 17,811 (**97.9%**) |
| Only in October (dropped or closed) | 383 |
| Only in November (new) | 770 |
| Same ID, name changed | 138 |
| Same ID, moved > ~50 m | 195 |
| Re-ID suspects (dropped ID, same name within 50 m under a new ID) | **0** |

IDs are stable enough to track history between releases (SCD2).

**OSM licence:** see design §7 and D41. The [OSMF Geocoding Guideline](https://osmfoundation.org/wiki/Licence/Community_Guidelines/Geocoding_-_Guideline) (endorsed 2017-08-24) says individual geocoding results "may be stored and used together with other proprietary or third party data without having a share-alike impact", provided only names, addresses or lat/lon are kept and the collection is not a systematic aggregation of all features in a city-sized area. Storing OSM node IDs publicly is not settled by the guideline, so we keep them private. The [Collective Database Guideline](https://osmfoundation.org/wiki/Licence/Community_Guidelines/Collective_Database_Guideline_Guideline) is less clear for our merge pattern, so we rely on the geocoding route. Attribution to OpenStreetMap is required.

## S10e: Owner's example places in the phone-book data (2026-12-07)

Name-regex counts in the S10 OSM and S10c Overture Bengaluru extracts (food places only). These numbers are quoted in design §3b and D38.

| Pattern | OSM | Overture |
|---|---|---|
| "asha tiffin" | 3 | 1 |
| "smash guy" | 3 | **0** |
| "babai" | 5 | 4 (incl. "Babai Tiffins", "Babai Hotels", "babai cafe") |
| "rameshwaram" | 4 | 4 |
| "srinidhi" | 11 | 10 (incl. one Domino's at "Srinidhi Landmark" and a juice centre) |
| "udupi" | 122 | 112 |

Counts are regex hits, not unique real places (some are branches, some are unrelated names).

## S1: Gemini free tier (2026-12-09)

**Result: ✅ the free tier works on an AI Studio-created project (`Gemini Project`, shown as "Free tier" in AI Studio). ❌ It was refused for the project created in the Cloud Console (attempt 1 below).**

| Check | Result |
|---|---|
| Key loads; `.env` git-ignored, mode 600 | ✅ |
| `models.list` | ✅ 27 generateContent models visible (incl. gemini-2.5/3.x flash and flash-lite, gemma-4) |
| `generateContent` on gemini-3.8-flash, 3.5-flash-lite, 3.1-flash-lite, 2.5-flash-lite | ❌ all `403 PERMISSION_DENIED`: "The Gemini API free tier is not available for this project. To use the Gemini API, please set up billing…" |

From the official docs ([troubleshooting](https://aistudio.google.com/docs/troubleshooting), [billing](https://aistudio.google.com/docs/billing)):
- "Not all Google Cloud projects or accounts are eligible for the Gemini API free tier." Eligibility is "evaluated at the Google Cloud project level."
- "Creating a new API key in the same project won't resolve the error."
- A separate status, "Verification needed" (`FREE_TIER_VERIFICATION_REQUIRED`), can be fixed by verifying with a mobile device. Our error is not that one.
- Paid tier: link billing and **prepay at least $5**. When prepaid credit reaches $0, requests fail with 402, so **prepay works as a hard spend cap**. Credits expire after 12 months. Project spend caps exist (experimental; billing data can lag about 10 minutes).
- India is a supported country. Free-tier eligibility is still decided per project.

Scripts: `spikes/s1_models.py`, `spikes/s1_probe.py`.

### Attempt 2: key in the AI Studio-created "Gemini Project" (free tier badge)

One structured-extraction call per model, `temperature=0`, JSON schema output, on a 2-sentence text (Asha Tiffins + Rameshwaram Cafe):

| Model | Result | Latency | Tokens in/out | Notes |
|---|---|---|---|---|
| gemini-3.5-flash-lite | ✅ | 2.6 s | 84 / 306 | Correct: Asha Tiffins, pudi masala dosa, ₹60 `dish`, `worth_it`; Rameshwaram `is_hype=true`. Every evidence string is an exact substring. |
| gemini-3.1-flash-lite | ✅ | 1.7 s | 84 / 306 | Same output as above |
| gemini-3.8-flash | ⚠️ 503 "high demand", then ✅ on retry | **107 s** | 84 / 198 | Stricter: "Skip the Udupi place" → `not_worth_it` (flash-lite said `neutral`); Asha's area left NULL (not stated directly). Same correct dish, price and hype values. |
| gemini-2.5-flash-lite | ❌ 404 | — | — | "no longer available to new users" |

**Prompt issue found:** both models also extracted the unnamed "Udupi place" as an eatery. Prompt v1 for S2 must exclude generic or unnamed references, and a row check should reject names without a proper noun.

**Rate limits: not recorded (D51).** The API doesn't report them. Expected volume is a handful of captures a day, far below any free limit, and 429/503 are handled by retry with backoff (a 503 was seen and recovered in this spike).

**Provisional model choice (D13):** `gemini-3.5-flash-lite` as the default (fast and available), set in config. S2 compares it with `gemini-3.8-flash` on 5 labelled texts, because flash read sentiment more accurately here but was slow and overloaded. Single-call results only, not a benchmark.

## S6: Scheduler, keep-alive, watchdog, backups (2026-12-09)

### GitHub Actions (official docs)
| Fact | Quote / source |
|---|---|
| 60-day disable applies to **public** repos | "In a public repository, scheduled workflows are automatically disabled when no repository activity has occurred in 60 days." ([events](https://docs.github.com/en/actions/writing-workflows/choosing-when-your-workflow-runs/events-that-trigger-workflows), [disabling](https://docs.github.com/en/actions/managing-workflow-runs-and-deployments/managing-workflow-runs/disabling-and-enabling-a-workflow)) |
| "Activity" and any warning before disabling | **Not documented** |
| Schedules can be late or dropped | "can be delayed during periods of high loads… High load times include the start of every hour… some queued jobs may be dropped." → schedule at an odd minute (e.g. `17 3 * * *`) |
| Cost | "free for standard GitHub-hosted runners in public repositories" ([billing](https://docs.github.com/en/billing/managing-billing-for-your-products/managing-billing-for-github-actions/about-billing-for-github-actions)) |
| Limits | 6 h per job; 35 days per run; min interval 5 min ([limits](https://docs.github.com/en/actions/reference/limits)) |
| Re-enable | `gh workflow enable`, or a commit that changes the cron line; no documented self-keepalive |
| Artifacts | Default 90 days; "For public repositories: you can change this retention period to anywhere between 1 day or 90 days" ([retention](https://docs.github.com/en/organizations/managing-organization-settings/configuring-the-retention-period-for-github-actions-artifacts-and-logs-in-your-organization)). Download needs "Read access to the repository" ([download](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts)); for a public repo that is everyone, so dumps must be encrypted |
| Runner Postgres | Ubuntu 24.04 image lists "PostgreSQL 16.16" ([runner readme](https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2404-Readme.md)); the client version is inferred, not listed. Supabase's project version not found in the docs read; check with `select version()` in spec 01. `supabase db dump` "Runs `pg_dump` in a container", so it likely needs Docker ([CLI](https://supabase.com/docs/reference/cli/supabase-db-dump)) |

### Supabase Free (official docs: [pausing](https://supabase.com/docs/guides/platform/free-project-pausing), [pricing](https://supabase.com/pricing), [backups](https://supabase.com/docs/guides/platform/backups))
| Fact | Quote |
|---|---|
| Pause rule | Paused after "low activity over a 7-day period". "Typically a few user requests to the database each day… is enough." |
| What counts | "making API calls to your project or sending requests via your connected application"; dashboard visits also count. Direct Postgres connections: not documented |
| Warning | "A warning email roughly one week before the pause takes effect" plus a confirmation email |
| Restore | Manual ("Resume project"); possible "for up to 1 year after it was paused"; data kept |
| **Backups** | **Free plan: "Automatic backups: Not included"**; PITR not included. Docs recommend free projects "regularly export their data using the Supabase CLI `db dump`… and maintain off-site backups." |

### Watchdog: Healthchecks.io ([pricing](https://healthchecks.io/pricing/), [docs](https://healthchecks.io/docs/))
- Free "Hobbyist" plan: 20 checks, 100 log entries per check, email alerts. Whether a card is needed to sign up is not stated.
- Dead-man switch: each job pings `https://hc-ping.com/<uuid>` on success (`/fail` on failure). If no ping arrives within period + grace, the check goes Down and sends an email.
- Open source and self-hostable (scale-path option).

### Conclusions
1. **Keep-alive:** a daily tiny API call (anonymous `get_nearby_spots`) at an odd minute counts as activity. Supabase's own 1-week warning email is a second safety net.
2. **Silent-death risk** (cron disabled after 60 quiet days, or dropped runs): the Healthchecks.io dead-man switch catches it from outside GitHub.
3. **New finding: the Free plan has no backups.** Raw data is our immutable source of truth and lives only in Supabase, so we need our own off-site backup. A public repo's artifacts can be downloaded by others, so a dump must be **encrypted** before upload.

### Decisions (2026-12-10)
D18 (keep-alive as the daily job's last step), D30 (Healthchecks.io) and the new D52 (weekly encrypted backup, restore-tested) are Agreed. Known gap: the 60-day GitHub disable is triggered by no commits, not by no runs. The watchdog reports it within a day, and the fix is one click (`gh workflow enable`).

## S2: Extraction accuracy (2026-12-10)

**Set-up:** 5 texts pasted by the owner: two personal notes, a Reddit thread with its page UI text and a username, a reply, and a negative post. Hand-labelled gold: **6 place mentions** (Upahara Darshini, Sendhoor, Hole in the Wall ×2, Terra byte, Koshys). It also contains traps that must **not** be extracted: an unnamed bajji place "round the corner", and "Udupi-style stores, high end restaurants, 5 star hotels". Script: `spikes/s2_eval.py`. Texts and raw outputs stay in git-ignored `spikes/data/` (they contain a Reddit username).

**Results** (place = name found; field scores only on found places; 95% Wilson interval):

| Model / prompt | Places TP/FP/FN | Area | Value signal | Hype | Price null | Evidence substring | Dish TP/FP/FN | Median s/text |
|---|---|---|---|---|---|---|---|---|
| flash-lite / v1 | 6/0/0 | 6/6 | 5/6 | 6/6 | 6/6 | 6/6 | 4/8/0 | 1.5 |
| flash-lite / v2 | 6/0/0 | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 | 4/3–4/0 | 2.9 |
| flash-lite / v3 (run 1) | 5/0/**1** | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 4/0/0 | 1.1 |
| flash-lite / v3 (runs 2, 3) | 6/0/0 | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 | 4/2/0 | 1.3–1.5 |
| flash / v1 | 6/0/0 | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 | 4/5/0 | **82.8** |
| flash / v2 | gave up: 503 "high demand" after 6 retries | | | | | | | |

6/6 place precision has a 95% interval of **0.61–1.00**: the sample is far too small for a firm target.

**What we learned**
1. **Generic places were skipped by every run**, including the Udupi trap that failed in S1. Both the unnamed bajji place and "5 star hotels" stayed out.
2. **Dishes are the weak field.** v1 lists anything named ("omlettes", "pancakes", "mexican samosa"), even when it is mocked. v3 removes most of these. A sarcastic "baked beans and coffee" still gets through in 2 of 3 runs. → Dishes are **suggestions the admin edits** at approval.
3. **Temperature 0 is not deterministic.** The same v3 prompt on the same text dropped Terra byte in 1 of 3 runs. → Cache every `ok` extraction per `extractor_version` (already in the design); never re-extract silently.
4. **flash is not worth it**: no accuracy gain on this set, ~50× slower, and it gave up on 503s.
5. No guessed prices; every evidence quote is an exact substring of the text.

**Provisional target** (re-measured on a held-out set in M3): place precision ≥ 0.9 and recall ≥ 0.8 on ≥ 30 place mentions; value signal ≥ 0.85.

**Labels to confirm with the owner:** Upahara Darshini = worth_it ("quite good", nostalgia). Terra byte's area = Koramangala, implied by "across the road from HITW".

**Decision:** D53.

## S3 prep: local PostGIS (2026-12-10)
- `postgis/postgis` has **no arm64 image**. On Apple silicon it runs as `--platform linux/amd64` under emulation; CI uses the same amd64 image natively.
- `postgis/postgis:17-3.5` (Postgres 17.5, PostGIS 3.5) on port 56543, because 54329 was taken by another local Postgres.
- `spikes/s3_load.py`: DuckDB → batched `COPY` of the Overture Bengaluru extract. **209,191 places (18,581 food) in 8 s, 128 MB peak RSS.** GiST index on location, GIN trigram index on name.

## S3: Locate rate on owner-listed places (2026-12-11)

**Set-up:** 25 places the owner knows, typed the way a friend would ("jayangar", "aecs layotu", "near jayanagar metro station"). Script: `spikes/s3_locate.py`.
- Step 0: area text → point (Nominatim).
- Step 1: phone book (Overture, local PostGIS) within 5 km, `pg_trgm` name score ≥ 0.5; a tie is broken only by a ≥ 3× distance gap.
- Step 2: Nominatim (OSM) by name inside a ~5 km box around the area; the nearest POI wins.
- Owner checked each pin on a map.

| Measure | Result |
|---|---|
| Area text understood | 19/25 (typos and "near … metro station" failed) |
| Overture: unique match | 10/25; 5/25 with confidence ≥ 0.77 |
| OSM (Nominatim): POI found | 16/25 |
| Either source | 17/25; the two agree (≤ 150 m) on 5 |
| **Owner check, 8 places where the two differed or only one answered** | **OSM right 7/8; Overture right 2/8** |
| Found by neither | 8/25: 5 because the area text failed, 3 not mapped near the stated area (Nandi Upachar, Truffles Jakkur, Alienkind AECS) |

**Why Overture lost**
- **Missing branches:** no Asha Tiffins or Rameshwaram Cafe in Brookefield, no Meghana in Koramangala. Smash Guys and Alienkind are absent entirely; OSM has 3 and 2 branches.
- **Wrong match:** "Rameshwaram cafe" matched "Sri Someshwaram Cafe" (word similarity 0.81).
- **Confidence floor:** correct matches had confidence 0.70–0.76 and were rejected at 0.77.
- **Correction to S10e:** its "19/20 found" checked names city-wide, not the right branch. It overstated Overture's usefulness.

**What it means**
1. OSM is the better phone book for this use (owner decision, D54).
2. Typed areas are fragile. The admin picks the final coordinates; a friend may add coordinates (D55).
3. Name matching needs name **and** distance, and must reject near-miss names. Thresholds are set in S3b on OSM data.

Unverified: the owner spot-checked the differing rows; the 5 "agree" rows were accepted as shown.

## S7 / S8: Google Maps and Places caps (2026-12-17)
Sources: Google's [pricing](https://developers.google.com/maps/billing-and-pricing/pricing), [India pricing](https://developers.google.com/maps/billing-and-pricing/pricing-india), [manage costs](https://developers.google.com/maps/billing-and-pricing/manage-costs), [Places data fields](https://developers.google.com/maps/documentation/places/web-service/data-fields), [Places usage](https://developers.google.com/maps/documentation/places/web-service/usage-and-billing).

| Item | Finding |
|---|---|
| Dynamic Maps (map loads) | Essentials; 10,000 free/month; 70,000 for India-eligible accounts (eligibility rule not stated) |
| Places `rating` | Place Details **Enterprise**; billed "at the highest SKU applicable to your request"; 1,000 free/month (7,000 India) |
| `userRatingCount` | Enterprise per a summary of the data-fields page; not read verbatim ⚠️ |
| Hard cap | "To put a hard cap on usage of an API, lower its per-day quota… requests to that API fail for the rest of the day" |
| Budgets | "does *not* automatically cap… usage or spending": alerts only |
| Billing | Required for normal use, even within the free caps |

**Quotas to set (sized on the global caps, so safe whether or not India pricing applies):** Maps JavaScript API 300 map loads/day (~9,000/month); Places 30 requests/day (~900/month). The console setup is done in spec 05 (M2), when the key is first needed.

