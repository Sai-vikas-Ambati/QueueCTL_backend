import sqlite3
DEFAULTS = {
    "default_max_retries": "3",
    "backoff_base": "2",
    "max_backoff_seconds": "3600",
    "poll_interval_seconds": "1",
    "job_timeout_seconds": "30",
    "reaper_threshold_seconds": "300"
}
def ensure_defaults(conn: sqlite3.Connection):
    cur = conn.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS config (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    for k, v in DEFAULTS.items():
        cur.execute("INSERT OR IGNORE INTO config (key, value) VALUES (?, ?)", (k, v))
    conn.commit()
def set_config(conn: sqlite3.Connection, key: str, value: str):
    cur = conn.cursor()
    cur.execute("INSERT INTO config (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
    conn.commit()
def get_config(conn: sqlite3.Connection, key: str):
    cur = conn.cursor()
    cur.execute("SELECT value FROM config WHERE key=?", (key,))
    row = cur.fetchone()
    return row[0] if row else None
def get_all(conn: sqlite3.Connection):
    cur = conn.cursor()
    cur.execute("SELECT key, value FROM config")
    return {k: v for k, v in cur.fetchall()}
