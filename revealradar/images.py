"""Card pictures found on the pages the tracker already reads.

1. collect(): when a page is read, every picture on it is saved with its alt text and the
   words just before and after it (a card list puts the card's name right there).
2. candidates(): for each card, every saved picture that names it in its alt text or file
   name, or sits right next to its name, with a score. Logos, booster packs and banners
   score low; official sites and card-list sites score higher.
3. save(): downloads the best picture for each card that has none yet and keeps it only if
   it really is a card-shaped image (portrait, about 5:7, big enough). Files go in images/auto/.

Pictures you add yourself (images/ folder or config.yaml) always win over these.
"""
from __future__ import annotations

import re
import struct
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import httpx

from . import extract as X

IMG_MD = re.compile(r"!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+[\"']([^\"']*)[\"'])?\s*\)")
IMG_HTML = re.compile(r"<img\b[^>]*>", re.I)
_ATTR = re.compile(r"""\b(src|data-src|data-lazy-src|alt|title)\s*=\s*["']([^"']*)["']""", re.I)
# Words that mean "not a single card": site chrome, products, symbols.
BAD = re.compile(r"\b(logo|icon|favicon|avatar|banner|booster|boosters|pack|packs|box|boxes|etb|tin|tins|blister|"
                 r"bundle|collection|sprite|emoji|badge|header|footer|ads?|sponsor\w*|button|placeholder|spinner|"
                 r"loading|profile|flag|symbol|thumbnail|preview grid|pixel|tracking|spacer)\b")
GOOD = re.compile(r"\b(card|scan|front|full art|illustration rare|sar|sir)\b")
TIER_BONUS = {"official_en": 15, "official_jp": 12, "tracker": 10, "press": 6, "community": 0}
MIN_SCORE = 35
CTX = 300
MAX_BYTES = 8_000_000


def _keyed(text: str) -> str:
    return f" {X.card_key(text)} "


def collect(store, base_url: str, content: str, page_url: str | None = None) -> int:
    """Remember every picture on a page with the words around it. `base_url` resolves
    relative links (the address after redirects); `page_url` is the page as the tracker knows it."""
    page_url = page_url or base_url
    found: list[tuple[int, int, str, str]] = []
    for m in IMG_MD.finditer(content):
        found.append((m.start(), m.end(), m.group(2), " ".join(x for x in (m.group(1), m.group(3)) if x)))
    for m in IMG_HTML.finditer(content):
        attrs = {k.lower(): v for k, v in _ATTR.findall(m.group(0))}
        src = attrs.get("data-src") or attrs.get("data-lazy-src") or attrs.get("src")
        if src:
            found.append((m.start(), m.end(), src, " ".join(x for x in (attrs.get("alt"), attrs.get("title")) if x)))
    found.sort()
    rows, kept = [], set()
    for i, (a, b, src, alt) in enumerate(found):
        if src.startswith("data:"):
            continue
        url = urljoin(base_url, src.strip())
        if not url.startswith(("http://", "https://")) or urlsplit(url).path.lower().endswith(".svg"):
            continue
        # Context stops at the neighbouring pictures, so a caption belongs to the picture it is under.
        lo = found[i - 1][1] if i else 0
        hi = found[i + 1][0] if i + 1 < len(found) else len(content)
        before = _strip(content[max(lo, a - CTX):a])
        after = _strip(content[b:min(hi, b + CTX)])
        if url in kept:
            continue
        kept.add(url)
        rows.append((url, alt[:300], before, after))
    store.replace_page_images(page_url, rows)
    return len(rows)


def _strip(s: str) -> str:
    """Words only: no link targets, tags or markdown, which carry other pictures' file names."""
    s = re.sub(r"\]\([^)]*\)|<[^>]+>|https?://\S+", " ", s)
    return re.sub(r"[#*_>\[\]|!]+", " ", s)


def _variants(name: str) -> list[str]:
    out = [_keyed(name)]
    if name.endswith(" ex"):
        out.append(_keyed(name[:-3]))
    return out


def _named(text: str, names: list[tuple[str, list[str]]]) -> str | None:
    """The card named in a short text (alt text, file name). The longest name wins, so
    "Mega Lucario Z ex" beats "Lucario"."""
    k = _keyed(text)
    best = None
    for key, vs in names:
        for v in vs:
            if v in k and (best is None or len(v) > best[1]):
                best = (key, len(v))
    return best[0] if best else None


