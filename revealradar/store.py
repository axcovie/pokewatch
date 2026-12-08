"""SQLite storage: pages read, every claim about a card or date (who said it, how), the
last known status of each, events (new card, confirmed, new date), Telem sessions, and
monitor agents with their read position in the changes feed."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    key TEXT PRIMARY KEY, session_id TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS pages (
    url TEXT PRIMARY KEY, tier TEXT, origin TEXT, title TEXT, added_at TEXT NOT NULL,
    last_read TEXT, last_ok TEXT, last_hash TEXT, last_error TEXT, provider TEXT
);
CREATE TABLE IF NOT EXISTS claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL,
    display TEXT, url TEXT NOT NULL, domain TEXT, tier TEXT, cue TEXT, level TEXT, quote TEXT, via TEXT,
    jp_number TEXT, en_number TEXT, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
    UNIQUE (kind, key, value, url)
);
CREATE TABLE IF NOT EXISTS state (
    kind TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL DEFAULT '', level TEXT, since TEXT,
    PRIMARY KEY (kind, key, value)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, subject TEXT NOT NULL, detail TEXT,
    url TEXT, at TEXT NOT NULL, digested_at TEXT
);
CREATE TABLE IF NOT EXISTS monitors (
    key TEXT PRIMARY KEY, monitor_id TEXT NOT NULL, query TEXT NOT NULL, frequency TEXT,
    status TEXT, expires_at TEXT, cursor INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS changes (
    monitor_key TEXT NOT NULL, seq INTEGER NOT NULL, kind TEXT, type TEXT,
    subject_id TEXT, subject_name TEXT, before TEXT, after TEXT, fact_ids TEXT, at TEXT,
    digested_at TEXT, PRIMARY KEY (monitor_key, seq)
);
CREATE TABLE IF NOT EXISTS page_images (
    page_url TEXT NOT NULL, img_url TEXT NOT NULL, alt TEXT, ctx_before TEXT, ctx_after TEXT,
    PRIMARY KEY (page_url, img_url)
);
CREATE TABLE IF NOT EXISTS downloads (
    img_url TEXT PRIMARY KEY, status TEXT NOT NULL, file TEXT, width INTEGER, height INTEGER,
    error TEXT, at TEXT NOT NULL
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Store:
    def __init__(self, path: str | Path = "revealradar.db") -> None:
        self.path = Path(path)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def _rows(self, sql: str, args: tuple = ()) -> list[dict]:
        return [dict(r) for r in self.db.execute(sql, args)]

    # sessions & meta -----------------------------------------------------
    def session(self, key: str) -> str | None:
        row = self.db.execute("SELECT session_id FROM sessions WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def save_session(self, key: str, session_id: str | None) -> None:
        if session_id:
            self.db.execute("INSERT OR IGNORE INTO sessions VALUES (?,?,?)", (key, session_id, now_iso()))
            self.db.commit()

    def meta(self, key: str) -> str | None:
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def set_meta(self, key: str, value: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, value))
        self.db.commit()

    # pages -----------------------------------------------------------------
    def add_page(self, url: str, tier: str, origin: str, title: str | None = None) -> bool:
        cur = self.db.execute("INSERT OR IGNORE INTO pages(url, tier, origin, title, added_at) VALUES (?,?,?,?,?)",
                              (url, tier, origin, title, now_iso()))
        self.db.commit()
        return cur.rowcount > 0

    def pages(self) -> list[dict]:
        return self._rows("SELECT * FROM pages ORDER BY origin, url")

    def page_read(self, url: str, ok: bool, provider: str | None, content_hash: str | None = None,
                  error: str | None = None, title: str | None = None) -> None:
        ts = now_iso()
        if ok:
            self.db.execute("UPDATE pages SET last_read=?, last_ok=?, last_hash=?, last_error=NULL, provider=?,"
                            " title=COALESCE(?, title) WHERE url=?", (ts, ts, content_hash, provider, title, url))
        else:
            self.db.execute("UPDATE pages SET last_read=?, last_error=?, provider=? WHERE url=?",
                            (ts, error, provider, url))
        self.db.commit()

    # claims ----------------------------------------------------------------
    def add_claim(self, c: dict) -> bool:
        ts = now_iso()
        cur = self.db.execute(
            "INSERT OR IGNORE INTO claims(kind, key, value, display, url, domain, tier, cue, level, quote, via,"
            " jp_number, en_number, first_seen, last_seen) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (c["kind"], c["key"], c["value"], c.get("display"), c["url"], c.get("domain"), c.get("tier"),
             c.get("cue"), c.get("level"), c.get("quote"), c.get("via"), c.get("jp_number"),
             c.get("en_number"), ts, ts))
        if cur.rowcount == 0:
            # Seen again: keep the stronger framing and any card number we didn't have.
            self.db.execute(
                "UPDATE claims SET last_seen=?, jp_number=COALESCE(jp_number, ?), en_number=COALESCE(en_number, ?)"
                " WHERE kind=? AND key=? AND value=? AND url=?",
                (ts, c.get("jp_number"), c.get("en_number"), c["kind"], c["key"], c["value"], c["url"]))
        self.db.commit()
        return cur.rowcount > 0

    def claims(self, kind: str | None = None) -> list[dict]:
        if kind:
            return self._rows("SELECT * FROM claims WHERE kind=? ORDER BY first_seen", (kind,))
        return self._rows("SELECT * FROM claims ORDER BY first_seen")

    def delete_claims(self, where: str, args: tuple) -> int:
        cur = self.db.execute(f"DELETE FROM claims WHERE {where}", args)
        self.db.commit()
        return cur.rowcount

    # state & events ----------------------------------------------------------
    def state(self, kind: str) -> dict[tuple[str, str], dict]:
        return {(r["key"], r["value"]): r for r in self._rows("SELECT * FROM state WHERE kind=?", (kind,))}

    def set_state(self, kind: str, key: str, value: str, level: str) -> None:
        self.db.execute("INSERT INTO state VALUES (?,?,?,?,?) ON CONFLICT(kind, key, value) DO UPDATE SET"
                        " level=excluded.level, since=excluded.since", (kind, key, value, level, now_iso()))
        self.db.commit()

    def add_event(self, kind: str, subject: str, detail: dict, url: str | None = None) -> None:
        self.db.execute("INSERT INTO events(kind, subject, detail, url, at) VALUES (?,?,?,?,?)",
                        (kind, subject, json.dumps(detail), url, now_iso()))
        self.db.commit()

    def events(self, undigested: bool = False) -> list[dict]:
        rows = self._rows("SELECT * FROM events" + (" WHERE digested_at IS NULL" if undigested else "")
                          + " ORDER BY at DESC, id DESC")
        for r in rows:
            r["detail"] = json.loads(r["detail"] or "{}")
        return rows

    # monitors & changes ------------------------------------------------------
    def save_monitor(self, key: str, m: dict) -> None:
        self.db.execute(
            """INSERT INTO monitors(key, monitor_id, query, frequency, status, expires_at, cursor, created_at)
               VALUES (?,?,?,?,?,?,0,?)
               ON CONFLICT(key) DO UPDATE SET monitor_id=excluded.monitor_id, query=excluded.query,
                 frequency=excluded.frequency, status=excluded.status, expires_at=excluded.expires_at,
                 cursor=CASE WHEN monitors.monitor_id = excluded.monitor_id THEN monitors.cursor ELSE 0 END""",
            (key, m["id"], m.get("query", ""), m.get("frequency"), m.get("status", "active"),
             m.get("expires_at"), now_iso()))
        self.db.commit()

    def monitors(self) -> list[dict]:
        return self._rows("SELECT * FROM monitors ORDER BY key")

    def set_monitor(self, key: str, **fields) -> None:
        for col, val in fields.items():
            self.db.execute(f"UPDATE monitors SET {col}=? WHERE key=?", (val, key))
        self.db.commit()

    def delete_monitor(self, key: str) -> None:
        self.db.execute("DELETE FROM monitors WHERE key=?", (key,))
        self.db.commit()

    def add_change(self, key: str, c: dict) -> bool:
        cur = self.db.execute(
            "INSERT OR IGNORE INTO changes VALUES (?,?,?,?,?,?,?,?,?,?,NULL)",
            (key, c["seq"], c.get("kind"), c.get("type"), (c.get("subject") or {}).get("entity_id"),
             (c.get("subject") or {}).get("name"), json.dumps(c.get("before")), json.dumps(c.get("after")),
             json.dumps(c.get("fact_ids") or []), c.get("at")))
        self.db.commit()
        return cur.rowcount > 0

    def changes(self, monitor_key: str | None = None, undigested: bool = False) -> list[dict]:
        sql, args = "SELECT * FROM changes WHERE 1=1", []
        if monitor_key:
            sql += " AND monitor_key=?"
            args.append(monitor_key)
        if undigested:
            sql += " AND digested_at IS NULL"
        rows = self._rows(sql + " ORDER BY at DESC, seq DESC", tuple(args))
        for r in rows:
            for col in ("before", "after", "fact_ids"):
                r[col] = json.loads(r[col]) if r[col] else None
        return rows

    def mark_digested(self, event_ids: list[int], change_keys: list[tuple[str, int]]) -> None:
        ts = now_iso()
        self.db.executemany("UPDATE events SET digested_at=? WHERE id=?", [(ts, i) for i in event_ids])
        self.db.executemany("UPDATE changes SET digested_at=? WHERE monitor_key=? AND seq=?",
                            [(ts, k, s) for k, s in change_keys])
        self.db.commit()

    # card pictures -------------------------------------------------------------
    def replace_page_images(self, page_url: str, rows: list[tuple[str, str, str, str]]) -> None:
        self.db.execute("DELETE FROM page_images WHERE page_url=?", (page_url,))
        self.db.executemany("INSERT OR IGNORE INTO page_images VALUES (?,?,?,?,?)",
                            [(page_url, *r) for r in rows])
        self.db.commit()

    def page_images(self) -> list[dict]:
        return self._rows("SELECT * FROM page_images ORDER BY page_url")

    def download(self, img_url: str) -> dict | None:
        rows = self._rows("SELECT * FROM downloads WHERE img_url=?", (img_url,))
        return rows[0] if rows else None

    def set_download(self, img_url: str, status: str, file: str | None = None, width: int | None = None,
                     height: int | None = None, error: str | None = None) -> None:
        self.db.execute("INSERT OR REPLACE INTO downloads VALUES (?,?,?,?,?,?,?)",
                        (img_url, status, file, width, height, error, now_iso()))
        self.db.commit()
