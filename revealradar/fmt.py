"""Readable text and links from a monitor agent change value (any JSON)."""
from __future__ import annotations

from .text import clean_snippet

CHANGE_TEXT_KEYS = ("summary", "text", "description", "value", "status", "title", "headline", "note")


def describe(value) -> str:
    """Readable text for a change's `after` value (any JSON)."""
    if value is None:
        return ""
    if isinstance(value, str):
        return clean_snippet(value, 400) or value.strip()[:200]
    if isinstance(value, dict):
        # Real agent changes: facts carry a "quote"; entity verdicts ("qualified", "unclear")
        # and run bookkeeping are not readable text.
        if isinstance(value.get("quote"), str) and value["quote"].strip():
            return clean_snippet(value["quote"], 400) or value["quote"].strip()[:300]
        if set(value) & {"discovered_via", "cause", "since_tick", "cost", "job_id"}:
            return ""
        for k in CHANGE_TEXT_KEYS:
            if isinstance(value.get(k), str) and value[k].strip():
                return clean_snippet(value[k], 400) or value[k].strip()[:200]
        parts = [f"{k.replace('_', ' ')}: {v}" for k, v in value.items()
                 if isinstance(v, (str, int, float)) and not str(k).endswith("id")]
        return "; ".join(parts)[:300]
    if isinstance(value, list):
        return "; ".join(filter(None, (describe(v) for v in value[:3])))
    return str(value)


def change_url(value) -> str | None:
    if isinstance(value, dict):
        for k in ("url", "source_url", "link"):
            if isinstance(value.get(k), str) and value[k].startswith("http"):
                return unwrap(value[k])
        for v in value.values():
            u = change_url(v)
            if u:
                return u
    if isinstance(value, list):
        for v in value:
            u = change_url(v)
            if u:
                return u
    return None


def unwrap(url: str) -> str:
    """Google redirect links (google.com/url?...q=...) -> the real URL when it's present."""
    from urllib.parse import parse_qs, urlparse
    u = urlparse(url)
    if u.hostname and u.hostname.endswith("google.com") and u.path == "/url":
        q = parse_qs(u.query).get("q", [""])[0] or parse_qs(u.query).get("url", [""])[0]
        if q.startswith("http"):
            return q
    return url