def _nearest(before: str, after: str, names: list[tuple[str, list[str]]]) -> tuple[str, int] | None:
    """The card named closest to a picture, and how far away (in characters)."""
    kb, ka = _keyed(before), _keyed(after)
    best = None
    for key, vs in names:
        for v in vs:
            i = kb.rfind(v)
            if i >= 0:
                d = len(kb) - (i + len(v))
                if best is None or d < best[1] or d == best[1] and len(v) > best[2]:
                    best = (key, d, len(v))
            i = ka.find(v)
            if i >= 0:
                d = max(0, i - 1)
                if best is None or d < best[1] or d == best[1] and len(v) > best[2]:
                    best = (key, d, len(v))
    return (best[0], best[1]) if best else None


def score(row: dict, names: list[tuple[str, list[str]]], tier: str) -> tuple[str, int] | None:
    """Which card a saved picture shows, and how sure we are."""
    alt = row["alt"] or ""
    fname = unquote(Path(urlsplit(row["img_url"]).path).stem)
    words = f"{alt} {fname}".lower().replace("-", " ").replace("_", " ")
    key, pts = None, 0
    if (k := _named(alt, names)):
        key, pts = k, 50
    elif (k := _named(fname.replace("-", " ").replace("_", " "), names)):
        key, pts = k, 40
    elif (near := _nearest(row["ctx_before"] or "", row["ctx_after"] or "", names)):
        key, pts = near[0], max(5, 30 - near[1] // 12)
    if not key:
        return None
    pts += TIER_BONUS.get(tier, 0)
    if BAD.search(words):
        pts -= 40
    if GOOD.search(words):
        pts += 5
    if re.search(r"-(\d{2,3})x(\d{2,3})$", fname):      # WordPress thumbnail ("-150x210")
        pts -= 10
    return key, pts


def candidates(store, cards: list[dict], cfg: dict) -> dict[str, list[dict]]:
    """Per card key: pictures that may show it, best first."""
    names = [(c["key"], _variants(c["name"])) for c in cards]
    out: dict[str, list[dict]] = {}
    seen: set[tuple[str, str]] = set()
    for row in store.page_images():
        got = score(row, names, X.tier_for(row["page_url"], cfg))
        if not got or got[1] < MIN_SCORE or (got[0], row["img_url"]) in seen:
            continue
        seen.add((got[0], row["img_url"]))
        out.setdefault(got[0], []).append({"url": row["img_url"], "page_url": row["page_url"],
                                           "domain": X.domain(row["page_url"]), "score": got[1]})
    for v in out.values():
        v.sort(key=lambda r: -r["score"])
    return out


def size_of(data: bytes) -> tuple[str, int, int] | None:
    """(extension, width, height) from the file's first bytes, or None if it isn't a picture we know."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return ".png", w, h
    if data[:6] in (b"GIF87a", b"GIF89a"):
        w, h = struct.unpack("<HH", data[6:10])
        return ".gif", w, h
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8 " and len(data) >= 30:
            w, h = struct.unpack("<HH", data[26:30])
            return ".webp", w & 0x3FFF, h & 0x3FFF
        if chunk == b"VP8L" and len(data) >= 25:
            b = data[21:25]
            w = 1 + (((b[1] & 0x3F) << 8) | b[0])
            h = 1 + (((b[3] & 0xF) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6))
            return ".webp", w, h
        if chunk == b"VP8X" and len(data) >= 30:
            w = 1 + int.from_bytes(data[24:27], "little")
            h = 1 + int.from_bytes(data[27:30], "little")
            return ".webp", w, h
        return ".webp", 0, 0
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return ".jpg", w, h
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
        return ".jpg", 0, 0
    if data[4:12] in (b"ftypavif", b"ftypavis"):
        return ".avif", 0, 0
    return None


def card_shaped(w: int, h: int) -> bool:
    """A card is about 63 x 88 mm: portrait, height about 1.4 times the width."""
    if not w or not h:
        return True          # size unknown (AVIF, unusual JPEG): trust the score
    return w >= 180 and 1.25 <= h / w <= 1.55


def download(http: httpx.Client, url: str, referer: str) -> tuple[bytes | None, str]:
    try:
        with http.stream("GET", url, headers={"Referer": referer}) as r:
            if r.status_code >= 400:
                return None, f"HTTP {r.status_code}"
            ctype = r.headers.get("content-type", "")
            if ctype and not ctype.startswith(("image/", "application/octet-stream", "binary/")):
                return None, f"not a picture ({ctype.split(';')[0]})"
            buf = bytearray()
            for chunk in r.iter_bytes():
                buf += chunk
                if len(buf) > MAX_BYTES:
                    return None, "too large"
            return bytes(buf), ""
    except httpx.HTTPError as exc:
        return None, type(exc).__name__


def make_http() -> httpx.Client:
    return httpx.Client(timeout=15, follow_redirects=True,
                        headers={"User-Agent": "Mozilla/5.0 (compatible; revealradar card pictures)"})


def scan_pages(store, http: httpx.Client | None = None) -> dict[str, int]:
    """Read the HTML of pages whose pictures we don't know yet. The markdown Telem returns
    for a page often leaves its pictures out, so this goes to the page itself. Pages listed in
    config.yaml are looked at every time, since card lists add new cards."""
    stats = {"pages": 0, "pictures": 0, "failed": 0}
    own = http is None
    http = http or make_http()
    try:
        for p in store.pages():
            if not p["last_ok"] or p["last_error"]:
                continue
            seen = store.meta(f"pictures:{p['url']}")
            if seen not in (None, "0") and p["origin"] != "config":
                continue
            try:
                r = http.get(p["url"])
            except httpx.HTTPError:
                stats["failed"] += 1
                continue
            if r.status_code >= 400 or "html" not in r.headers.get("content-type", "html"):
                stats["failed"] += 1
                store.set_meta(f"pictures:{p['url']}", "-1")
                continue
            n = collect(store, str(r.url) if r.url else p["url"], r.text, page_url=p["url"])
            store.set_meta(f"pictures:{p['url']}", str(n) if n else "-1")
            stats["pages"] += 1
            stats["pictures"] += n
    finally:
        if own:
            http.close()
    return stats


def save(store, cards: list[dict], cfg: dict, image_dir: str | Path = "images", have: set[str] | None = None,
         http: httpx.Client | None = None, tries: int = 4) -> dict[str, int]:
    """Download the best picture for each card that has none of yours. Returns counts."""
    from .report import slug
    have = have or set()
    folder = Path(image_dir) / "auto"
    stats = {"saved": 0, "kept": 0, "rejected": 0, "no_match": 0}
    own = http is None
    http = http or make_http()
    try:
        cands = candidates(store, cards, cfg)
        for c in cards:
            s = slug(c["name"])
            if s in have:
                continue
            todo = cands.get(c["key"]) or []
            if not todo:
                stats["no_match"] += 1
                continue
            attempts = 0
            for cand in todo:
                d = store.download(cand["url"])
                if d and d["status"] == "ok" and d["file"] and Path(d["file"]).is_file():
                    stats["kept"] += 1
                    break
                if d and d["status"] == "bad":
                    continue
                if attempts >= tries:
                    break
                attempts += 1
                data, err = download(http, cand["url"], cand["page_url"])
                info = size_of(data) if data else None
                if not info:
                    store.set_download(cand["url"], "bad", error=err or "not a picture we can read")
                    stats["rejected"] += 1
                    continue
                ext, w, h = info
                if not card_shaped(w, h) or len(data) < 8000:
                    store.set_download(cand["url"], "bad", width=w, height=h,
                                       error=f"not card-shaped ({w}x{h}, {len(data)} bytes)")
                    stats["rejected"] += 1
                    continue
                folder.mkdir(parents=True, exist_ok=True)
                for old in folder.glob(f"{s}.*"):
                    old.unlink()
                dest = folder / f"{s}{ext}"
                dest.write_bytes(data)
                store.set_download(cand["url"], "ok", file=str(dest), width=w, height=h)
                stats["saved"] += 1
                break
    finally:
        if own:
            http.close()
    return stats


def chosen(store, cards: list[dict], cfg: dict) -> dict[str, dict]:
    """Per card key: the best picture already saved ({file, page_url, domain}). Offline."""
    out = {}
    cands = candidates(store, cards, cfg)
    for c in cards:
        for cand in cands.get(c["key"]) or []:
            d = store.download(cand["url"])
            if d and d["status"] == "ok" and d["file"] and Path(d["file"]).is_file():
                out[c["key"]] = {"file": d["file"], "page_url": cand["page_url"], "domain": cand["domain"]}
                break
    return out
