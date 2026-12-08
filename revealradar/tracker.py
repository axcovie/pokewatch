"""Collect claims from three Telem features, then work out each card's and date's status.

sweep():     one batched search per source lane (official, press, trackers, community),
             each lane in its own Telem session. Claims come from titles and snippets;
             pages about the set are queued to be read in full.
read():      fetch the configured card-list pages live (no_cache) on every run, and newly
             found pages once. Unchanged pages (same content hash) are skipped. Rules extract
             claims; Claude, if a key is set, reads changed pages too.
ingest():    turn monitor-agent findings (qualified entities, fact quotes) into claims.
reconcile(): per card and per date value, the strongest claim decides the status:
             Official (English) > Revealed in Japan > Reported > Leak / rumor. Records events
             for new cards, upgrades (a leak getting confirmed), and new date values.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter

from . import extract as X
from . import images, llm, telem_api


def canonical_card(name: str) -> str:
    """Mega Evolution Pokémon are always ex cards, and "Lucario Z ex" is "Mega Lucario Z ex"."""
    n = re.sub(r"\s+", " ", name).strip()
    if re.match(r"^[A-Z][\w'.-]+ [ZXY] ex$", n) and not n.startswith("Mega "):
        n = "Mega " + n
    if n.startswith("Mega ") and not n.endswith(" ex"):
        n += " ex"
    return n


def alias(name: str, cfg: dict) -> str:
    """config.yaml `card_aliases`: a misspelled card name -> the right one."""
    fix = {X.card_key(k): v for k, v in (cfg.get("card_aliases") or {}).items()}
    return canonical_card(fix.get(X.card_key(name), name))


def _claim(store, cfg, *, kind, key, value, display, url, cue, quote, via, jp=None, en=None) -> bool:
    if kind == "card":
        display = alias(display, cfg)
        key = value = X.card_key(display)
    tier = X.tier_for(url, cfg)
    return store.add_claim({"kind": kind, "key": key, "value": value, "display": display, "url": url,
                            "domain": X.domain(url), "tier": tier, "cue": cue, "level": X.level(tier, cue),
                            "quote": quote, "via": via, "jp_number": jp, "en_number": en})


def claims_from_text(store, cfg, text: str, url: str, via: str, about: bool | None = None,
                     cue_override: str | None = None) -> int:
    n = 0
    for c in X.extract_cards(text, cfg, about):
        name = canonical_card(c["name"])
        k = X.card_key(name)
        n += _claim(store, cfg, kind="card", key=k, value=k, display=name, url=url,
                    cue=cue_override or c["cue"], quote=c["quote"], via=via, jp=c["jp_number"], en=c["en_number"])
    for f in X.extract_facts(text, cfg, about):
        # Japanese-reveal wording says nothing about an English date: only official or leak framing counts.
        cue = "leak" if cue_override == "leak" else (f["cue"] if f["cue"] in ("official", "leak") else None)
        n += _claim(store, cfg, kind="fact", key=f["key"], value=f["value"], display=f["value"], url=url,
                    cue=cue, quote=f["quote"], via=via)
    return n


def lane_domains(lane: dict, cfg: dict) -> list[str]:
    out = []
    for t in lane.get("domains_from") or []:
        out += [d.split("/")[0] for d in cfg["sources"].get(t) or []]
    return sorted(set(out + (lane.get("domains") or [])))


def sweep(store, client, cfg: dict, n: int = 8, max_new_pages: int = 12) -> dict[str, int]:
    stats = {}
    queued = 0
    for lane in cfg.get("lanes") or []:
        key = f"lane:{lane['key']}"
        results, sid = telem_api.search(
            client, lane["queries"], session=store.session(key), include_domains=lane_domains(lane, cfg),
            published_after=cfg.get("watch_since"), num_results=n,
            goal=f"Find what is known about the Pokémon TCG set {cfg['set']['name']}",
            context=f"revealradar sub-agent: {lane['key']}")
        store.save_session(key, sid)
        added = 0
        for r in results:
            text = f"{r.get('title') or ''}\n{r.get('snippet') or ''}"
            if not X.about_set(text, cfg):
                continue
            about = X.about_set(r.get("title") or "", cfg)
            added += claims_from_text(store, cfg, text, r["url"], f"search:{lane['key']}", about=about or False)
            tier = X.tier_for(r["url"], cfg)
            if tier != "community" and queued < max_new_pages and store.add_page(r["url"], tier, "search", r.get("title")):
                queued += 1
        stats[lane["key"]] = added
    stats["pages_queued"] = queued
    return stats


def _title(content: str) -> str | None:
    for ln in content.splitlines()[:40]:
        if re.match(r"#\s+\S", ln):
            return ln.lstrip("# ").strip()[:150]
    return None


def read(store, client, cfg: dict, use_llm: bool | None = None, model: str | None = None) -> dict:
    for u in cfg.get("pages") or []:
        store.add_page(u, X.tier_for(u, cfg), "config")
    pics = cfg.get("auto_images", True)
    pages = [p for p in store.pages() if p["origin"] == "config" or not p["last_ok"]]
    stats = {"read": 0, "failed": 0, "unchanged": 0, "claims": 0, "llm_pages": 0}
    if not pages:
        return stats
    res, sid = telem_api.fetch(client, [p["url"] for p in pages], session=store.session("lane:pages"),
                               goal=f"Read card lists and articles about {cfg['set']['name']}")
    store.save_session("lane:pages", sid)
    by_url = {r["url"]: r for r in res}
    changed = []
    for p in pages:
        r = by_url.get(p["url"]) or {"ok": False, "error": "no result returned"}
        if not r["ok"]:
            store.page_read(p["url"], False, r.get("provider"), error=r.get("error") or f"HTTP {r.get('http_status')}")
            stats["failed"] += 1
            continue
        content = r["content"]
        h = hashlib.sha256(content.encode()).hexdigest()[:16]
        if h == p["last_hash"]:
            store.page_read(p["url"], True, r.get("provider"), h)
            stats["unchanged"] += 1
            if pics:
                _pictures(store, p["url"], content)
            continue
        about = p["origin"] == "config" or X.about_set(content, cfg, head=6000)
        if not about:
            store.page_read(p["url"], False, r.get("provider"), error="page isn't about this set")
            stats["failed"] += 1
            continue
        title = _title(content)
        store.page_read(p["url"], True, r.get("provider"), h, title=title)
        if pics:
            _pictures(store, p["url"], content)
        stats["read"] += 1
        # A page that is about this set (a card list, or its title names the set) counts as a whole;
        # on any other page (a homepage, a calendar) a card or date counts only next to the set's name.
        dedicated = p["origin"] == "config" or X.about_set(f"{title or ''} {p['title'] or ''}", cfg)
        stats["claims"] += claims_from_text(store, cfg, content, p["url"], "page", about=dedicated)
        changed.append({"url": p["url"], "text": content})
    if changed and (llm.available() if use_llm is None else use_llm):
        for c in llm.read_pages(changed, cfg, model=model):
            name = canonical_card(c["display"]) if c["kind"] == "card" else c["display"]
            k = X.card_key(name) if c["kind"] == "card" else c["key"]
            v = k if c["kind"] == "card" else c["value"]
            cue = c["cue"] if c["kind"] == "card" or c["cue"] in ("official", "leak") else None
            stats["claims"] += _claim(store, cfg, kind=c["kind"], key=k, value=v, display=name, url=c["url"],
                                      cue=cue, quote=c["quote"], via="claude",
                                      jp=c.get("jp_number"), en=c.get("en_number"))
        stats["llm_pages"] = len(changed)
    return stats


def _pictures(store, url: str, content: str) -> None:
    # Only when the markdown has pictures; otherwise the pictures step reads the page's HTML.
    n = images.collect(store, url, content) if images.IMG_MD.search(content) or "<img" in content else 0
    if n:
        store.set_meta(f"pictures:{url}", str(n))


def recheck(store, cfg: dict) -> int:
    """Re-apply today's rules to claims saved by older ones, using each claim's saved words.
    Drops claims the rules no longer make (another product's cards, misread dates)."""
    pages = {p["url"]: p for p in store.pages()}
    dropped = 0
    # Monitor findings saved before names were checked: "Bellsprout - 001/078" becomes Bellsprout,
    # and headlines like "FULL LIST OF LEAKS" go. Misspellings in card_aliases join the right card.
    for c in store.claims("card"):
        if (c["via"] or "").startswith("monitor:"):
            name, num = X.clean_name(c["display"] or "")
        else:
            name, num = c["display"], None
        if name and alias(name, cfg) == c["display"]:
            continue
        store.delete_claims("id=?", (c["id"],))
        dropped += 1
        if name:
            nm = canonical_card(name)
            k = X.card_key(nm)
            _claim(store, cfg, kind="card", key=k, value=k, display=nm, url=c["url"], cue=c["cue"],
                   quote=c["quote"], via=c["via"], jp=c["jp_number"] or (num if c["via"] == "monitor:japan" else None),
                   en=c["en_number"])
    for c in store.claims():
        if not (c["via"] == "page" or (c["via"] or "").startswith("search:")) or not c["quote"]:
            continue
        p = pages.get(c["url"])
        if c["via"] == "page":
            about = bool(p) and (p["origin"] == "config" or X.about_set(p["title"] or "", cfg))
        else:
            about = X.about_set(c["quote"][:120], cfg)
        if c["kind"] == "card":
            got = {X.card_key(alias(x["name"], cfg)) for x in X.extract_cards(c["quote"], cfg, about)}
            keep = c["key"] in got
        else:
            got = {(x["key"], x["value"]) for x in X.extract_facts(c["quote"], cfg, about)}
            keep = (c["key"], c["value"]) in got
        if not keep:
            store.delete_claims("id=?", (c["id"],))
            dropped += 1
    return dropped


MONITOR_CUE = {"leaks": "leak", "japan": "japan"}


def ingest(store, cfg: dict) -> int:
    """Monitor-agent findings -> claims. Only entities the agent qualified, and fact quotes."""
    n = 0
    for m in store.monitors():
        done = int(store.meta(f"ingested:{m['key']}") or 0)
        top = done
        for c in sorted(store.changes(m["key"]), key=lambda r: r["seq"]):
            if c["seq"] <= done:
                continue
            top = max(top, c["seq"])
            after = c["after"] if isinstance(c["after"], dict) else {}
            url = after.get("url")
            if not url:
                continue
            cue = MONITOR_CUE.get(m["key"])
            via = f"monitor:{m['key']}"
            if c["kind"] == "entity_added" and after.get("status") == "qualified" and c["subject_name"]:
                # Agents also report posts and articles ("leak_report", "set"); only cards name a card.
                if after.get("kind") not in (None, "card"):
                    continue
                name, num = X.clean_name(c["subject_name"])
                if not name:
                    continue
                got = claims_from_text(store, cfg, f"{name}\n{after.get('quote') or ''}", url, via, about=True,
                                       cue_override=cue)
                # An agent watching card reveals names its entities after the card.
                if not got and m["key"] in ("reveals", "japan", "leaks") and len(name) <= 30:
                    nm = canonical_card(name)
                    k = X.card_key(nm)
                    got = _claim(store, cfg, kind="card", key=k, value=k, display=nm, url=url, cue=cue,
                                 quote=None, via=via, jp=num if m["key"] == "japan" else None)
                n += got
            elif c["kind"] in ("fact_added", "value_changed") and after.get("quote"):
                n += claims_from_text(store, cfg, after["quote"], url, via, about=True, cue_override=cue)
        store.set_meta(f"ingested:{m['key']}", str(top))
    return n


def clean_quote(q: str | None) -> str | None:
    """Readable source words: no table pipes, no half-word at the start."""
    if not q:
        return q
    q = re.sub(r"\s*(?:\|\s*)+", " · ", q).strip(" ·")
    if q and q[0].islower():
        sep = q.find(" · ")
        q = "…" + (q[sep + 3:] if 0 <= sep < 30 else q.split(" ", 1)[-1])
    return q


def _best(levels) -> str:
    return max(levels, key=lambda lv: X.LEVELS.get(lv, 0)) if levels else "leak"


def cards(store) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for c in store.claims("card"):
        if not X._good_name(c["display"].removesuffix(" ex")):   # junk from older rules
            continue
        groups.setdefault(c["key"], []).append(c)
    out = []
    for k, cl in groups.items():
        lvl = _best([c["level"] for c in cl])
        strong = [c for c in cl if c["level"] == lvl]
        name = Counter(c["display"] for c in strong).most_common(1)[0][0]
        srcs = {}
        # per site: the strongest claim, and among equals the one with the cleanest words
        for c in sorted(cl, key=lambda c: (-X.LEVELS.get(c["level"], 0), (c["quote"] or "").count("|"))):
            srcs.setdefault(c["domain"], c)
        out.append({"key": k, "name": name, "level": lvl, "label": X.LEVEL_LABELS[lvl],
                    "en_number": next((c["en_number"] for c in cl if c["en_number"]), None),
                    "jp_number": next((c["jp_number"] for c in cl if c["jp_number"]), None),
                    "first_seen": min(c["first_seen"] for c in cl), "n_sources": len(srcs),
                    "sources": [{"domain": d, "tier": c["tier"], "level": c["level"], "url": c["url"],
                                 "quote": clean_quote(c["quote"]), "via": c["via"]} for d, c in srcs.items()]})
    out.sort(key=lambda c: (-X.LEVELS[c["level"]], c["first_seen"], c["name"]))
    return out


def facts(store) -> list[dict]:
    groups: dict[str, dict[str, list[dict]]] = {}
    for c in store.claims("fact"):
        groups.setdefault(c["key"], {}).setdefault(c["value"], []).append(c)
    out = []
    for key in X.FACT_LABELS:
        if key not in groups:
            continue
        vals = []
        for v, cl in groups[key].items():
            srcs = {}
            for c in sorted(cl, key=lambda c: -X.LEVELS.get(c["level"], 0)):
                srcs.setdefault(c["domain"], c)
            lvl = _best([c["level"] for c in cl])
            vals.append({"value": v, "level": lvl, "label": X.LEVEL_LABELS[lvl], "n_sources": len(srcs),
                         "sources": [{"domain": d, "tier": c["tier"], "level": c["level"], "url": c["url"],
                                      "quote": clean_quote(c["quote"])} for d, c in srcs.items()]})
        vals.sort(key=lambda v: (-X.LEVELS[v["level"]], -v["n_sources"]))
        # A real disagreement needs at least two sources behind the other value; one-off
        # mentions are kept (under "values") but don't make the date "disputed".
        alts = [v for v in vals[1:] if v["n_sources"] >= 2 and X.LEVELS[v["level"]] >= X.LEVELS["reported"]]
        out.append({"key": key, "label": X.FACT_LABELS[key], "values": vals, "leading": vals[0],
                    "alternates": alts, "conflict": bool(alts)})
    return out


def reconcile(store, cfg: dict) -> dict[str, int]:
    """Compare today's statuses with the last run's and record what changed."""
    stats = {"new_cards": 0, "upgrades": 0, "new_values": 0}
    known = store.state("card")
    for c in cards(store):
        old = known.get((c["key"], ""))
        top = c["sources"][0]
        if old is None:
            store.add_event("new_card", c["name"], {"level": c["level"], "domain": top["domain"]}, top["url"])
            stats["new_cards"] += 1
        elif X.LEVELS[c["level"]] > X.LEVELS.get(old["level"], 0):
            kind = "confirmed" if c["level"] == "official_en" else "upgraded"
            store.add_event(kind, c["name"], {"from": old["level"], "to": c["level"], "domain": top["domain"]},
                            top["url"])
            stats["upgrades"] += 1
        else:
            continue
        store.set_state("card", c["key"], "", c["level"])
    fknown = store.state("fact")
    for f in facts(store):
        for v in f["values"]:
            old = fknown.get((f["key"], v["value"]))
            top = v["sources"][0]
            if old is None:
                others = [o["value"] for o in f["values"] if o["value"] != v["value"]]
                store.add_event("new_value", f["label"], {"key": f["key"], "value": v["value"], "level": v["level"],
                                                          "others": others, "domain": top["domain"]}, top["url"])
                stats["new_values"] += 1
            elif X.LEVELS[v["level"]] > X.LEVELS.get(old["level"], 0):
                store.add_event("upgraded", f"{f['label']}: {v['value']}",
                                {"from": old["level"], "to": v["level"], "domain": top["domain"]}, top["url"])
                stats["upgrades"] += 1
            else:
                continue
            store.set_state("fact", f["key"], v["value"], v["level"])
    return stats
