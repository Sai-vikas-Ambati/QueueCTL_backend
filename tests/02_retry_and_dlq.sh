#!/usr/bin/env bash
set -e
PY=python3
SRC=-m src.queuectl
rm -f storage/queue.db storage/logs/*.log || true
$PY $SRC enqueue '{"id":"f1","command":"bash -c \"exit 1\"","max_retries":2}'
timeout 12 $PY $SRC worker start --count 1 --foreground &
sleep 10
$PY $SRC dlq list | grep f1 && echo "PASS" || (echo "FAIL" && exit 1)
