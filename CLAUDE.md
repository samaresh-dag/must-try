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
- Anonymous users read only `public_spots` (via `get_nearby_spots`) and write only through `submit_suggestion()`. There is no public place search.
- **The admin chooses every final pin** (D55), from: a phone-book (OSM) proposal, Nominatim (POI precision), the friend's optional hint (phone GPS or a pin on the OSM-tile map) or an own pin. Never Google geocoding, Google tiles or coordinates copied from Google Maps (D7).
- From Google we store only `place_id`. The Google rating is checked live at approval (soft gate, D37) and never stored.
- No automated Reddit, YouTube, Instagram, Zomato or Swiggy fetching. Those come in through the bookmarklet or paste-in (D36, D40).
- The phone book (`ref_places`, OSM via monthly Overpass snapshots, D54) is private and **never shown on the map by itself**. A place is listed only when a person vouches for it and an admin approves it as worth trying (D45).
- Phone-book loads go through a gate; a failed gate changes nothing. Closures only flag a re-check, never auto-close (D47, D48).
- Public spot names + coordinates are offered under ODbL; our labels, dishes and scores stay ours; OSM IDs and tags are never public; the map credits OSM (D56).
- Stored data is honest (`not_worth_it` exists privately); **public wording is never negative**: "Hype", never "overrated" (D39, D45).
- Unknown is NULL (price, value score, fame), never 0 or a default label.
- Authors and IPs are stored only as salted hashes.
- Thresholds and limits go in `pipeline/config.yaml`.
- Nominatim: ≤ 1 req/s, custom User-Agent, cache every result.
- Ask before: new dependencies, schema changes outside the current spec, anything with a cost.
