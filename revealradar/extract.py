"""Pull card names and set facts (dates, card count) out of text, with the wording around
each one: does the text call it official, a Japanese reveal, or a leak?

These are rules, so they are cautious: a card name counts only near a mention of this set
and not right next to another set's name. The optional Claude pass (llm.py) reads whole
pages and catches cards these rules miss (non-ex Pokémon in prose, for example).
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date
from urllib.parse import urlsplit

TIERS = ("official_en", "official_jp", "press", "tracker", "community")
LEVELS = {"official_en": 4, "japan": 3, "reported": 2, "leak": 1}
LEVEL_LABELS = {"official_en": "Official (English)", "japan": "Revealed in Japan",
                "reported": "Reported", "leak": "Leak / rumor"}

_LEAK = re.compile(r"\b(leak\w*|rumou?r\w*|unconfirmed|allegedly|reportedly leaked|datamin\w*|unverified|"
                   r"not (yet )?(been )?confirmed)\b", re.I)
_JAPAN = re.compile(r"\b(japanese (card|set|version|reveal)s?|aura seeker|in japan|from japan|japan'?s|"
                    r"\bjp\b|ハドウシーカー)", re.I)
_OFFICIAL = re.compile(r"\b(officially (revealed|announced|confirmed|shown)|revealed in english|official english"
                       r"|the pok[eé]mon company( international)? (has )?(announced|revealed|confirm\w*|showed)"
                       r"|press release|shown in english)\b", re.I)

STOP = {"pokemon", "pokémon", "the", "tcg", "mega", "evolution", "flowing", "fists", "card", "cards", "set",
        "booster", "elite", "trainer", "box", "japanese", "english", "new", "number", "day", "night", "next",
        "prev", "official", "secret", "special", "illustration", "rare", "ultra", "double", "full", "art",
        "stage", "basic", "ability", "attack", "weakness", "resistance", "retreat", "this", "that", "aura",
        "seeker", "collection", "premium", "league", "battle", "deck", "build", "home", "sets", "series",
        "other", "regular", "every", "each", "any", "all", "more", "some", "first", "last", "two", "three",
        "four", "five", "single", "multiple", "big", "best", "top", "chase", "list", "leak", "leaks", "leaked",
        "reveal", "reveals", "revealed", "spoiler", "spoilers", "update", "updated", "news", "complete", "upcoming"}

# One word of a card name: "Lucario", "Ho-Oh", "Porygon-Z", "Mr.", "Farfetch'd", "Nidoran♀", "Porygon2",
# or the "Z"/"X"/"Y" of a Mega form. Rules out shouting ("LEAKS"), emoji, numbers and cut-off words ("Throh…").
_NAME_WORD = re.compile(r"^(?:[A-Z][a-zé'’.♀♂]*(?:-[A-Za-z][a-z]*)*\d?|[ZXY])$")

_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
                                         "nov", "dec"], 1)}
MONTH = r"(January|February|March|April|Jan\.?|Feb\.?|Mar\.?|Apr\.?)"
_NAME = r"((?:Mega |Shiny |Team Rocket's |[A-Z][a-z]+'s )?[A-Z][a-zé'.\-]+(?: [A-Z][a-zé'.\-]+)?(?: [ZXY])?)"
P_JP = re.compile(_NAME + r"(?: (ex))?\s*\((?:Japanese|JP) card (?:#|no\.? ?)?(\d{1,3})\)")
P_LIST = re.compile(_NAME + r"(?: (ex))?\s+[—–-]\s+Flowing Fists Pok[eé]mon card")
P_EX = re.compile(r"\b((?:Mega |Team Rocket's |[A-Z][a-z]+'s |(?:Iron|Roaring|Walking|Raging|Gouging|Great|Scream|Brute"
                  r"|Flutter|Slither|Sandy|Ting|Chien|Wo|Chi|Tapu|Paldean|Alolan|Galarian|Hisuian|Dark|Radiant) )?"
                  r"[A-Z][a-zé\-]+(?: [ZXY])?) (ex)\b")
P_NUM = re.compile(_NAME + r"(?: (ex))?\s*[#(]?\s*(\d{3})/(\d{3})\b")


def norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in t if not unicodedata.combining(ch)).lower()


def card_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", norm(name)).strip()


def domain(url: str) -> str:
    host = urlsplit(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def tier_for(url: str, cfg: dict) -> str:
    """The most specific match wins, so pokebeach.com/forums is community even though
    pokebeach.com is press."""
    host, path = domain(url), urlsplit(url).path.lower()
    best, best_len = "community", -1
    for tier in TIERS:
        for d in cfg["sources"].get(tier) or []:
            dom, _, sub = d.partition("/")
            if (host == dom or host.endswith("." + dom)) and (not sub or path.startswith("/" + sub)):
                if len(d) > best_len:
                    best, best_len = tier, len(d)
    return best


def _mention_re(cfg: dict) -> re.Pattern:
    return re.compile("|".join(cfg["set"]["mentions"]), re.I)


def _other_re(cfg: dict) -> re.Pattern:
    return re.compile("|".join(re.escape(s) for s in cfg["set"]["other_sets"]), re.I)


def about_set(text: str, cfg: dict, head: int = 3000) -> bool:
    return bool(_mention_re(cfg).search(norm(text[:head])))


def level(tier: str, cue: str | None) -> str:
    """How much one claim counts, from who said it and how they framed it."""
    if tier == "official_en":
        return "official_en"
    if tier == "official_jp":
        return "japan"
    if tier == "community" or cue == "leak":
        return "leak"
    if cue == "official":
        return "official_en"
    if cue == "japan":
        return "japan"
    return "reported"


def _cue(window: str) -> str | None:
    if _LEAK.search(window):
        return "leak"
    if _OFFICIAL.search(window):
        return "official"
    if _JAPAN.search(window):
        return "japan"
    return None


def _quote(text: str, a: int, b: int, width: int = 110) -> str:
    """The words around a match, starting and ending on whole words."""
    lo, hi = max(0, a - width), min(len(text), b + width)
    if lo > 0:
        sp = text.find(" ", lo, a)
        lo = sp + 1 if sp >= 0 else lo
    if hi < len(text):
        sp = text.rfind(" ", b, hi)
        hi = sp if sp >= 0 else hi
    s = text[lo:hi]
    s = re.sub(r"[#*_>\[\]]+|\(http\S+\)", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= 230 else s[:230].rsplit(" ", 1)[0] + "…"


def _good_name(name: str) -> bool:
    """Looks like a card's name: a few capitalised words, nothing that only a headline would say."""
    words = name.replace("'s", "").replace("’s", "").split()
    if not words or len(words) > 5 or norm(words[0]) in STOP and words[0] != "Mega":
        return False
    if not all(_NAME_WORD.match(w) for w in words):
        return False
    core = [w for w in words if w not in ("Mega", "Shiny", "Team", "Rocket's", "Z", "X", "Y")]
    return bool(core) and all(norm(w) not in STOP for w in core) and len(name) <= 40


