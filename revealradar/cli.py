"""revealradar (PokeWatch): what's official, what's reported, and what's still a leak for an upcoming
Pokémon TCG set, collected with Telem."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import yaml

from . import agents, extract, images, llm, report, telem_api, tracker
from .store import Store, now_iso


def load_config(path: str) -> dict:
    cfg = yaml.safe_load(Path(path).read_text()) or {}
    for key in ("set", "sources"):
        if not cfg.get(key):
            raise SystemExit(f"{path} is missing '{key}'")
    return cfg


def cmd_setup(a, store, client, cfg):
    for u in cfg.get("pages") or []:
        store.add_page(u, extract.tier_for(u, cfg), "config")
    for line in agents.setup(store, client, cfg, force=a.force):
        print(line)
    print("Monitor agents plan their work first; their findings show up in later runs.")


def cmd_changes(a, store, client, cfg):
    got = agents.read_changes(store, client)
    for k, n in got.items():
        print(f"  {k:<10} +{n} changes")
    print(f"  {tracker.ingest(store, cfg)} new claims from agent findings")


def cmd_sweep(a, store, client, cfg):
    s = tracker.sweep(store, client, cfg, n=a.n)
    for k, v in s.items():
        if k != "pages_queued":
            print(f"  {k:<10} +{v} claims")
    print(f"  {s['pages_queued']} new pages queued to read")


def cmd_read(a, store, client, cfg):
    use = False if a.no_llm else None
    if use is None and not llm.available():
        print("  (ANTHROPIC_API_KEY not set: rules only. Set it to have Claude read the pages too.)")
    s = tracker.read(store, client, cfg, use_llm=use, model=a.model)
    print(f"  read {s['read']} pages ({s['unchanged']} unchanged, {s['failed']} failed), +{s['claims']} claims"
          + (f", Claude read {s['llm_pages']}" if s["llm_pages"] else ""))


def cmd_reconcile(a, store, client, cfg):
    gone = tracker.recheck(store, cfg)
    if gone:
        print(f"  dropped {gone} older claims that today's rules no longer support")
    s = tracker.reconcile(store, cfg)
    print(f"  {s['new_cards']} new cards, {s['upgrades']} status upgrades, {s['new_values']} new date values")
    for e in store.events(undigested=True)[:15]:
        print(f"  · {report.event_text(e)}")


def cmd_digest(a, store, client, cfg):
    p = report.digest(store, cfg, out_dir=a.out)
    print(f"  Digest written: {p}" if p else "  Nothing new since the last digest.")


def cmd_dashboard(a, store, client, cfg):
    path = report.dashboard(store, cfg, a.dashboard, image_dir=a.images)
    print(f"  Dashboard written: {path.resolve()}")


def cmd_pictures(a, store, client, cfg):
    """Save the best picture found for each card that has none of yours."""
    if not cfg.get("auto_images", True):
        print("  Off (auto_images: false in config.yaml).")
        return
    sc = images.scan_pages(store)
    if sc["pages"] or sc["failed"]:
        print(f"  looked at {sc['pages']} pages ({sc['pictures']} pictures)"
              + (f", {sc['failed']} pages wouldn't load" if sc["failed"] else ""))
    cs = tracker.cards(store)
    s = images.save(store, cs, cfg, a.images, have=report.own_images(cs, cfg, a.images))
    print(f"  {s['saved']} new pictures saved, {s['kept']} kept, {s['rejected']} rejected (not a card), "
          f"{s['no_match']} cards with no picture found yet")


def cmd_images(a, store, client, cfg):
    """List the file name each card's picture should have."""
    folder = Path(a.images)
    have = {report.slug(f.stem) for f in folder.iterdir()} if folder.is_dir() else set()
    mapped = {report.slug(k) for k in (cfg.get("images") or {})}
    print(f"Put pictures in {folder.resolve()}/ named like this (.png, .jpg or .webp):\n")
    cs = tracker.cards(store)
    found = images.chosen(store, cs, cfg) if cfg.get("auto_images", True) else {}
    for c in cs:
        s = report.slug(c["name"])
        mark = ("✓ has a picture" if s in have or s in mapped
                else f"found automatically ({found[c['key']]['domain']})" if c["key"] in found else "")
        print(f"  {s:<28}{c['name']:<26}{mark}")
    print("\nThen run `revealradar dashboard`.")


def cmd_run(a, store, client, cfg):
    import traceback
    failed = []
    steps = [("monitor agents", cmd_changes), ("search", cmd_sweep), ("read pages", cmd_read),
             ("statuses", cmd_reconcile), ("card pictures", cmd_pictures), ("digest", cmd_digest),
             ("dashboard", cmd_dashboard)]
    for i, (label, step) in enumerate(steps, 1):
        t = time.time()
        print(f"[{i}/{len(steps)}] {label}...", flush=True)
        try:
            step(a, store, client, cfg)
        except Exception:  # noqa: BLE001 - keep going so the dashboard still gets written
            failed.append(label)
            print(f"! {label} failed; continuing. Details:")
            traceback.print_exc()
        print(f"      ({time.time() - t:.0f}s)", flush=True)
    store.set_meta("last_run", now_iso())
    if failed:
        print(f"\nFinished with errors in: {', '.join(failed)}.")


def cmd_cards(a, store, client, cfg):
    cs = tracker.cards(store)
    for lv, label in extract.LEVEL_LABELS.items():
        mine = [c for c in cs if c["level"] == lv]
        if mine:
            print(f"\n{label} ({len(mine)})")
            for c in mine:
                num = " ".join(x for x in (c["en_number"], f"JP {c['jp_number']}" if c["jp_number"] else None) if x)
                print(f"  {c['name']:<28}{num:<16}{', '.join(s['domain'] for s in c['sources'][:4])}")
    print()
    for f in tracker.facts(store):
        vals = " | ".join(f"{v['value']} ({v['label']}, {v['n_sources']})" for v in f["values"])
        print(f"{f['label']:<20}{vals}{'   <- sources disagree' if f['conflict'] else ''}")


