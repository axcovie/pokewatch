"""Optional: Claude reads whole pages and lists every card and date they mention for the
set, with how the page frames each one. Runs only when ANTHROPIC_API_KEY is set (and not
with --no-llm). The rules in extract.py always run too; this adds what they miss."""
from __future__ import annotations

import json
import os

import httpx

from .extract import card_key

PROMPT = """You read web pages about the upcoming Pokémon TCG set {name} (set code {code}, {number};
Japanese version: {japanese}). For each page, list only what the page itself says about THIS set.

Return JSON only: {{"pages": [{{"url": ..., "cards": [...], "facts": [...]}}]}}
- cards: {{"name": English card name as printed, e.g. "Mega Lucario Z ex" or "Riolu",
  "number": English number like "045/120" or null, "japanese_number": like "030" or null,
  "basis": one of "official_en" (shown in English by The Pokémon Company or described as an
  official English reveal), "japan" (revealed for the Japanese set), "reported" (listed or
  reported without saying where it came from), "leak" (called a leak, rumor or unconfirmed),
  "evidence": the page's words, at most 20 words}}
- facts: {{"key": one of "release_date", "prerelease_start", "prerelease_end", "tcg_live_date",
  "card_count", "value": ISO date YYYY-MM-DD, or a whole number for card_count, "basis": as above,
  "evidence": at most 20 words}}
Skip cards from other sets, cards only mentioned as comparisons, and anything not about {short}.
If a page has nothing, return empty lists for it."""

_CUE = {"official_en": "official", "japan": "japan", "leak": "leak", "reported": None}


def available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def parse(text: str) -> list[dict]:
    """The model's JSON as claims: [{url, kind, key, value, display, cue, quote, ...}]."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return []
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return []
    out = []
    for page in data.get("pages") or []:
        url = page.get("url")
        if not url:
            continue
        for c in page.get("cards") or []:
            name = (c.get("name") or "").strip()
            if not name or len(name) > 40:
                continue
            out.append({"url": url, "kind": "card", "key": card_key(name), "value": card_key(name),
                        "display": name, "cue": _CUE.get(c.get("basis")), "quote": (c.get("evidence") or "")[:200],
                        "en_number": c.get("number"), "jp_number": c.get("japanese_number")})
        for f in page.get("facts") or []:
            k, v = f.get("key"), str(f.get("value") or "").strip()
            if k in ("release_date", "prerelease_start", "prerelease_end", "tcg_live_date", "card_count") and v:
                out.append({"url": url, "kind": "fact", "key": k, "value": v, "display": v,
                            "cue": _CUE.get(f.get("basis")), "quote": (f.get("evidence") or "")[:200]})
    return out


def read_pages(pages: list[dict], cfg: dict, model: str | None = None, per_page: int = 9000) -> list[dict]:
    """pages: [{url, text}] -> claims. Sends up to 6 pages per request."""
    s = cfg["set"]
    system = PROMPT.format(name=s["name"], code=s["code"], number=s["number"], japanese=s["japanese"],
                           short=s["short"])
    out = []
    for i in range(0, len(pages), 6):
        chunk = [{"url": p["url"], "text": p["text"][:per_page]} for p in pages[i:i + 6]]
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
            json={"model": model or os.environ.get("REVEALRADAR_MODEL", "claude-haiku-5-5"), "max_tokens": 6000,
                  "system": system, "messages": [{"role": "user", "content": json.dumps(chunk)}]},
            timeout=240)
        resp.raise_for_status()
        out += parse("".join(b.get("text", "") for b in resp.json().get("content", [])))
    return out
