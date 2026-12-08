"""The dashboard (one self-contained HTML page) and the Markdown digest."""
from __future__ import annotations

import json
import re
import shutil
from datetime import date, datetime, timezone
from pathlib import Path

from . import extract, images, tracker
from .extract import FACT_LABELS, LEVEL_LABELS
from .fmt import change_url, describe
from .page import TEMPLATE

SKIP_KINDS = {"run", "plan_changed", "compile"}


def change_rows(store, cfg: dict, undigested: bool = False) -> list[dict]:
    labels = {m["key"]: m.get("label", m["key"]) for m in cfg.get("monitors") or []}
    rows = []
    for c in store.changes(undigested=undigested):
        after = c["after"] if isinstance(c["after"], dict) else {}
        if c["kind"] in SKIP_KINDS or not c["subject_name"]:
            continue
        if c["kind"] == "entity_added" and after.get("status") not in (None, "qualified"):
            continue
        rows.append({"monitor": c["monitor_key"], "label": labels.get(c["monitor_key"], c["monitor_key"]),
                     "seq": c["seq"], "kind": c["kind"], "subject": c["subject_name"],
                     "text": describe(c["after"]), "url": change_url(c["after"]), "at": c["at"]})
    return rows


def nice_date(v: str) -> str:
    try:
        d = date.fromisoformat(v)
        return f"{d:%a}, {d:%b} {d.day}, {d.year}"
    except ValueError:
        return v


def event_text(e: dict) -> str:
    d = e["detail"]
    if e["kind"] == "new_card":
        return f"New card: {e['subject']} ({LEVEL_LABELS.get(d.get('level'), '')}, via {d.get('domain')})"
    if e["kind"] == "confirmed":
        return f"Confirmed: {e['subject']} is now official in English (was {LEVEL_LABELS.get(d.get('from'), d.get('from'))})"
    if e["kind"] == "upgraded":
        return f"{e['subject']}: {LEVEL_LABELS.get(d.get('from'), d.get('from'))} → {LEVEL_LABELS.get(d.get('to'), d.get('to'))}"
    if e["kind"] == "new_value":
        v = d["value"] if d.get("key") == "card_count" else nice_date(d["value"])
        others = [o if d.get("key") == "card_count" else nice_date(o) for o in d.get("others") or []]
        clash = f" — sources also say {', '.join(others)}" if others else ""
        return f"{e['subject']}: {v} ({LEVEL_LABELS.get(d.get('level'), '')}, via {d.get('domain')}){clash}"
    return f"{e['kind']}: {e['subject']}"


def _live_events(store, cs: list[dict], fs: list[dict]) -> list[dict]:
    """Events about cards or dates that are still on the board (a re-check can drop some)."""
    names = {c["name"] for c in cs}
    # Only the leading value and real alternatives; one-off mentions stay out of the feed.
    vals = {(f["key"], v["value"]) for f in fs for v in [f["leading"], *f["alternates"]]}
    out = []
    for e in store.events():
        d = e["detail"]
        if e["kind"] in ("new_card", "confirmed") and e["subject"] not in names:
            continue
        if e["kind"] == "new_value" and (d.get("key"), d.get("value")) not in vals:
            continue
        if e["kind"] == "new_value":
            d["others"] = [o for o in d.get("others") or [] if (d.get("key"), o) in vals]
        out.append(e)
    return out


def build_data(store, cfg: dict) -> dict:
    cs, fs = tracker.cards(store), tracker.facts(store)
    count = {lv: sum(1 for c in cs if c["level"] == lv) for lv in LEVEL_LABELS}
    pages = store.pages()
    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "set": cfg["set"], "cards": cs, "facts": fs, "counts": count,
        "events": [{**e, "text": event_text(e)} for e in _live_events(store, cs, fs)[:120]],
        "changes": change_rows(store, cfg)[:120],
        "monitors": [{"key": m["key"], "label": m.get("label", m["key"])} for m in cfg.get("monitors") or []],
        "levels": LEVEL_LABELS, "fact_labels": FACT_LABELS,
        "pages": {"total": len(pages), "ok": sum(1 for p in pages if p["last_ok"] and not p["last_error"]),
                  "last_run": store.meta("last_run")},
    }


IMAGE_TYPES = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif")


def slug(name: str) -> str:
    """"Mega Lucario Z ex" -> "mega-lucario-z-ex" (how image files are named)."""
    return re.sub(r"[^a-z0-9]+", "-", extract.norm(name)).strip("-")


def own_images(cards: list[dict], cfg: dict, image_dir: str | Path = "images") -> set[str]:
    """Slugs of the cards that have a picture you added (images/ folder or config.yaml)."""
    folder = Path(image_dir)
    have = {slug(k) for k in (cfg.get("images") or {})}
    if folder.is_dir():
        have |= {slug(f.stem) for f in folder.iterdir() if f.suffix.lower() in IMAGE_TYPES}
    import difflib
    names = [slug(c["name"]) for c in cards]
    for k in list(have - set(names)):
        close = difflib.get_close_matches(k, [n for n in names if n not in have], n=1, cutoff=0.86)
        if close:
            have.add(close[0])
    return have


