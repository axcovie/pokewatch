"""End-to-end: the real Telem SDK against a fake router (same wire format as the live runs of
the earlier projects). Every page, snippet and post here is invented test text."""
import json
import re
import shutil
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from telem import Telem

from revealradar import extract, llm, tracker
from revealradar.cli import main
from revealradar.store import Store

SEARCH = {
    "pokemon.com": [{"url": "https://www.pokemon.com/us/pokemon-news/flowing-fists-test",
                     "title": "Mega Lucario Z ex leads Pokémon TCG: Mega Evolution—Flowing Fists",
                     "summary": "Pokémon TCG: Mega Evolution—Flowing Fists releases on February 6, 2027, with Mega Lucario Z ex and Sigilyph ex."}],
    "pokebeach.com": [{"url": "https://www.pokebeach.com/2026/11/flowing-fists-test",
                       "title": "Flowing Fists: Mega Garchomp Z ex revealed in Japan",
                       "summary": "Flowing Fists is reported for February 5, 2027. Mega Garchomp Z ex appears in the Japanese set Aura Seeker."},
                      {"url": "https://www.pokebeach.com/2026/11/delta-reign-test",
                       "title": "Delta Reign prices settle", "summary": "Mega Rayquaza ex is the chase card."}],
    "reddit.com": [{"url": "https://www.reddit.com/r/PokemonTCG/comments/test/",
                    "title": "Flowing Fists leak: Mega Blastoise ex secret rare?",
                    "summary": "Unconfirmed leak says Mega Blastoise ex is in Flowing Fists."}],
}
PAGES = {
    "https://www.pokemon.com/us/pokemon-news/flowing-fists-test":
        "# Mega Lucario Z ex leads Pokémon TCG: Mega Evolution—Flowing Fists\n"
        "Pokémon TCG: Mega Evolution—Flowing Fists releases on February 6, 2027. Meet Mega Lucario Z ex and Sigilyph ex.\n",
    "https://tcgwatchtower.com/pokemon/sets/mega-evolution/flowing-fists/cards":
        "# Flowing Fists Card List\nComing soon in English\nPawmo (Japanese card 024), Flowing Fists preview\n"
        "Mega Absol Z ex (Japanese card 030), Flowing Fists preview\n",
    "https://pokecottage.com/sets/flowing-fists-card-list":
        "# Flowing Fists card list\nFlowing Fists (ME7) releases February 5, 2027, with prerelease events beginning January 23.\n"
        "Riolu — Flowing Fists Pokémon card\nMega Lucario Z - Flowing Fists Pokémon card\n"
        "PREV: DELTA REIGN CARD LIST. Delta Reign's chase card is Mega Rayquaza ex.\n",
    "https://www.dittobase.com/tcg/events/flowing-fists-release":
        "# Flowing Fists Release\nPokémon TCG: Mega Evolution—Flowing Fists releases on Saturday, February 6, 2027. "
        "It arrives in Pokémon TCG Live on February 4, 2027.\n",
    "https://www.cardrake.com/expansions/me07": "# Flowing Fists: master set guide\nPrereleases from 23 to 31 January 2027.\n",
    "https://www.pokebeach.com/2026/11/flowing-fists-test":
        "# Flowing Fists: Mega Garchomp Z ex revealed in Japan\nThe Japanese set Aura Seeker showed Mega Garchomp Z ex (Japanese card 041).\n",
}


class FakeRouter:
    def __init__(self):
        self.calls, self.n, self.monitors, self.changes = [], 0, {}, {}
        self.search = json.loads(json.dumps(SEARCH))
        self.pages = dict(PAGES)

    def __call__(self, req):
        path, method = req.url.path, req.method
        body = json.loads(req.content) if req.content else {}
        self.calls.append((method, path, body))
        if path == "/v1/interactions":
            doms = body.get("options", {}).get("include_domains") or body.get("include_domains") or \
                (body.get("metadata") or {}).get("include_domains") or []
            raw = json.dumps(body)
            res = [r for d, rs in self.search.items() if f'"{d}"' in raw for r in rs]
            return httpx.Response(200, json={
                "normalized_schema_version": 2, "status": "succeeded",
                "session_id": body.get("session_id") or f"ses_{len(self.calls)}", "interaction_id": "i",
                "preprocessor_runs": [{"preprocessor_name": "exa", "status": "succeeded", "batch_index": 0,
                                       "query": "q", "output_payload": {"results": res}}]})
        if path == "/v1/fetch":
            assert len(body["urls"]) <= 5
            runs = []
            for i, u in enumerate(body["urls"]):
                c = self.pages.get(u)
                row = ({"url": u, "status": "succeeded", "content": c, "provider": "exa", "http_status": 200} if c
                       else {"url": u, "status": "failed", "provider": "exa", "http_status": 403,
                             "error": {"message": "blocked"}})
                runs.append({"preprocessor_name": "web_fetch", "batch_index": i, "query": u, "status": row["status"],
                             "output_payload": {"fetched_results": [row]}})
            return httpx.Response(200, json={"status": "succeeded", "session_id": body.get("session_id") or "ses_f",
                                             "interaction_id": "f", "preprocessor_runs": runs})
        if path == "/v1/monitors" and method == "POST":
            self.n += 1
            m = {"id": f"mon_{self.n}", "query": body["query"], "frequency": body["options"]["frequency"],
                 "status": "active", "session_id": "s", "created_at": "2026-12-02T00:00:00Z",
                 "expires_at": "2027-01-01T00:00:00Z", "agent_state": {"engine": "v4", "status": "compiling"}}
            self.monitors[m["id"]] = m
            return httpx.Response(201, json=m)
        m = re.match(r"^/v1/monitors/([^/]+)(/agent/changes)?$", path)
        if m and m.group(2):
            cur = int(parse_qs(urlparse(str(req.url)).query).get("cursor", ["0"])[0])
            allc = self.changes.get(m.group(1), [])
            items = [c for c in allc if c["seq"] > cur]
            wm = max([c["seq"] for c in allc] or [0])
            return httpx.Response(200, json={"changes": items, "next_cursor": wm, "watermark": wm})
        return httpx.Response(404, json={"detail": "nope"})


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    shutil.copy(Path(__file__).parent.parent / "config.yaml", tmp_path / "config.yaml")
    router = FakeRouter()
    client = Telem(api_key="tlm_test", base_url="https://router.test")
    client._client = httpx.Client(transport=httpx.MockTransport(router), headers=client._headers())
    return router, client


