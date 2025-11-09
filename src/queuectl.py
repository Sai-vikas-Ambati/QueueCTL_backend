import click
import json
import os
import signal
import time
import sqlite3
from threading import Event
from .db import init_db, enqueue_job, list_jobs, count_by_state, get_job, reset_dead_to_pending, DB_PATH
from .config import ensure_defaults, set_config, get_config, get_all
from .worker import start_workers
PID_FILE = os.path.join(os.getcwd(), "storage", "worker.pid")
@click.group()
def cli():
    pass
@cli.command()
@click.argument("job_json", required=False)
@click.option("--id", "job_id", help="Job id (if not provided in JSON)")
@click.option("--command", help="Command to run")
@click.option("--max-retries", type=int, default=None)
@click.option("--priority", type=int, default=0)
def enqueue(job_json, job_id, command, max_retries, priority):
    conn = init_db()
    ensure_defaults(conn)
    if job_json:
        try:
            job = json.loads(job_json)
        except Exception as e:
            click.echo(f"Invalid JSON: {e}", err=True)
            raise SystemExit(2)
    else:
        if not job_id or not command:
            click.echo("Either JSON or both --id and --command must be provided", err=True)
            raise SystemExit(2)
        job = {"id": job_id, "command": command, "priority": priority}
        if max_retries is not None:
            job["max_retries"] = max_retries
    try:
        enqueue_job(conn, job)
        click.echo(f"Enqueued job {job['id']}")
    except sqlite3.IntegrityError:
        click.echo("Job id already exists", err=True)
        raise SystemExit(1)
@cli.group()
def worker():
    pass
@worker.command("start")
@click.option("--count", type=int, default=1)
@click.option("--foreground/--daemon", default=True)
def worker_start(count, foreground):
    conn = init_db()
    ensure_defaults(conn)
    shutdown_event = Event()
    threads = start_workers(count, shutdown_event)
    if not foreground:
        with open(PID_FILE, "w") as f:
            f.write(str(os.getpid()))
        click.echo(f"Started workers in background. PID {os.getpid()}")
        return
    click.echo(f"Starting {count} worker(s) in foreground. Press Ctrl+C to stop.")
    def _signal_handler(sig, frame):
        click.echo("Shutdown requested; waiting for workers to finish current jobs...")
        shutdown_event.set()
    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)
    with open(PID_FILE, "w") as f:
        f.write(str(os.getpid()))
    try:
        while any(t.is_alive() for t in threads):
            time.sleep(0.5)
    finally:
        if os.path.exists(PID_FILE):
            os.remove(PID_FILE)
        click.echo("Workers stopped.")
@worker.command("stop")
def worker_stop():
    if not os.path.exists(PID_FILE):
        click.echo("No PID file found; are workers running?", err=True)
        raise SystemExit(1)
    with open(PID_FILE, "r") as f:
        pid = int(f.read().strip())
    try:
        os.kill(pid, signal.SIGINT)
        click.echo(f"Sent SIGINT to {pid}")
    except ProcessLookupError:
        click.echo("No such process; cleaning up pid file")
    try:
        os.remove(PID_FILE)
    except:
        pass
@cli.command()
def status():
    conn = init_db()
    counts = count_by_state(conn)
    click.echo("Job counts by state:")
    for s in ["pending", "processing", "completed", "failed", "dead"]:
        click.echo(f"  {s}: {counts.get(s,0)}")
    if os.path.exists(PID_FILE):
        with open(PID_FILE, "r") as f:
            pid = f.read().strip()
        click.echo(f"Active worker PID: {pid}")
    else:
        click.echo("No worker PID file found")
@cli.command()
@click.option("--state", default=None)
@click.option("--limit", default=100)
def list(state, limit):
    conn = init_db()
    rows = list_jobs(conn, state=state, limit=limit)
    for r in rows:
        click.echo(f"{r['id']}  [{r['state']}] attempts={r['attempts']}/{r['max_retries']} priority={r['priority']} next_run_at={r.get('next_run_at')} updated_at={r['updated_at']}\n  cmd: {r['command']}\n")
@cli.group()
def dlq():
    pass
@dlq.command("list")
def dlq_list():
    conn = init_db()
    rows = list_jobs(conn, state="dead", limit=1000)
    if not rows:
        click.echo("DLQ empty")
        return
    for r in rows:
        click.echo(f"{r['id']}  last_error={r.get('last_error')}\n  cmd: {r['command']}\n")
@dlq.command("retry")
@click.argument("job_id")
def dlq_retry(job_id):
    conn = init_db()
    job = get_job(conn, job_id)
    if not job:
        click.echo("Job not found", err=True)
        raise SystemExit(1)
    if job["state"] != "dead":
        click.echo("Job is not in DLQ", err=True)
        raise SystemExit(1)
    reset_dead_to_pending(conn, job_id)
    click.echo(f"Job {job_id} moved back to pending")
@cli.group()
def config():
    pass
@config.command("set")
@click.argument("key")
@click.argument("value")
def config_set(key, value):
    conn = init_db()
    set_config(conn, key, value)
    click.echo(f"Config {key} set to {value}")
@config.command("get")
@click.argument("key")
def config_get(key):
    conn = init_db()
    v = get_config(conn, key)
    click.echo(v if v is not None else "")
@config.command("list")
def config_list():
    conn = init_db()
    d = get_all(conn)
    for k, v in d.items():
        click.echo(f"{k} = {v}")
if __name__ == "__main__":
    cli()
