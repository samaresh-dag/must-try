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
- No automated Reddit or YouTube fetching. Those come in through paste-in import (D36) unless Reddit approves API access.
- Unknown is NULL (price, value score, fame), never 0 or a default label.
- Authors and IPs are stored only as salted hashes.
- Thresholds and limits go in `pipeline/config.yaml`.
- Nominatim: ≤ 1 req/s, custom User-Agent, cache every result.
- Ask before: new dependencies, schema changes outside the current spec, anything with a cost.
