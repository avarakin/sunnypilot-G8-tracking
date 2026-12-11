#!/bin/sh
set -eu
for i in $(seq 1 60); do
  D="$(curl -k -sI --connect-timeout 5 https://github.com | sed -n 's/^[Dd]ate: //p' | tr -d '\r' | head -1)"
  if [ -n "$D" ]; then
    date -u -s "$D"
    date +%s > /data/g8-persistent/last-good-time
    exit 0
  fi
  sleep 2
done
exit 1
