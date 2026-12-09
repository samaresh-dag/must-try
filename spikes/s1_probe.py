"""S1: one structured-extraction call per candidate model (key from .env, never printed)."""
import os, pathlib, time, json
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

TEXT = ("Skip the Udupi place near Brookefield, Asha Tiffins is 300m away - pudi masala dosa for Rs 60, "
        "totally worth it. Rameshwaram Cafe is fun once for the buzz but the queue is crazy.")
PROMPT = ("Extract every eatery mentioned. Use only facts in the text; use null when unknown. "
          "evidence must be an exact substring of the text.\n\nTEXT:\n" + TEXT)

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
for model in ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash-lite"]:
    t = time.time()
    try:
        r = client.models.generate_content(model=model, contents=PROMPT,
              config=types.GenerateContentConfig(response_mime_type="application/json",
                                                 response_schema=list[Spot], temperature=0))
        spots = r.parsed or []
        u = r.usage_metadata
        ok_ev = all(s.evidence in TEXT for s in spots)
        print(f"{model}: OK {time.time()-t:.1f}s | tokens in/out {u.prompt_token_count}/{u.candidates_token_count} | "
              f"{len(spots)} spots | evidence-substring {ok_ev}")
        for s in spots: print("   ", json.dumps(s.model_dump(), ensure_ascii=False))
    except Exception as e:
        msg = str(e)
        print(f"{model}: ERROR {type(e).__name__} {msg[:300]}")
    time.sleep(2)
