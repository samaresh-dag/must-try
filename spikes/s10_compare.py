import duckdb, json
con=duckdb.connect()
one=lambda s, params=None: con.execute(s, params).fetchall()[0]
els=json.load(open("data/osm_blr.json"))
rows=[(e["id"],e["tags"].get("name"),e["tags"]["amenity"],e.get("lat",e.get("center",{}).get("lat")),e.get("lon",e.get("center",{}).get("lon")))
      for e in els if "amenity" in e.get("tags",{})]
con.sql("create table osm(id bigint,name varchar,amenity varchar,lat double,lon double)")
con.executemany("insert into osm values (?,?,?,?,?)",rows)
con.sql("create table ov as select * from 'data/overture_blr.parquet' where list_contains(hier,'food_and_drink')")
norm="lower(regexp_replace({c}, '[^A-Za-z0-9 ]', '', 'g'))"
known={"Vidyarthi Bhavan":"vidyarthi bhavan","CTR / Shri Sagar":"central tiffin|\\bctr\\b|shri sagar","MTR":"mavalli tiffin|\\bmtr\\b",
"Brahmin's Coffee Bar":"brahmin'?s coffee|brahmins coffee","Veena Stores":"veena stores","Taaza Thindi":"taaza thindi","Rameshwaram Cafe":"rameshwaram",
"Koshy's":"koshy","Meghana Foods":"meghana","Nagarjuna":"nagarjuna","Empire Restaurant":"\\bempire\\b","Toit":"\\btoit\\b",
"Asha Tiffins":"asha tiffin","Halli Mane":"halli mane","Shivaji Military Hotel":"shivaji military","Janatha Hotel":"janatha",
"Adigas":"adiga","Udupi Sri Krishna Bhavan":"sri krishna bhavan","SLV":"\\bslv\\b","Hotel Dwarka":"dwarka"}
o_hits=b_hits=0; print("spot | OSM | Overture")
for k,rx in known.items():
    a=one("select count(*) from osm where regexp_matches(lower(coalesce(name,'')), ?)",[rx])[0]
    b=one("select count(*) from ov where regexp_matches(lower(coalesce(name,'')), ?)",[rx])[0]
    o_hits+=a>0; b_hits+=b>0; print(f"{k} | {a} | {b}")
print(f"KNOWN: OSM {o_hits}/20, Overture {b_hits}/20")
con.sql(f"""create table pairs as
select o.id oid, v.id vid,
  2*6371000*asin(sqrt(pow(sin(radians(v.lat-o.lat)/2),2)+cos(radians(o.lat))*cos(radians(v.lat))*pow(sin(radians(v.lon-o.lon)/2),2))) d,
  jaro_winkler_similarity({norm.format(c='o.name')},{norm.format(c='v.name')}) sim
from osm o join ov v on abs(o.lat-v.lat)<0.0007 and abs(o.lon-v.lon)<0.0007
where o.name is not null and v.name is not null""")
m=one("select count(distinct oid), count(distinct vid) from pairs where d<=75 and sim>=0.85")
no=one("select count(*) from osm where name is not null")[0]; nv=one("select count(*) from ov where name is not null")[0]
print(f"OSM named eateries with an Overture match: {m[0]}/{no} = {100*m[0]/no:.0f}%")
print(f"Overture food places with an OSM match:   {m[1]}/{nv} = {100*m[1]/nv:.0f}%")
print("sensitivity sim>=0.75:", one("select count(distinct oid) from pairs where d<=75 and sim>=0.75")[0])
print("Overture-only confidence q25/50/75:",one("select quantile_cont(confidence,[0.25,0.5,0.75]) from ov where id not in (select vid from pairs where d<=75 and sim>=0.85)")[0])
dup=lambda t: one(f"select count(*) from {t} a join {t} b on a.id<b.id and abs(a.lat-b.lat)<0.0005 and abs(a.lon-b.lon)<0.0005 and {norm.format(c='a.name')}={norm.format(c='b.name')}")[0]
print("dup suspects (same name within ~50 m): OSM",dup("osm"),"| Overture",dup("ov"))
print("sample Overture-only names:",[r[0] for r in con.sql("select name from ov where id not in (select vid from pairs where d<=75 and sim>=0.85) using sample reservoir(15 rows) repeatable (7)").fetchall()])
print("sample OSM-only names:",[r[0] for r in con.sql("select name from osm where name is not null and id not in (select oid from pairs where d<=75 and sim>=0.85) using sample reservoir(15 rows) repeatable (7)").fetchall()])
