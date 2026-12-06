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
- Anonymous users read only `public_spots` (via `get_nearby_spots`) and write only through `submit_suggestion()`.
- Coordinates come from Nominatim (POI precision) or GPS/OSM pins; never from Google geocoding or Google tiles (D7).
- From Google we store only `place_id`. The Google rating is checked live at approval (soft gate, D37) and never stored.
- No automated Reddit, YouTube, Instagram, Zomato or Swiggy fetching. Those come in through the bookmarklet or paste-in (D36, D40).
- The phone book (`ref_places`, Overture + OSM) is private and **never shown by itself**. A place reaches the map only when a person vouches for it and an admin approves it.
- OSM IDs and tags never appear in public data; the public typeahead uses Overture only; the map credits OSM and Overture (D41).
- Labels never use negative words: use "Hype", never "overrated" (D39).
- Unknown is NULL (price, value score, fame), never 0 or a default label.
- Authors and IPs are stored only as salted hashes.
- Thresholds and limits go in `pipeline/config.yaml`.
- Nominatim: ≤ 1 req/s, custom User-Agent, cache every result.
- Ask before: new dependencies, schema changes outside the current spec, anything with a cost.
