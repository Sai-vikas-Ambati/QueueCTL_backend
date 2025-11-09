#!/usr/bin/env bash
set -e
PY=python3
SRC=-m src.queuectl
rm -f storage/queue.db storage/logs/*.log || true
$PY $SRC enqueue '{"id":"g1","command":"sleep 5 && echo done","max_retries":1}'
$PY $SRC worker start --count 1 --foreground &
sleep 1
$PY $SRC worker stop
sleep 6
$PY $SRC list --state completed | grep g1 && echo "PASS" || (echo "FAIL" && exit 1)