def cmd_status(a, store, client, cfg):
    print(f"Database: {store.path.resolve()}")
    pages = store.pages()
    print(f"{len(pages)} pages ({sum(1 for p in pages if p['last_error'])} with errors), "
          f"{len(store.claims())} claims, last run {store.meta('last_run') or 'never'}")
    for p in pages:
        if p["last_error"]:
            print(f"  ! {p['url']}: {p['last_error']}")
    if a.remote:
        for m in agents.agent_status(store, client):
            print(f"{m['key']:<10}{m.get('status', '?'):<9}agent {m.get('agent') or '-':<10}"
                  f"next {m.get('next_run_at') or '-':<26}read up to #{m['cursor']}")
    else:
        for m in store.monitors():
            print(f"{m['key']:<10}{m['status']:<9}{m['frequency'] or '':<5}read up to #{m['cursor']}  "
                  f"expires {m['expires_at'] or '-'}")


def cmd_add_page(a, store, client, cfg):
    new = store.add_page(a.url, extract.tier_for(a.url, cfg), "manual")
    print(("Added" if new else "Already reading") + f" {a.url} ({extract.tier_for(a.url, cfg)}).")


def cmd_forget(a, store, client, cfg):
    """Remove every claim from one site (if a source turns out to be junk)."""
    n = store.delete_claims("domain=?", (a.domain,))
    print(f"Removed {n} claims from {a.domain}. Statuses update on the next run.")


def cmd_verify(a, store, client, cfg):
    print(f"Fact {a.fact_id} is now: {agents.feedback(store, client, a.monitor, a.fact_id, a.verdict)}")


def cmd_teardown(a, store, client, cfg):
    for m in store.monitors():
        try:
            client.monitors.delete(m["monitor_id"])
        except telem_api.TelemError as exc:
            print(f"! {m['key']}: {exc}")
        store.delete_monitor(m["key"])
        print(f"- {m['key']}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="revealradar", description=__doc__)
    p.add_argument("--db", default="revealradar.db")
    p.add_argument("--config", default="config.yaml")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup", help="create the monitor agents")
    s.add_argument("--force", action="store_true")

    def opts(x, sweep=True, read=True, out=True):
        if sweep:
            x.add_argument("-n", type=int, default=8, help="results per query (default 8)")
        if read:
            x.add_argument("--no-llm", action="store_true", help="rules only, even if ANTHROPIC_API_KEY is set")
            x.add_argument("--model", help="Claude model (default claude-haiku-5-5)")
        if out:
            x.add_argument("--out", default="digests")
            x.add_argument("--dashboard", default="dashboard")
            x.add_argument("--images", default="images", help="folder of your own card pictures")

    sub.add_parser("changes", help="read monitor-agent findings")
    opts(sub.add_parser("sweep", help="search every source lane"), read=False, out=False)
    opts(sub.add_parser("read", help="read card lists and new pages"), sweep=False, out=False)
    sub.add_parser("reconcile", help="update statuses and record what changed")
    opts(sub.add_parser("digest", help="write a digest of what's new"), sweep=False, read=False)
    opts(sub.add_parser("dashboard", help="write the dashboard"), sweep=False, read=False)
    opts(sub.add_parser("run", help="everything, in order"))
    sub.add_parser("cards", help="print every card and date with its status")
    im = sub.add_parser("images", help="show what to name each card's picture")
    im.add_argument("--images", default="images")
    pc = sub.add_parser("pictures", help="download the best picture found for each card")
    pc.add_argument("--images", default="images")
    st = sub.add_parser("status", help="pages, claims, and monitors")
    st.add_argument("--remote", action="store_true")
    ap = sub.add_parser("add-page", help="read another page on every run")
    ap.add_argument("url")
    fg = sub.add_parser("forget", help="drop every claim from one site")
    fg.add_argument("domain")
    v = sub.add_parser("verify", help="confirm or refute a fact a monitor agent reported")
    v.add_argument("monitor")
    v.add_argument("fact_id")
    v.add_argument("verdict", choices=["confirmed", "refuted", "restored"])
    sub.add_parser("teardown", help="delete all monitors")
    return p


OFFLINE = {"reconcile", "digest", "dashboard", "cards", "add-page", "forget", "images", "pictures"}


def main(argv=None, client=None) -> int:
    a = build_parser().parse_args(argv)
    cfg = load_config(a.config)
    store = Store(a.db)
    needs = a.cmd not in OFFLINE and not (a.cmd == "status" and not a.remote)
    if client is None and needs:
        try:
            client = telem_api.make_client()
        except (ValueError, telem_api.TelemError) as exc:
            print(f"{exc}\nSet TELEM_API_KEY (Telem console → API keys).", file=sys.stderr)
            return 2
    handler = {"setup": cmd_setup, "changes": cmd_changes, "sweep": cmd_sweep, "read": cmd_read,
               "reconcile": cmd_reconcile, "digest": cmd_digest, "dashboard": cmd_dashboard, "run": cmd_run,
               "cards": cmd_cards, "images": cmd_images, "pictures": cmd_pictures, "status": cmd_status, "add-page": cmd_add_page, "forget": cmd_forget,
               "verify": cmd_verify, "teardown": cmd_teardown}[a.cmd]
    try:
        handler(a, store, client, cfg)
    except telem_api.TelemError as exc:
        print(f"Telem error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
