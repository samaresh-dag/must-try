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
