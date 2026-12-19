import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SEED = Path(__file__).parent.parent / "data" / "historical_quotes.json"


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS historical_quotes (id TEXT PRIMARY KEY, data TEXT NOT NULL, imported INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS inquiries (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, payload TEXT NOT NULL,
            status TEXT NOT NULL, result TEXT NOT NULL, llm_mode TEXT NOT NULL, fallback_used INTEGER NOT NULL);
        """
    )
    try:
        conn.execute("ALTER TABLE historical_quotes ADD COLUMN imported INTEGER NOT NULL DEFAULT 0")
    except sqlite3.OperationalError:
        pass  # column already there
    conn.executemany(  # refresh seed rows on every start, but never overwrite an imported correction
        "INSERT INTO historical_quotes (id, data) VALUES (?, ?) "
        "ON CONFLICT(id) DO UPDATE SET data = excluded.data WHERE historical_quotes.imported = 0",
        [(q["id"], json.dumps(q)) for q in json.loads(SEED.read_text(encoding="utf-8"))],
    )
    conn.commit()


def load_quotes(conn: sqlite3.Connection) -> list[dict]:
    return [json.loads(r["data"]) for r in conn.execute("SELECT data FROM historical_quotes ORDER BY id")]


def save_inquiry(conn, payload: dict, status: str, result: dict, llm_mode: str, fallback_used: bool) -> int:
    cur = conn.execute(
        "INSERT INTO inquiries (created_at, payload, status, result, llm_mode, fallback_used) VALUES (?,?,?,?,?,?)",
        (datetime.now(timezone.utc).isoformat(), json.dumps(payload), status, json.dumps(result), llm_mode, int(fallback_used)),
    )
    conn.commit()
    return cur.lastrowid


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["payload"] = json.loads(d["payload"])
    d["result"] = json.loads(d["result"])
    d["fallback_used"] = bool(d["fallback_used"])
    return d


def get_inquiry(conn, id: int) -> dict | None:
    r = conn.execute("SELECT * FROM inquiries WHERE id = ?", (id,)).fetchone()
    return _row(r) if r else None


def list_inquiries(conn) -> list[dict]:
    return [_row(r) for r in conn.execute("SELECT * FROM inquiries ORDER BY id DESC")]


def add_quotes(conn: sqlite3.Connection, quotes: list[dict]) -> int:
    conn.executemany("INSERT OR REPLACE INTO historical_quotes (id, data, imported) VALUES (?, ?, 1)", [(q["id"], json.dumps(q)) for q in quotes])
    conn.commit()
    return len(quotes)