def attach_images(cards: list[dict], cfg: dict, out: Path, image_dir: str | Path = "images",
                  auto: dict[str, dict] | None = None) -> int:
    """Give cards pictures. Yours first, two ways, both optional:
    1. a file in images/ named after the card: images/mega-lucario-z-ex.png
    2. config.yaml `images:` mapping a card name to a file path or an https:// URL.
    Then, for the rest, the best picture found on the pages read (`auto`, from images.chosen).
    Files are copied next to the dashboard so the page works on its own."""
    auto = auto or {}
    mapping = {slug(k): v for k, v in (cfg.get("images") or {}).items()}
    folder = Path(image_dir)
    files = {}
    if folder.is_dir():
        for f in folder.iterdir():
            if f.suffix.lower() in IMAGE_TYPES:
                files[slug(f.stem)] = f
    (out / "images").mkdir(exist_ok=True)
    # Forgive small typos in file names ("sigliyph-ex" -> Sigilyph ex, "z-x" -> "z-ex").
    import difflib
    names = [slug(c["name"]) for c in cards]
    for k in [k for k in files if k not in names]:
        close = difflib.get_close_matches(k, [n for n in names if n not in files], n=1, cutoff=0.86)
        if close:
            print(f"  using images/{files[k].name} for {close[0]} (close match)")
            files[close[0]] = files.pop(k)
    unused = [f.name for k, f in files.items() if k not in names]
    if unused:
        print(f"  ! no card matches these pictures: {', '.join(sorted(unused))}"
              " (run `revealradar images` for the names)")
    n = 0
    for c in cards:
        key = slug(c["name"])
        src = mapping.get(key) or files.get(key)
        found = None
        if not src and c["key"] in auto:
            found = auto[c["key"]]
            src = found["file"]
        if not src:
            continue
        if isinstance(src, str) and src.startswith(("http://", "https://")):
            c["image"] = src
        else:
            f = Path(src)
            if not f.is_file():
                print(f"  ! image for {c['name']} not found: {f}")
                continue
            dest = out / "images" / f"{key}{f.suffix.lower()}"
            for old in (out / "images").glob(f"{key}.*"):
                if old.resolve() != dest.resolve() and old.resolve() != f.resolve():
                    old.unlink()
            if f.resolve() != dest.resolve():
                shutil.copyfile(f, dest)
            c["image"] = f"images/{dest.name}"
        if found:
            c["image_from"] = {"domain": found["domain"], "url": found["page_url"]}
        n += 1
    return n


def dashboard(store, cfg: dict, out_dir: str | Path = "dashboard", sample: bool = False,
              image_dir: str | Path = "images") -> Path:
    data = build_data(store, cfg)
    data["sample"] = sample
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    auto = images.chosen(store, data["cards"], cfg) if cfg.get("auto_images", True) else {}
    data["images_used"] = attach_images(data["cards"], cfg, out, image_dir, auto)
    (out / "index.html").write_text(TEMPLATE.replace("__DATA__", json.dumps(data).replace("</", "<\\/")),
                                    encoding="utf-8")
    return out / "index.html"


def digest(store, cfg: dict, out_dir: str | Path = "digests") -> Path | None:
    events = store.events(undigested=True)
    rows = change_rows(store, cfg, undigested=True)
    if not events and not rows:
        return None
    s = cfg["set"]
    stamp = datetime.now()
    L = [f"# PokeWatch: {s['short']} — {stamp:%B %d, %Y %H:%M}", ""]
    order = {"confirmed": 0, "new_value": 1, "upgraded": 2, "new_card": 3}
    if events:
        L += ["## What changed", ""]
        for e in sorted(events, key=lambda e: order.get(e["kind"], 9)):
            L.append(f"- {event_text(e)}" + (f" — {e['url']}" if e["url"] else ""))
        L.append("")
    L += ["## Dates", ""]
    for f in tracker.facts(store):
        fmt = (lambda v: v) if f["key"] == "card_count" else nice_date
        lead = f["leading"]
        line = f"- **{f['label']}:** {fmt(lead['value'])} ({lead['label']}, {lead['n_sources']} source(s))"
        if f["conflict"]:
            alt = "; ".join(f"{fmt(v['value'])} ({v['label']}, {v['n_sources']})" for v in f["alternates"])
            line += f" — sources disagree: {alt}"
        L.append(line)
    L.append("")
    cs = tracker.cards(store)
    L += [f"## Cards ({len(cs)})", ""]
    for lv, label in LEVEL_LABELS.items():
        names = [c["name"] + (f" ({c['en_number']})" if c["en_number"] else "") for c in cs if c["level"] == lv]
        if names:
            L.append(f"- **{label}:** {', '.join(names)}")
    L.append("")
    for m in cfg.get("monitors") or []:
        mine = [r for r in rows if r["monitor"] == m["key"]]
        if mine:
            L += [f"## {m.get('label', m['key'])} (monitor agent)", ""]
            for r in mine[:12]:
                text = f": {r['text']}" if r["text"] and r["text"] != r["subject"] else ""
                L.append(f"- **{r['subject']}**{text}" + (f" — {r['url']}" if r["url"] else ""))
            L.append("")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{stamp:%Y-%m-%d-%H%M}.md"
    path.write_text("\n".join(L), encoding="utf-8")
    store.mark_digested([e["id"] for e in events], [(r["monitor"], r["seq"]) for r in rows])
    return path
