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
