# PokeWatch

The command is `revealradar` (the `pokewatch` command belongs to the restock tracker).

What's actually official about the next Pokémon TCG set, what's only reported, and what's
still a leak, with the source for every card and date.

It's set up for **Mega Evolution—Flowing Fists** (FLO, ME07, the English version of
Japan's *Aura Seeker*). Reveals for a set like this are scattered across official
announcements, Japanese reveals, news sites, card-list sites and leak posts, and the
sources often disagree, even on the release date. PokeWatch collects all of it with
Telem and gives each card and date a status:

| Status | Meaning |
|---|---|
| **Official (English)** | The Pokémon Company International showed it, or a news site described an official English reveal |
| **Revealed in Japan** | Shown for the Japanese set; the English version is expected |
| **Reported** | News or card-list sites list it without saying where it came from |
| **Leak / rumor** | Only community posts (Reddit, X, forums), or sources calling it a leak |

The strongest claim wins. When a leak later appears in an official source, the digest and
dashboard say **Confirmed**. When two dates both have news-level support, the date is
flagged **Sources disagree**, with every value and who said it.

## How it uses Telem

- **Search lanes:** one batched search per run for each source group (official, press,
  card-list sites, community), limited to that group's domains, each in its own Telem
  session (its own sub-agent timeline in Observe).
- **Live page reads:** the card-list pages in `config.yaml` are re-read on every run
  without the cache, since they update as reveals come in. Articles found by search are
  read once. Pages that haven't changed are skipped.
- **Monitor agents (4):** official reveals, Japan (Aura Seeker), leaks and rumors, and
  dates and products. They run on Telem's side on a schedule. Only findings the agent
  qualified count.

The dashboard is written for people who don't follow Pokémon: a plain-language intro, a
"How sure are we?" ladder, a timeline, a glossary, and an illustrated tile per card. The
pictures are original (drawn from each card's name), not official card art; each card links
to its sources.

Optional: with `ANTHROPIC_API_KEY` set, Claude also reads every changed page and lists the
cards the rules can miss (non-ex Pokémon mentioned in prose, for example). Use `--no-llm`
to skip it.

## Setup

```bash
cd ~/Downloads/reveal-radar
python3 -m pip install -e .
export TELEM_API_KEY=tlm_...           # Telem console → API keys
export ANTHROPIC_API_KEY=sk-ant-...     # optional
revealradar setup                       # creates the 4 monitor agents
revealradar run                         # search, read pages, statuses, digest, dashboard
open dashboard/index.html
```

`run` prints each step as it goes and how long it took. Expect a few minutes: 4 searches,
and a handful of page reads in batches of 5.

## Commands

| Command | What it does |
|---|---|
| `run` | Agents → search → read pages → statuses → digest → dashboard |
| `cards` | Prints every card and date with its status and sources |
| `setup` | Creates the monitor agents (`--force` recreates them) |
| `changes` / `sweep` / `read` / `reconcile` | The steps of `run`, one at a time |
| `digest` / `dashboard` | Writes the Markdown digest / `dashboard/index.html` |
| `add-page URL` | Reads another page on every run |
| `forget DOMAIN` | Drops every claim from a site that turns out to be junk |
| `status [--remote]` | Pages with errors, claim counts, monitors |
| `verify MONITOR FACT_ID confirmed\|refuted` | Tells an agent whether a finding was right |
| `pictures` | Downloads the best picture found for each card (also part of `run`) |
| `teardown` | Deletes the monitors |

## Card pictures found automatically

Every page the tracker reads is also checked for pictures. A picture counts for a card when its
alt text or file name names the card, or the card's name sits right next to it (a card list's
caption). Logos, booster packs, boxes and banners score low; official sites and card-list sites
score higher. The best match is downloaded and kept only if it is card-shaped (portrait, about
5:7, at least 180 pixels wide); otherwise the next best is tried. Saved pictures go in
`images/auto/`, and the card's page on the dashboard says which site the picture came from.

A picture you add yourself (below) always wins. If an automatic one is wrong, add your own, or
set `auto_images: false` in `config.yaml` to turn the feature off.

## Your own card pictures

1. Run `revealradar images` to see the file name for each card, e.g. `mega-lucario-z-ex`.
2. Save the picture in the `images/` folder with that name, as `.png`, `.jpg` or `.webp`
   (capital letters and spaces in the name are fine: `Mega Lucario Z ex.png` works too).
3. Run `revealradar dashboard`.

Or, in `config.yaml`, map a card name to a file or an `https://` image link under `images:`.
Pictures are copied into `dashboard/images/`, so the dashboard folder works on its own.
Cards without a picture keep the generated pattern. If you'll share the dashboard publicly,
use pictures you have the right to use.

## Another set

Edit the `set:` block (name, code, Japanese name, the words that mean "this set"), the
lane queries, `pages:` and the monitor queries. Everything else carries over.

## Notes

- Card names and dates are collected automatically and can be wrong. Every card on the
  dashboard opens to its sources and their exact words, so check those before relying on one.
- Tests: `python3 -m pip install -e '.[dev]' && python3 -m pytest` (the real Telem SDK
  against a fake router, with invented pages).
- Not affiliated with The Pokémon Company or Nintendo.