def card_map(s):
    return {c["name"]: c for c in tracker.cards(s)}


def test_full_flow(env):
    router, client = env
    assert main(["setup"], client=client) == 0
    assert len(router.monitors) == 4
    assert main(["run"], client=client) == 0
    s = Store("revealradar.db")
    cm = card_map(s)
    assert cm["Mega Lucario Z ex"]["level"] == "official_en"          # pokemon.com
    assert cm["Sigilyph ex"]["level"] == "official_en"
    assert cm["Mega Absol Z ex"]["level"] == "japan" and cm["Mega Absol Z ex"]["jp_number"] == "030"
    assert cm["Mega Garchomp Z ex"]["level"] == "japan" and cm["Mega Garchomp Z ex"]["jp_number"] == "041"
    assert cm["Pawmo"]["level"] == "japan" and cm["Riolu"]["level"] == "reported"
    assert cm["Mega Blastoise ex"]["level"] == "leak"
    assert "Mega Rayquaza ex" not in cm                                # another set's card
    # "Mega Lucario Z" on the card list and "Mega Lucario Z ex" elsewhere are one card
    assert sum(1 for n in cm if "Lucario" in n) == 1

    f = {x["key"]: x for x in tracker.facts(s)}
    assert f["release_date"]["conflict"] is True
    assert f["release_date"]["leading"]["value"] == "2027-02-06"       # official beats reported
    assert {v["value"]: v["level"] for v in f["release_date"]["values"]} == {"2027-02-05": "reported",
                                                                             "2027-02-06": "official_en"}
    assert f["prerelease_start"]["leading"]["value"] == "2027-01-23"
    assert f["prerelease_end"]["leading"]["value"] == "2027-01-31"
    assert f["tcg_live_date"]["leading"]["value"] == "2027-02-04"

    # one batched search per lane, each in its own session; pages fetched <=5 per call
    searches = [c for c in router.calls if c[1] == "/v1/interactions"]
    assert len(searches) == 4 and all("revealradar sub-agent" in c[2]["metadata"]["context"] for c in searches)
    pages = {p["url"]: p for p in s.pages()}
    assert "https://www.pokebeach.com/2026/11/flowing-fists-test" in pages               # queued from search
    assert "https://www.reddit.com/r/PokemonTCG/comments/test/" not in pages              # community: not read
    assert pages["https://billsarchive.com/flowing-fists.html"]["last_error"]             # 403 recorded
    assert [u for u, p in pages.items() if p["last_error"]] == ["https://billsarchive.com/flowing-fists.html"], \
        {u: p["last_error"] for u, p in pages.items() if p["last_error"]}

    kinds = [e["kind"] for e in s.events()]
    assert kinds.count("new_card") == len(cm) and "new_value" in kinds
    d = next(Path("digests").glob("*.md")).read_text()
    assert "sources disagree" in d and "Mega Blastoise ex" in d

    # Second run: pokemon.com now shows Mega Blastoise ex; a leaks agent names Mega Glimmora ex.
    router.search["pokemon.com"][0]["summary"] += " Mega Blastoise ex is also in Flowing Fists."
    mon = {m["key"]: m["monitor_id"] for m in s.monitors()}
    router.changes[mon["leaks"]] = [
        {"seq": 1, "monitor_id": "m", "type": "new_object", "kind": "entity_added", "subject": {"entity_id": "e1", "name": "Mega Glimmora ex"},
         "before": None, "after": {"url": "https://x.com/someone/status/1", "kind": "card", "status": "qualified"},
         "fact_ids": [], "at": "2026-12-02T01:00:00Z"},
        {"seq": 2, "monitor_id": "m", "type": "new_object", "kind": "entity_added", "subject": {"entity_id": "e2", "name": "Random guess"},
         "before": None, "after": {"url": "https://x.com/b", "kind": "card", "status": "unclear"},
         "fact_ids": [], "at": "2026-12-02T01:00:00Z"},
        {"seq": 3, "monitor_id": "m", "type": "run", "kind": "run", "subject": {"entity_id": "run", "name": None}, "before": None, "after": {"cost": {"total": 0.1}},
         "fact_ids": [], "at": "2026-12-02T01:00:00Z"},
    ]
    fetches_before = len([c for c in router.calls if c[1] == "/v1/fetch"])
    assert main(["run"], client=client) == 0
    cm = card_map(s)
    assert cm["Mega Blastoise ex"]["level"] == "official_en"
    assert cm["Mega Glimmora ex"]["level"] == "leak"
    assert "Random Guess" not in cm and "Random guess" not in cm
    assert any(e["kind"] == "confirmed" and e["subject"] == "Mega Blastoise ex" for e in s.events())
    assert "Confirmed: Mega Blastoise ex" in sorted(Path("digests").glob("*.md"))[-1].read_text()
    # config pages are re-read every run; the article read last time is not fetched again
    second = [c for c in router.calls if c[1] == "/v1/fetch"][fetches_before:]
    urls = [u for c in second for u in c[2]["urls"]]
    assert "https://www.pokebeach.com/2026/11/flowing-fists-test" not in urls
    assert "https://pokecottage.com/sets/flowing-fists-card-list" in urls

    assert main(["dashboard"], client=client) == 0
    html = Path("dashboard/index.html").read_text()
    data = json.loads(re.search(r"const D=(\{.*?\});const \$", html, re.S).group(1))
    assert data["counts"]["official_en"] == 3 and data["facts"][0]["conflict"] is True


