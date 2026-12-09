# MustTry: project notes for Claude

Hyper-local "must-try" food finder: spots near you, tagged by **fame**, **value for money** and **format** (including food trucks and dhabas), with the dishes to order. v1 covers Bengaluru and weekend ride regions. ₹0 running cost.

How we work comes from the global `~/.claude/CLAUDE.md`. This file only holds project facts.

## Read first
- [docs/design.md](docs/design.md): architecture, identity rules (§5), write paths (§6), security (§8), limits, scale path
- [docs/decisions.md](docs/decisions.md): decision log (add a row for every non-obvious choice)
- [docs/quality-bar.md](docs/quality-bar.md): "done" per spec
- [docs/milestones.md](docs/milestones.md): build order; one spec at a time

## Hard rules for this project
- Flow: raw → extractions → candidates → spots. `spots` is written **only** by admin RPCs, and each write logs a `spot_events` row.
- Identity: source item = `(source_type, external_id)`. Mentions are keyed on it; never a counter.
- `raw_documents` is append-only; the only exception is the logged `redact_raw()`.
- The pipeline never overwrites a human decision or an `*_override` column. Derived values live only in `spot_scores`.
- Anonymous users read only `public_spots` (via `get_nearby_spots`), search places only through the limited `search_places()`, and write only through `submit_suggestion()`.
- Coordinates come from a friend's pick, a unique confident phone-book match, Nominatim (POI precision) or GPS/OSM pins; never from Google geocoding or Google tiles (D7, D49).
- From Google we store only `place_id`. The Google rating is checked live at approval (soft gate, D37) and never stored.
- No automated Reddit, YouTube, Instagram, Zomato or Swiggy fetching. Those come in through the bookmarklet or paste-in (D36, D40).
- The phone book (`ref_places`, Overture only in v1, D44) is **never shown on the map by itself**. A place is listed only when a person vouches for it and an admin approves it as worth trying (D45).
- Phone-book loads go through a gate; a failed gate changes nothing. Closures only flag a re-check, never auto-close (D47, D48).
- OSM data is used only per spot (name, lat/lon); OSM IDs and tags are never public; the map credits OSM and Overture (D41).
- Stored data is honest (`not_worth_it` exists privately); **public wording is never negative**: "Hype", never "overrated" (D39, D45).
- Unknown is NULL (price, value score, fame), never 0 or a default label.
- Authors and IPs are stored only as salted hashes.
- Thresholds and limits go in `pipeline/config.yaml`.
- Nominatim: ≤ 1 req/s, custom User-Agent, cache every result.
- Ask before: new dependencies, schema changes outside the current spec, anything with a cost.
