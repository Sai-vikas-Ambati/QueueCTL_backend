import sqlite3
import os
from datetime import datetime, timedelta, timezone
DB_DIR = os.path.join(os.getcwd(), "storage")
DB_PATH = os.path.join(DB_DIR, "queue.db")
LOG_DIR = os.path.join(DB_DIR, "logs")
def _now_utc_iso():
    return datetime.now(timezone.utc).isoformat()
def init_db():
    os.makedirs(DB_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY,
        command TEXT NOT NULL,
        state TEXT NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0,
        max_retries INTEGER NOT NULL DEFAULT 3,
        priority INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        next_run_at TEXT,
        worker_id TEXT,
        last_error TEXT
    )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_state_next_run ON jobs(state, next_run_at)")
    conn.commit()
    return conn
def enqueue_job(conn, job):
    job_id = job["id"]
    command = job["command"]
    max_retries = job.get("max_retries", int(conn and conn.cursor() and 3))
    priority = job.get("priority", 0)
    now = _now_utc_iso()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO jobs (id, command, state, attempts, max_retries, priority, created_at, updated_at)
        VALUES (?, ?, 'pending', 0, ?, ?, ?, ?)
    """, (job_id, command, max_retries, priority, now, now))
    conn.commit()
def get_job(conn, job_id):
    cur = conn.cursor()
    cur.execute("SELECT * FROM jobs WHERE id=?", (job_id,))
    row = cur.fetchone()
    return dict(row) if row else None
def list_jobs(conn, state=None, limit=100):
    cur = conn.cursor()
    if state:
        cur.execute("SELECT * FROM jobs WHERE state=? ORDER BY priority DESC, created_at DESC LIMIT ?", (state, limit))
    else:
        cur.execute("SELECT * FROM jobs ORDER BY priority DESC, created_at DESC LIMIT ?", (limit,))
    return [dict(r) for r in cur.fetchall()]
def count_by_state(conn):
    cur = conn.cursor()
    cur.execute("SELECT state, count(*) as cnt FROM jobs GROUP BY state")
    return {r["state"]: r["cnt"] for r in cur.fetchall()}
def _claim_candidate_id(conn):
    cur = conn.cursor()
    cur.execute("""
        SELECT id FROM jobs
        WHERE state='pending' AND (next_run_at IS NULL OR next_run_at <= ?)
        ORDER BY priority DESC, created_at LIMIT 1
    """, (_now_utc_iso(),))
    r = cur.fetchone()
    return r["id"] if r else None
def claim_job_for_worker(conn, worker_id):
    cur = conn.cursor()
    try:
        conn.execute("BEGIN IMMEDIATE")
        cand = _claim_candidate_id(conn)
        if not cand:
            conn.execute("COMMIT")
            return None
        cur.execute("""
            UPDATE jobs
            SET state='processing', worker_id=?, updated_at=?
            WHERE id=? AND state='pending'
        """, (worker_id, _now_utc_iso(), cand))
        if cur.rowcount != 1:
            conn.execute("ROLLBACK")
            return None
        conn.execute("COMMIT")
        return get_job(conn, cand)
    except sqlite3.OperationalError:
        try:
            conn.execute("ROLLBACK")
        except:
            pass
        return None
def mark_job_completed(conn, job_id):
    cur = conn.cursor()
    cur.execute("""
        UPDATE jobs SET state='completed', worker_id=NULL, updated_at=? WHERE id=?
    """, (_now_utc_iso(), job_id))
    conn.commit()
def move_to_dead(conn, job_id, last_error):
    cur = conn.cursor()
    cur.execute("""
        UPDATE jobs SET state='dead', last_error=?, worker_id=NULL, updated_at=? WHERE id=?
    """, (last_error, _now_utc_iso(), job_id))
    conn.commit()
def requeue_with_backoff(conn, job_id, attempts, base, cap_seconds, last_error):
    delay = pow(base, attempts)
    if delay > cap_seconds:
        delay = cap_seconds
    next_run = (datetime.now(timezone.utc) + timedelta(seconds=delay)).isoformat()
    cur = conn.cursor()
    cur.execute("""
        UPDATE jobs SET state='pending', attempts=?, next_run_at=?, last_error=?, worker_id=NULL, updated_at=?
        WHERE id=?
    """, (attempts, next_run, last_error, _now_utc_iso(), job_id))
    conn.commit()
def reset_dead_to_pending(conn, job_id):
    cur = conn.cursor()
    cur.execute("""
        UPDATE jobs SET state='pending', attempts=0, next_run_at=NULL, last_error=NULL, updated_at=? WHERE id=? AND state='dead'
    """, (_now_utc_iso(), job_id))
    conn.commit()
def find_stuck_processing(conn, threshold_seconds):
    cur = conn.cursor()
    cutoff = (datetime.now(timezone.utc) - timedelta(seconds=threshold_seconds)).isoformat()
    cur.execute("SELECT id FROM jobs WHERE state='processing' AND updated_at <= ?", (cutoff,))
    return [r["id"] for r in cur.fetchall()]
def reset_stuck_jobs(conn, job_id_list):
    cur = conn.cursor()
    now = _now_utc_iso()
    for jid in job_id_list:
        cur.execute("UPDATE jobs SET state='pending', worker_id=NULL, updated_at=? WHERE id=?", (now, jid))
    conn.commit()