def test_rules():
    import yaml
    cfg = yaml.safe_load(open(Path(__file__).parent.parent / "config.yaml"))
    assert extract.tier_for("https://www.pokebeach.com/forums/threads/x", cfg) == "community"
    assert extract.tier_for("https://www.pokebeach.com/2026/11/x", cfg) == "press"
    assert extract.tier_for("https://www.pokemon-card.com/ex/m7/", cfg) == "official_jp"
    assert extract.level("press", "leak") == "leak" and extract.level("community", "official") == "leak"
    assert extract.level("press", "official") == "official_en" and extract.level("tracker", None) == "reported"
    assert tracker.canonical_card("Lucario Z ex") == "Mega Lucario Z ex"
    assert tracker.canonical_card("Mega Glimmora") == "Mega Glimmora ex"
    f = extract.extract_facts("Flowing Fists is a Pokémon trading card game expansion released on February 5, 2027, "
                              "with 0 cards to collect.", cfg)
    assert [(x["key"], x["value"]) for x in f] == [("release_date", "2027-02-05")]   # "0 cards" is a placeholder
    names = [c["name"] for c in extract.extract_cards("The Pokémon Company showed Mega Evolution ex cards in Flowing Fists", cfg)]
    assert names == []


def test_llm_parse():
    text = 'Sure: {"pages": [{"url": "https://a.test", "cards": [{"name": "Riolu", "number": "045/120", ' \
           '"japanese_number": null, "basis": "official_en", "evidence": "Riolu was shown in English"}], ' \
           '"facts": [{"key": "release_date", "value": "2027-02-06", "basis": "reported", "evidence": "out Feb 6"}]}]}'
    out = llm.parse(text)
    assert out[0]["display"] == "Riolu" and out[0]["cue"] == "official" and out[0]["en_number"] == "045/120"
    assert out[1]["key"] == "release_date" and out[1]["cue"] is None
    assert llm.parse("no json here") == []


def test_your_own_images(env, tmp_path):
    router, client = env
    main(["setup"], client=client)
    main(["run", "--no-llm"], client=client)
    Path("images").mkdir()
    Path("images/Mega-Lucario-Z-ex.PNG").write_bytes(b"\x89PNG fake")
    Path("images/notes.txt").write_text("not an image")
    Path("images/sigliyph-ex.png").write_bytes(b"\x89PNG fake")      # typo: still matches Sigilyph ex
    Path("images/mewtwo-ex.png").write_bytes(b"\x89PNG fake")        # no such card: reported, not used
    import yaml
    cfg = yaml.safe_load(open("config.yaml"))
    cfg["images"] = {"Riolu": "https://img.test/riolu.png", "Pawmo": "missing/file.png"}
    Path("config.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True))
    assert main(["dashboard"], client=client) == 0
    html = Path("dashboard/index.html").read_text()
    data = json.loads(re.search(r"const D=(\{.*?\});const \$", html, re.S).group(1))
    imgs = {c["name"]: c.get("image") for c in data["cards"]}
    assert imgs["Mega Lucario Z ex"] == "images/mega-lucario-z-ex.png"
    assert Path("dashboard/images/mega-lucario-z-ex.png").exists()
    assert imgs["Riolu"] == "https://img.test/riolu.png"
    assert imgs["Sigilyph ex"] == "images/sigilyph-ex.png"
    assert imgs["Pawmo"] is None and data["images_used"] == 3
