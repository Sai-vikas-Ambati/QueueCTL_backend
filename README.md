# QueueCTL Backend (Python)

## Setup
python3 -m venv venv
. venv/bin/activate
pip install -r requirements.txt

## Usage examples
python3 -m src.queuectl enqueue '{"id":"job1","command":"echo hello","max_retries":3}'
python3 -m src.queuectl worker start --count 2 --foreground
python3 -m src.queuectl status
python3 -m src.queuectl list --state completed
python3 -m src.queuectl dlq list
python3 -m src.queuectl dlq retry job1
python3 -m src.queuectl config set backoff_base 2
python3 -m src.queuectl config list

## Architecture
Jobs stored in SQLite at storage/queue.db
Worker claims job with an atomic DB transaction
Executor runs shell command with timeout
Failed jobs retried with exponential backoff (delay = base^attempts)
After exhausting retries job moved to DLQ (state = dead)
Logs written to storage/logs/<job-id>.log

## Assumptions & trade-offs
SQLite chosen for persistence and atomic row update support
Workers run in threads; PID file used for simple daemon control
Shell=True used for command flexibility (sanitize input for untrusted sources)
Backoff capped by max_backoff_seconds

## Testing
chmod +x tests/*.sh
./tests/01_basic_success.sh
./tests/02_retry_and_dlq.sh
./tests/03_concurrency_no_overlap.sh
./tests/04_persistence_restart.sh
./tests/05_graceful_shutdown.sh

## Deliverables
Working CLI application, persistent storage, multiple workers, retry/backoff, DLQ, config, logs, tests.
