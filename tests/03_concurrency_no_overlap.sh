#!/usr/bin/env bash
set -e
PY=python3
SRC=-m src.queuectl
rm -f storage/queue.db storage/logs/*.log || true
for i in $(seq 1 6); do
  $PY $SRC enqueue "{\"id\":\"s${i}\",\"command\":\"sleep 2 && echo done ${i}\",\"max_retries\":1}"
done
timeout 8 $PY $SRC worker start --count 3 --foreground &
sleep 7
COUNT=$($PY $SRC list --state completed | grep -c "s")
if [ "$COUNT" -eq 6 ]; then
  echo "PASS"
else
  echo "FAIL" && exit 1
fi
