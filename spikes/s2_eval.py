"""S2: extraction accuracy on owner-pasted texts (texts in git-ignored data/; key never printed).

Runs 2 prompts x 2 models over every text, scores against hand labels (GOLD), and
prints TP/FP/FN per field with 95% Wilson intervals. Raw model output goes to data/.
"""
import os, pathlib, time, json, math, re, sys
for line in pathlib.Path(".env").read_text().splitlines():
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.strip())
from google import genai
from google.genai import types
from pydantic import BaseModel
from typing import Literal, Optional

class Spot(BaseModel):
    name: str
    area: Optional[str]
    dishes: list[str]
    price_inr: Optional[int]
    price_kind: Optional[Literal["dish", "per_person"]]
    value_signal: Literal["worth_it", "not_worth_it", "neutral"]
    is_hype: bool
    evidence: str

TEXTS = pathlib.Path("data/s2_texts.txt").read_text().split("\n=====\n")

# Hand labels. dishes = dishes the text RECOMMENDS (what to order). area None = not stated.
# area_ok lists acceptable answers (Terrabyte's area is only implied via HITW).
GOLD = [
    [dict(name="Upahara Darshini", area_ok={"basavanagudi"}, dishes={"kadubu idli", "shavige bath", "dosa"},
          value_signal="worth_it", is_hype=False)],                      # unnamed bajji place: must NOT appear
    [dict(name="Sendhoor", area_ok={"koramangala"}, dishes={"masala dosa"},
          value_signal="worth_it", is_hype=False)],                      # "Udupi-style stores", "5 star hotels": must NOT appear
    [dict(name="Hole in the Wall", area_ok={"koramangala"}, dishes=set(),
          value_signal="not_worth_it", is_hype=True)],                   # UI text and username: ignore
    [dict(name="Terra byte", area_ok={"koramangala", None}, dishes=set(),
          value_signal="worth_it", is_hype=False),
     dict(name="Hole in the Wall", area_ok={None, "koramangala"}, dishes=set(),
          value_signal="not_worth_it", is_hype=True)],
    [dict(name="Koshys", area_ok={None, "bangalore", "bengaluru"}, dishes=set(),
          value_signal="not_worth_it", is_hype=True)],
]
ALIASES = {"hitw": "hole in wall"}  # after norm() drops "the"

PROMPT_V1 = ("Extract every eatery mentioned. Use only facts in the text; use null when unknown. "
             "evidence must be an exact substring of the text.\n\nTEXT:\n")
PROMPT_V2 = """You extract food places from a post about Bengaluru for a "must-try" guide.
Rules:
1. Only places with a proper name (e.g. "Asha Tiffins", "HITW"). Skip unnamed or generic places
   ("an Udupi place", "a cafe round the corner", "5 star hotels", "people's homes").
2. One entry per place, even if mentioned many times or by several commenters. Expand short names
   only if the text itself spells them out (HITW -> Hole in the Wall when both appear, else keep as written).
3. area: the neighbourhood the text gives or clearly implies (e.g. "across the road from X" takes X's area).
   A city name alone ("Bangalore") is null.
4. dishes: only dishes the text recommends ordering. Dishes called bad, ordinary or "nothing special" are excluded.
5. value_signal: worth_it if the writer recommends it; not_worth_it if they say it disappoints or is not
   worth the money/wait; else neutral. is_hype: true if the writer says it is popular/crowded/famous beyond
   what the food deserves.
6. price_inr only for an explicit rupee amount; otherwise null. Never guess.
7. Ignore website UI text (votes, "Share", usernames, timestamps).
8. evidence: an exact substring of the text (copy, don't paraphrase) that supports the entry.

TEXT:
"""
PROMPT_V3 = PROMPT_V2.replace(
    "4. dishes: only dishes the text recommends ordering. Dishes called bad, ordinary or \"nothing special\" are excluded.",
    "4. dishes: only specific named dishes the writer praises (e.g. \"kadubu idli\", \"masala dosa\"). Exclude dishes "
    "called bad, ordinary or \"nothing special\", dishes mentioned sarcastically or to mock other customers, "
    "and vague categories (\"breakfast\", \"brunch stuff\", \"snacks\"). An empty list is fine.")
assert PROMPT_V3 != PROMPT_V2

def norm(s):
    s = (s or "").lower().strip()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(r"\b(idly|idlis?)\b", "idli", s)
    s = re.sub(r"\b(cafe|coffee|restaurant|the)\b", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return ALIASES.get(s, s)

def norm_dish(s):
    s = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())
    s = re.sub(r"\b(idly|idlis?)\b", "idli", s)
    return re.sub(r"\s+", " ", s).strip()

def same_place(pred, gold):
    a, b = norm(pred).replace(" ", ""), norm(gold).replace(" ", "")
    return bool(a) and (a in b or b in a)

