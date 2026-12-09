"""S1: list Gemini models available to this key (key read from .env, never printed)."""
import os, pathlib
for line in pathlib.Path(".env").read_text().splitlines():
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.strip())
from google import genai
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
rows = []
for m in client.models.list():
    acts = getattr(m, "supported_actions", None) or []
    if "generateContent" in acts:
        rows.append((m.name, getattr(m, "input_token_limit", None), getattr(m, "output_token_limit", None)))
for r in sorted(rows): print(*r, sep=" | ")
print("total generateContent models:", len(rows))
