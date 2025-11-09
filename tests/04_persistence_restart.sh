#!/usr/bin/env bash
set -e
PY=python3
SRC=-m src.queuectl
rm -f storage/queue.db storage/logs/*.log || true
$PY $SRC enqueue '{"id":"p1","command":"echo persist","max_retries":1}'
timeout 5 $PY $SRC worker start --count 1 --foreground &
sleep 2
$PY $SRC list --state completed | grep p1 && echo "PASS" || (echo "FAIL" && exit 1)