def wilson(k, n, z=1.96):
    if n == 0: return (float("nan"),) * 3
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0, c - h), min(1, c + h)

def score(preds_per_text):
    t = {f: [0, 0, 0] for f in ["place", "area", "value_signal", "is_hype", "dishes", "price_null", "evidence"]}
    errors = []
    for i, (preds, gold) in enumerate(zip(preds_per_text, GOLD)):
        used = set()
        for g in gold:
            m = next((j for j, p in enumerate(preds) if j not in used and same_place(p["name"], g["name"])), None)
            if m is None:
                t["place"][2] += 1; errors.append(f"T{i+1} MISSED {g['name']}"); continue
            used.add(m); p = preds[m]; t["place"][0] += 1
            for f, ok in [("area", (norm(p["area"]) or None) in {norm(a) if a else None for a in g["area_ok"]}),
                          ("value_signal", p["value_signal"] == g["value_signal"]),
                          ("is_hype", p["is_hype"] == g["is_hype"])]:
                t[f][0 if ok else 1] += 1
                if not ok: errors.append(f"T{i+1} {g['name']}: {f}={p[f]!r}")
            pd, gd = {norm_dish(d) for d in p["dishes"]}, {norm_dish(d) for d in g["dishes"]}
            tp = len(pd & gd)  # exact after norm(); "dosa" != "masala dosa"
            t["dishes"][0] += tp; t["dishes"][1] += len(pd) - tp; t["dishes"][2] += len(gd) - tp
            if pd != gd: errors.append(f"T{i+1} {g['name']}: dishes={sorted(pd)}")
        for j, p in enumerate(preds):
            ok_null = p["price_inr"] is None
            t["price_null"][0 if ok_null else 1] += 1
            ev = p["evidence"] in TEXTS[i]
            t["evidence"][0 if ev else 1] += 1
            if not ev: errors.append(f"T{i+1} {p['name']}: evidence not a substring")
            if j not in used:
                t["place"][1] += 1; errors.append(f"T{i+1} EXTRA {p['name']!r}")
    return t, errors

def run(model, prompt):
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    out, secs = [], []
    for text in TEXTS:
        for attempt in range(6):
            t0 = time.time()
            try:
                r = client.models.generate_content(model=model, contents=prompt + text,
                      config=types.GenerateContentConfig(response_mime_type="application/json",
                                                         response_schema=list[Spot], temperature=0))
                out.append([s.model_dump() for s in (r.parsed or [])]); secs.append(time.time() - t0); break
            except Exception as e:
                print(f"   retry {attempt+1} {type(e).__name__}: {str(e)[:120]}", file=sys.stderr)
                time.sleep(20 * (attempt + 1))
        else:
            raise SystemExit(f"{model} failed on a text")
        time.sleep(2)
    return out, secs

if __name__ == "__main__":
    results = {}
    out_path = pathlib.Path("data/s2_outputs.json")
    prompts = {"v1": PROMPT_V1, "v2": PROMPT_V2, "v3": PROMPT_V3}
    chosen = os.environ.get("S2_PROMPTS", "v1,v2").split(",")
    for model in sys.argv[1:] or ["gemini-3.5-flash-lite", "gemini-3.8-flash"]:
        for pname, prompt in [(k, prompts[k.split("#")[0]]) for k in chosen]:
            try:
                preds, secs = run(model, prompt)
            except SystemExit as e:
                print(f"\n== {model} prompt {pname}: GAVE UP ({e})"); continue
            results[f"{model}/{pname}"] = preds
            t, errs = score(preds)
            print(f"\n== {model} prompt {pname}  (median {sorted(secs)[len(secs)//2]:.1f}s/text)")
            tp, fp, fn = t["place"]
            print(f"   place: TP {tp} FP {fp} FN {fn} | precision {wilson(tp, tp+fp)[0]:.2f} "
                  f"[{wilson(tp, tp+fp)[1]:.2f}-{wilson(tp, tp+fp)[2]:.2f}] | recall {wilson(tp, tp+fn)[0]:.2f} "
                  f"[{wilson(tp, tp+fn)[1]:.2f}-{wilson(tp, tp+fn)[2]:.2f}]")
            for f in ["area", "value_signal", "is_hype", "price_null", "evidence"]:
                k, bad, _ = t[f]; p, lo, hi = wilson(k, k + bad)
                print(f"   {f}: {k}/{k+bad} correct ({p:.2f}, 95% CI {lo:.2f}-{hi:.2f})")
            dtp, dfp, dfn = t["dishes"]
            print(f"   dishes: TP {dtp} FP {dfp} FN {dfn}")
            for e in errs: print("     -", e)
    old = json.loads(out_path.read_text()) if out_path.exists() else {}
    out_path.write_text(json.dumps(old | results, indent=1, ensure_ascii=False))
