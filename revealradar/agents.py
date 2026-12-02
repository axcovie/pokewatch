"""Telem monitor agents: create them, read their changes feed, and label facts.

A monitor agent runs its query on a schedule, keeps the items that match, and reports
what changed as a stream: entity_added, value_changed, fact_status_changed, alert, run,
plan_changed. We read the stream from a saved cursor, so no change is missed or repeated.
"""
from __future__ import annotations

from datetime import datetime, timezone

from . import telem_api


def _expired(expires_at: str | None) -> bool:
    if not expires_at:
        return False
    try:
        exp = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    return (exp if exp.tzinfo else exp.replace(tzinfo=timezone.utc)) <= datetime.now(timezone.utc)


def setup(store, client, cfg: dict, force: bool = False, ttl: str = "30d") -> list[str]:
    """Create or renew one monitor agent per configured topic (idempotent)."""
    log = []
    existing = {m["key"]: m for m in store.monitors()}
    for t in cfg.get("monitors") or []:
        cur = existing.get(t["key"])
        if cur and not force and cur["query"] == t["query"] and cur["status"] == "active" \
                and not _expired(cur["expires_at"]):
            if cur["frequency"] != t.get("frequency"):
                client.monitors.update(cur["monitor_id"], frequency=t["frequency"])
                store.set_monitor(t["key"], frequency=t["frequency"])
                log.append(f"~ {t['key']}: frequency -> {t['frequency']}")
            else:
                log.append(f"= {t['key']}: active")
            continue
        if cur:
            try:
                client.monitors.delete(cur["monitor_id"])
            except telem_api.TelemError:
                pass
        try:
            m = client.monitors.create(
                t["query"], frequency=t.get("frequency", "1d"), ttl=ttl, agent=True,
                include_domains=t.get("include_domains"),
                metadata={"goal": t.get("label", t["key"]), "context": f"revealradar monitor: {t['key']}"})
        except telem_api.TelemError as exc:
            # One monitor failing (plan limit, temporary outage) shouldn't stop the others.
            log.append(f"! {t['key']}: not created ({exc}). The rest still work; "
                       f"run `revealradar setup` again later to retry.")
            continue
        d = telem_api.monitor_to_dict(m)
        store.save_monitor(t["key"], d)
        note = f" (agent: {d['agent_note']})" if d.get("agent_note") else ""
        log.append(f"+ {t['key']}: created {d['id']}, agent {d['agent'] or 'not started'}{note}")
    return log


def read_changes(store, client, limit: int = 200) -> dict[str, int]:
    """Read every new change from each monitor agent, from its saved cursor."""
    counts: dict[str, int] = {}
    for m in store.monitors():
        if m["status"] != "active":
            continue
        cursor, new = m["cursor"], 0
        try:
            while True:
                page = client.monitors.changes(m["monitor_id"], cursor=cursor, limit=limit)
                for c in page.changes:
                    if store.add_change(m["key"], c.model_dump()):
                        new += 1
                start, cursor = cursor, max(cursor, page.next_cursor)
                # Caught up: empty page, cursor at the watermark, or a page that didn't move.
                if not page.changes or cursor >= page.watermark or cursor <= start:
                    break
        except telem_api.NotFoundError:
            store.set_monitor(m["key"], status="ended")
            print(f"! {m['key']}: monitor or its agent not found; run `revealradar setup` to recreate")
        except telem_api.TelemError as exc:
            print(f"! {m['key']}: {exc}")
        store.set_monitor(m["key"], cursor=cursor)
        counts[m["key"]] = new
    return counts


def agent_status(store, client) -> list[dict]:
    out = []
    for m in store.monitors():
        try:
            d = telem_api.monitor_to_dict(client.monitors.get(m["monitor_id"]))
            out.append({"key": m["key"], **d, "cursor": m["cursor"]})
        except telem_api.TelemError as exc:
            out.append({"key": m["key"], "status": "error", "agent": str(exc), "cursor": m["cursor"]})
    return out


def feedback(store, client, monitor_key: str, fact_id: str, verdict: str) -> str:
    m = next((x for x in store.monitors() if x["key"] == monitor_key), None)
    if m is None:
        raise SystemExit(f"No monitor named {monitor_key!r}. Run `revealradar status --remote`.")
    res = client.monitors.feedback(m["monitor_id"], fact_id, verdict)
    return res.status
