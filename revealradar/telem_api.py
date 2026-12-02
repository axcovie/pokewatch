"""Thin layer over the official Telem SDK (`pip install telem-sdk`).

Uses features from the SDK source (github.com/TelemAI/telem-python-sdk):
- search: batched queries in one call, include_domains, published_after, goal/context
  metadata, and session_id, so each source lane sub-agent gets its own Observe timeline
- fetch: no_cache (read live, never a cached copy), tier, inline markdown content, and
  per-URL status, http_status and provider
- monitors: agent monitors (agent=True, ttl), the /agent/changes feed read by cursor,
  and feedback to confirm or refute a fact
"""
from __future__ import annotations

from typing import Any

from telem import Telem
from telem.errors import NotFoundError, TelemError

__all__ = ["make_client", "search", "fetch", "TelemError", "NotFoundError"]


def make_client() -> Telem:
    """Uses TELEM_API_KEY (and TELEM_BASE_URL if set)."""
    return Telem()


def search(client: Telem, queries: list[str], *, session: str | None, goal: str,
           context: str, include_domains: list[str] | None = None,
           published_after: str | None = None, num_results: int = 8) -> tuple[list[dict], str]:
    """Run several queries as ONE interaction (Telem runs them concurrently).
    Returns (results, session_id). Results are de-duplicated by URL."""
    resp = client.search(
        queries if len(queries) > 1 else queries[0],
        num_results=num_results,
        include_domains=include_domains or None,
        published_after=published_after,
        goal=goal,
        context=context,
        session=session,
        auto_routing="accuracy",
    )
    seen: set[str] = set()
    out: list[dict] = []
    for run in resp.by_provider:
        for r in run.results:
            if not r.url or r.url in seen:
                continue
            seen.add(r.url)
            snippet = r.summary or " ".join(r.excerpt or []) or ""
            out.append({"url": r.url, "title": r.title, "snippet": snippet,
                        "publish_date": r.publish_date, "provider": r.provider or run.provider,
                        "query": run.query})
    return out, resp.session_id


def fetch(client: Telem, urls: list[str], *, session: str | None, no_cache: bool = True,
          tier: str = "extended", goal: str = "Read live stock and price",
          providers: list[str] | None = None, batch: int = 5,
          max_chars: int = 60000) -> tuple[list[dict], str]:
    """Read pages live as markdown. Returns (one result per URL, session_id).
    Telem accepts at most 5 URLs per fetch call, so larger lists are split. `providers`
    pins the fetch provider chain (None lets Telem route). `max_chars` keeps long store
    pages whole, since the stock button is often far down the page."""
    batch = max(1, min(5, batch))
    if len(urls) > batch:
        out, sid = [], session
        for i in range(0, len(urls), batch):
            part, sid2 = fetch(client, urls[i:i + batch], session=sid, no_cache=no_cache, tier=tier,
                               goal=goal, providers=providers, batch=batch, max_chars=max_chars)
            out += part
            sid = sid or sid2
        return out, sid
    resp = client.fetch(urls, no_cache=no_cache, tier=tier, inline_content=True,
                        inline_max_chars=max_chars, providers=providers,
                        content_format="markdown", session=session,
                        metadata={"goal": goal})
    out = []
    for r in resp.results:
        ok = r.status in ("succeeded", "success", "ok") and bool(r.content) and not (
            r.http_status and r.http_status >= 400)
        out.append({"url": r.url, "ok": ok, "content": r.content or "", "http_status": r.http_status,
                    "provider": r.provider, "status": r.status,
                    "error": (r.error or {}).get("message") if isinstance(r.error, dict) else r.error})
    return out, resp.session_id


def monitor_to_dict(m: Any) -> dict:
    return {"id": m.id, "query": m.query, "frequency": m.frequency, "status": m.status,
            "expires_at": m.expires_at,
            "agent": (m.agent_state.status if m.agent_state else None),
            "next_run_at": (m.agent_state.next_run_at if m.agent_state else None),
            "agent_note": getattr(m, "agent_note", None)}