def clean_name(name: str) -> tuple[str | None, str | None]:
    """A card name as a monitor agent or a list wrote it -> (name, card number), or (None, None)
    if it isn't a card's name. "Bellsprout - 001/078" -> ("Bellsprout", "001/078")."""
    n = re.sub(r"\s+", " ", name or "").strip()
    num = None
    m = re.search(r"\s*[-–—#(]\s*#?(\d{1,3}/\d{2,3})\)?$", n)
    if m:
        n, num = n[:m.start()].strip(), m.group(1)
    base = n[:-3] if n.endswith(" ex") else n
    return (n, num) if _good_name(base) else (None, None)


def _near(rx: re.Pattern, text: str, a: int, b: int, width: int) -> bool:
    return bool(rx.search(norm(text[max(0, a - width):b + width])))


def _same_line_near(rx: re.Pattern, text: str, a: int, b: int, width: int) -> bool:
    ls = text.rfind("\n", 0, a) + 1
    le = text.find("\n", b)
    le = len(text) if le < 0 else le
    return bool(rx.search(norm(text[max(ls, a - width):min(le, b + width)])))


def extract_cards(text: str, cfg: dict, whole_page_about_set: bool | None = None) -> list[dict]:
    if not text:
        return []
    mention, other = _mention_re(cfg), _other_re(cfg)
    page_ok = about_set(text, cfg) if whole_page_about_set is None else whole_page_about_set
    found: dict[str, dict] = {}

    def add(m: re.Match, name: str, ex: str | None, jp: str | None = None, en: str | None = None,
            strict: bool = False, tied: bool = False):
        # "English Pawmo", "Meet Sigilyph": drop leading ordinary words picked up with the name.
        words = name.split()
        while len(words) > 1 and words[0] != "Mega" and norm(words[0]) in STOP | {"meet", "featuring", "with", "and"}:
            words = words[1:]
        name = " ".join(words)
        full = f"{name} ex" if ex else name
        if not _good_name(name):
            return
        a, b = m.start(), m.end()
        # "Delta Reign's Mega Rayquaza ex": another set named on the same line, close by.
        # Patterns that name this set themselves ("(Japanese card 030)", "— Flowing Fists
        # Pokémon card") are tied to it already.
        if not tied and _same_line_near(other, text, a, b, 90):
            return
        if strict and not _near(mention, text, a, b, 600):
            return
        if not strict and not page_ok and not _near(mention, text, a, b, 600):
            return
        k = card_key(full)
        win = text[max(0, a - 250):b + 250]
        c = found.setdefault(k, {"key": k, "name": full, "jp_number": None, "en_number": None,
                                 "quote": _quote(text, a, b), "cue": _cue(win)})
        c["jp_number"] = c["jp_number"] or jp
        c["en_number"] = c["en_number"] or en
        if jp and c["cue"] is None:
            c["cue"] = "japan"

    for m in P_JP.finditer(text):
        add(m, m.group(1), m.group(2), jp=m.group(3), tied=True)
    for m in P_LIST.finditer(text):
        add(m, m.group(1), m.group(2), tied=True)
    for m in P_NUM.finditer(text):
        add(m, m.group(1), m.group(2), en=f"{m.group(3)}/{m.group(4)}", strict=not page_ok)
    for m in P_EX.finditer(text):
        add(m, m.group(1), m.group(2), strict=not page_ok)
    return list(found.values())


