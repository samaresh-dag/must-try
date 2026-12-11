"""S3: locate rate on owner-listed spots (typed exactly as a friend would).

Step 0  area text  -> point            (Nominatim, cached)
Step 1  phone book -> candidates within RADIUS of the area point, fuzzy name score (pg_trgm)
Step 2  if no unique confident match   -> Nominatim "name, area, Bengaluru" (POI precision?)
Writes data/s3_results.json with map links for the owner to verify. Nominatim: <= 1 req/s,
custom User-Agent, every response cached (design rule).
"""
import json, pathlib, time, httpx, psycopg

PG = "host=127.0.0.1 port=56543 dbname=spike user=postgres password=spike"
UA = "MustTry-spike/0.1 (+https://github.com/samaresh-dag/must-try)"
CACHE = pathlib.Path("data/nominatim_cache.json")
RADIUS_M = 5000
MIN_SCORE = 0.5        # name score to count as a candidate
MARGIN = 0.15          # candidates within this of the top score are "tied"
NEAR_X = 3             # a tied candidate wins if it is >= NEAR_X times closer than the next tied one
BOX = 0.045            # Nominatim box half-width in degrees (~5 km)

SPOTS = """Rameshwaram cafe, brookfield
Asha tiffins, brookfield
mani's dum biryani, kadugodi tree park
davangere benne dose, near jayanagar metro station
mr and mrs corn, near jayangar metro station
smash guys, indiranagar
babai tiffins, hsr layout
truffles, mg road
meghana biryani, koramangala
nagarjuna, singayyanapalya
nandi upachar, devanahalli
chulha chauki da dhaba, aecs layout
indian tiffin center, jayangar
bangalore cafe, jayanagar
uru, nallurhalli
milano, bel road
antera, belandur
byg brewski, yeswanthpur
tall oaks, kadugodi
bier garten, seetharampallya
koteshwaram, devanahalli
truffles, jakkur
corner hosue, whiterose layout, kadugodi treepark
corner house, aecs layotu
alienkind, aecs layout""".splitlines()

cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
_last = [0.0]

def nominatim(q, viewbox="77.3,13.4,77.9,12.7"):
    key = f"{q}|{viewbox}"
    if key in cache: return cache[key]
    wait = 1.1 - (time.time() - _last[0])
    if wait > 0: time.sleep(wait)
    r = httpx.get("https://nominatim.openstreetmap.org/search", headers={"User-Agent": UA}, timeout=20,
                  params={"q": q, "format": "jsonv2", "limit": 3, "countrycodes": "in", "viewbox": viewbox, "bounded": 1})
    _last[0] = time.time(); r.raise_for_status()
    cache[key] = [{k: h.get(k) for k in ("name", "display_name", "lat", "lon", "category", "type", "addresstype", "osm_type", "osm_id")}
                  for h in r.json()]
    CACHE.write_text(json.dumps(cache, indent=1, ensure_ascii=False))
    return cache[key]

def osm_link(lat, lon): return f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=18/{lat:.6f}/{lon:.6f}"

SQL = """
with q as (select %(name)s::text as n, st_setsrid(st_point(%(lon)s, %(lat)s), 4326)::geography as g)
select p.ref_source_id, p.name, p.basic_category, p.confidence,
       greatest(similarity(lower(p.name), lower(q.n)), word_similarity(lower(q.n), lower(p.name))) as score,
       round(st_distance(p.geom, q.g)) as dist_m, st_y(p.geom::geometry) as lat, st_x(p.geom::geometry) as lon
from ref_places_spike p, q
where st_dwithin(p.geom, q.g, %(r)s) and 'food_and_drink' = any(p.hier)
  and (lower(p.name) %% lower(q.n) or lower(q.n) <%% lower(p.name))
order by score desc, dist_m limit 6
"""
DIST = "select round(st_distance(st_point(%s,%s,4326)::geography, st_point(%s,%s,4326)::geography))"

out = []
with psycopg.connect(PG) as pg:
    pg.execute("set pg_trgm.similarity_threshold = 0.2"); pg.execute("set pg_trgm.word_similarity_threshold = 0.3")
    for line in SPOTS:
        name, area = line.split(",", 1); name, area = name.strip(), area.strip()
        row = {"input": line, "name": name, "area": area}
        a = nominatim(f"{area}, Bengaluru")
        row["area_found"] = bool(a)
        # 1. phone book (Overture): best score; ties broken by a clear distance gap
        if a:
            alat, alon = float(a[0]["lat"]), float(a[0]["lon"])
            good = [c for c in pg.execute(SQL, dict(name=name, lat=alat, lon=alon, r=RADIUS_M)).fetchall() if c[4] >= MIN_SCORE]
            tied = sorted([c for c in good if c[4] >= good[0][4] - MARGIN], key=lambda c: c[5]) if good else []
            if tied and (len(tied) == 1 or tied[0][5] * NEAR_X <= tied[1][5]):
                c = tied[0]
                row["pb"] = dict(name=c[1], conf=round(c[3], 2), score=round(c[4], 2), dist_m=int(c[5]), lat=c[6], lon=c[7], link=osm_link(c[6], c[7]))
            elif tied:
                row["pb_note"] = f"ambiguous: {len(tied)} tied ({', '.join(f'{c[1]} {int(c[5])}m' for c in tied[:3])})"
            box = f"{alon-BOX},{alat+BOX},{alon+BOX},{alat-BOX}"
        else:
            box = "77.3,13.4,77.9,12.7"; row["nom_note"] = "area not found: city-wide search"
        # 2. Nominatim (OSM) by name only, inside the area box
        hits = [h for h in nominatim(name, box) if h["category"] in ("amenity", "shop", "tourism", "leisure")]
        if hits and a:  # nearest hit to the area point, not Nominatim's first
            hits.sort(key=lambda h: (float(h["lat"]) - alat) ** 2 + (float(h["lon"]) - alon) ** 2)
        if hits:
            h = hits[0]; lat, lon = float(h["lat"]), float(h["lon"])
            row["nom"] = dict(name=h["name"], type=f'{h["category"]}={h["type"]}', lat=lat, lon=lon, link=osm_link(lat, lon),
                              n_hits=len(hits))
        if "pb" in row and "nom" in row:
            row["pb_vs_nom_m"] = int(pg.execute(DIST, (row["pb"]["lon"], row["pb"]["lat"], row["nom"]["lon"], row["nom"]["lat"])).fetchone()[0])
        out.append(row)
        pb, nm = row.get("pb", {}), row.get("nom", {})
        print(f'{line[:40]:<41}| PB {str(pb.get("name"))[:28]:<28} {pb.get("conf", ""):<5} {pb.get("dist_m", ""):<5}'
              f'| NOM {str(nm.get("name"))[:24]:<24} | gap {row.get("pb_vs_nom_m", "")} {row.get("pb_note", "")[:40]}')

pathlib.Path("data/s3_results.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
n = len(out)
print(f"\nareas found {sum(r['area_found'] for r in out)}/{n} | phone book unique {sum('pb' in r for r in out)}/{n} | "
      f"nominatim POI {sum('nom' in r for r in out)}/{n} | either {sum(('pb' in r) or ('nom' in r) for r in out)}/{n} | "
      f"both agree <=150 m {sum(r.get('pb_vs_nom_m', 1e9) <= 150 for r in out)}")
for floor in (0.5, 0.6, 0.7, 0.77):
    print(f"  phone book unique AND conf >= {floor}: {sum('pb' in r and r['pb']['conf'] >= floor for r in out)}/{n}")
