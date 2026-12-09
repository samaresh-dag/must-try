"""S3 prep: load the Overture Bengaluru extract into the local spike PostGIS (port 56543).

Streams rows from DuckDB in batches into Postgres COPY, so memory stays bounded.
"""
import duckdb, psycopg

PG = "host=127.0.0.1 port=56543 dbname=spike user=postgres password=spike"  # local throwaway container
BATCH = 20_000

with psycopg.connect(PG) as pg:
    pg.execute("drop table if exists ref_places_spike")
    pg.execute("""create table ref_places_spike (
        ref_source_id text primary key, name text, basic_category text, hier text[],
        confidence double precision, operating_status text, geom geography(Point, 4326))""")
    cur = duckdb.connect().execute(
        "select id, name, basic_category, hier, confidence, operating_status, lon, lat "
        "from 'data/overture_blr.parquet' where name is not null and lon is not null")
    n = 0
    with pg.cursor().copy("copy ref_places_spike (ref_source_id, name, basic_category, hier, confidence, "
                          "operating_status, geom) from stdin") as cp:
        while rows := cur.fetchmany(BATCH):
            for i, nm, cat, hier, conf, st, lon, lat in rows:
                cp.write_row((i, nm, cat, hier, conf, st, f"SRID=4326;POINT({lon} {lat})"))
            n += len(rows)
    pg.execute("create index on ref_places_spike using gist (geom)")
    pg.execute("create index on ref_places_spike using gin (name gin_trgm_ops)")
    pg.execute("analyze ref_places_spike")
    print("loaded", n, "| in table", pg.execute("select count(*) from ref_places_spike").fetchone()[0])
    print(pg.execute("""select count(*) filter (where hier[1] = 'food_and_drink'), count(*) filter (where confidence >= 0.77)
                        from ref_places_spike""").fetchone(), "(food_and_drink, confidence>=0.77)")