def _iso(month: str, day: str, year: str | None) -> str | None:
    try:
        mo = _MONTHS[month[:3].lower()]
        return date(int(year or 2027), mo, int(day)).isoformat()
    except (KeyError, ValueError):
        return None


P_DATE = re.compile(MONTH + r"\s+(\d{1,2})(?!\d)(?:st|nd|rd|th)?,?\s*(20\d\d)?|(?<!\d)(\d{1,2})\s+" + MONTH + r",?\s*(20\d\d)?")
_RELEASE_WORD = re.compile(r"\b(?:releas\w*|launch\w*|hits? stores|hit shelves|arriv\w*|comes? out|street date|out on"
                           r"|release date)", re.I)
_WEAK_WORD = re.compile(r"\b(?:scheduled|expected|slated|due|set for|reported for)\b", re.I)
_PRE_WORD = re.compile(r"pre-?releases?", re.I)
_LIVE_WORD = re.compile(r"tcg live|pok[eé]mon tcg live", re.I)
P_COUNT = re.compile(r"\b(\d{2,3})\s+(?:total\s+)?cards\b", re.I)


def extract_facts(text: str, cfg: dict, whole_page_about_set: bool | None = None) -> list[dict]:
    """Release date, prerelease window, TCG Live date and card count claims."""
    if not text:
        return []
    mention, other = _mention_re(cfg), _other_re(cfg)
    page_ok = about_set(text, cfg) if whole_page_about_set is None else whole_page_about_set
    out: list[dict] = []
    seen = set()

    def ok_here(a: int, b: int) -> bool:
        if _same_line_near(other, text, a, b, 80):
            return False
        return page_ok or _near(mention, text, a, b, 400)

    def put(key: str, value: str, a: int, b: int):
        if (key, value) in seen or not ok_here(a, b):
            return
        seen.add((key, value))
        out.append({"key": key, "value": value, "quote": _quote(text, a, b),
                    "cue": _cue(text[max(0, a - 250):b + 250])})

    for m in P_DATE.finditer(text):
        if m.group(1):
            iso = _iso(m.group(1), m.group(2), m.group(3))
        else:
            iso = _iso(m.group(5), m.group(4), m.group(6))
        if not iso or not ("2026-12-01" <= iso <= "2027-06-30"):
            continue
        before = text[max(0, m.start() - 70):m.start()]
        a = m.start()
        # Day-first range, "from 23 to 31 January 2027": the date is the end, the start is before it.
        rng = re.search(r"(\d{1,2})\s*(?:to|-|–|and)\s*$", before) if not m.group(1) else None
        if rng:
            before = before[:rng.start()]
        # The keyword closest to the date (before it, or just after it as in a table row
        # "23–31 January 2027 | Flowing Fists prerelease events") decides what it is.
        # Weak words ("scheduled for") count only when no real keyword is near.
        after = text[m.end():m.end() + 50]
        cands = []
        for k, rx in (("live", _LIVE_WORD), ("pre", _PRE_WORD), ("rel", _RELEASE_WORD)):
            cands += [(len(before) - mm.end(), k) for mm in rx.finditer(before)]
            cands += [(mm.start() + 8, k) for mm in rx.finditer(after)]   # a little farther than "before"
        if not cands:
            cands = [(len(before) - mm.end(), "rel") for mm in _WEAK_WORD.finditer(before)]
        kind = min(cands)[1] if cands else None
        if rng and kind == "pre":
            start = _iso(m.group(5), rng.group(1), m.group(6))
            if start:
                put("prerelease_start", start, a - len(rng.group(0)), m.end())
            put("prerelease_end", iso, a, m.end())
            continue
        if kind == "live":
            put("tcg_live_date", iso, a, m.end())
        elif kind == "pre":
            put("prerelease_start", iso, a, m.end())
            tail = re.match(r"\s*(?:to|-|–|through|until|and)\s*(?:" + MONTH + r"\s+)?(\d{1,2})\b",
                            text[m.end():m.end() + 30])
            if tail:
                end = _iso(tail.group(1) or (m.group(1) or m.group(5)), tail.group(2), m.group(3) or m.group(6))
                if end:
                    put("prerelease_end", end, a, m.end() + tail.end())
        elif kind == "rel":
            put("release_date", iso, a, m.end())
    for m in P_COUNT.finditer(text):
        n = int(m.group(1))
        if 60 <= n <= 400:
            put("card_count", str(n), m.start(), m.end())
    return out


FACT_LABELS = {"release_date": "Release date", "prerelease_start": "Prereleases start",
               "prerelease_end": "Prereleases end", "tcg_live_date": "In Pokémon TCG Live",
               "card_count": "Cards in the set"}
