import threading
import uuid
import time
import sqlite3
import os
from .db import init_db, claim_job_for_worker, mark_job_completed, requeue_with_backoff, move_to_dead, reset_stuck_jobs, find_stuck_processing, DB_PATH
from .executor import run_command
from .config import ensure_defaults, get_config
from datetime import datetime, timezone
def _now_iso():
    return datetime.now(timezone.utc).isoformat()
def worker_loop(worker_id: str, shutdown_event: threading.Event):
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    ensure_defaults(conn)
    base = int(get_config(conn, "backoff_base") or 2)
    cap = int(get_config(conn, "max_backoff_seconds") or 3600)
    job_timeout = int(get_config(conn, "job_timeout_seconds") or 30)
    poll_interval = int(get_config(conn, "poll_interval_seconds") or 1)
    reaper_threshold = int(get_config(conn, "reaper_threshold_seconds") or 300)
    while not shutdown_event.is_set():
        stuck = find_stuck_processing(conn, reaper_threshold)
        if stuck:
            reset_stuck_jobs(conn, stuck)
        job = claim_job_for_worker(conn, worker_id)
        if not job:
            time.sleep(poll_interval)
            continue
        job_id = job["id"]
        command = job["command"]
        attempts = job["attempts"] + 1
        max_retries = job["max_retries"]
        succeeded, stdout, stderr, exit_code, timed_out = run_command(command, timeout=job_timeout)
        logdir = os.path.join(os.getcwd(), "storage", "logs")
        os.makedirs(logdir, exist_ok=True)
        logpath = os.path.join(logdir, f"{job_id}.log")
        with open(logpath, "a", encoding="utf-8") as f:
            f.write(f"--- {_now_iso()} attempt={attempts} exit={exit_code} timed_out={timed_out} ---\n")
            if stdout:
                f.write("STDOUT:\n")
                f.write(stdout + "\n")
            if stderr:
                f.write("STDERR:\n")
                f.write(stderr + "\n")
        if succeeded:
            mark_job_completed(conn, job_id)
        else:
            last_error = stderr or ("timed out" if timed_out else f"exit:{exit_code}")
            if attempts > max_retries:
                move_to_dead(conn, job_id, last_error)
            else:
                requeue_with_backoff(conn, job_id, attempts, base, cap, last_error)
    conn.close()
def start_workers(count: int, shutdown_event: threading.Event):
    threads = []
    for i in range(count):
        wid = f"{os.getpid()}-{i}-{uuid.uuid4().hex[:6]}"
        t = threading.Thread(target=worker_loop, args=(wid, shutdown_event), daemon=True)
        t.start()
        threads.append(t)
    return threads
