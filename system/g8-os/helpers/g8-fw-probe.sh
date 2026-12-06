#!/bin/bash
# FW probe launcher for the G8. Frees the panda from pandad, runs the probe, restores the stack.
#   sudo -n /data/g8-persistent/g8-fw-probe.sh                 # real probe at the car (IG-ON)
#   sudo -n /data/g8-persistent/g8-fw-probe.sh --check         # imports/table only (keeps stack up)
PROBE=/data/g8-persistent/g8-fw-probe.py
LOG=/data/g8-persistent/logs/fwprobe-$(date +%Y%m%d-%H%M%S).log
TIMEOUT="${TIMEOUT:-300}"
exec > "$LOG" 2>&1
echo "start: $(date) args: $*"

CHECK_ONLY=0
for a in "$@"; do [ "$a" = "--check" ] && CHECK_ONLY=1; done

if [ "$CHECK_ONLY" = "0" ]; then
  # pandad owns the panda while the stack runs; the probe needs the only libusb handle.
  systemctl stop g8-openpilot.service >/dev/null 2>&1
  systemctl kill -s KILL g8-openpilot.service >/dev/null 2>&1
  sleep 1
  pkill -9 -f 'selfdrive/monitor/manage.py' >/dev/null 2>&1
  pkill -9 -f 'pandad' >/dev/null 2>&1
  sleep 1
  echo "stack stopped: openpilot=$(systemctl is-active g8-openpilot.service)"
fi

if ! env PYTHONPATH=/data/openpilot /usr/local/venv/bin/python3 -m py_compile "$PROBE"; then
  echo "COMPILE FAILED - not touching anything else"
  exit 2
fi

env PYTHONPATH=/data/openpilot timeout --signal=KILL "$TIMEOUT" \
  /usr/local/venv/bin/python3 -u "$PROBE" "$@"
echo "probe-exit: $? (124/137 = timeout)"

if [ "$CHECK_ONLY" = "0" ]; then
  # g8-openpilot has no Restart=, so a stopped unit needs reset-failed before start.
  systemctl reset-failed g8-openpilot.service g8-magic.service >/dev/null 2>&1
  systemctl start g8-openpilot.service >/dev/null 2>&1
  systemctl start g8-magic.service >/dev/null 2>&1
  sleep 3
  if ! systemctl is-active --quiet g8-openpilot.service; then
    systemctl reset-failed g8-openpilot.service g8-magic.service
    systemctl start g8-openpilot.service
    systemctl start g8-magic.service
  fi
  echo "stack: openpilot=$(systemctl is-active g8-openpilot.service) magic=$(systemctl is-active g8-magic.service)"
fi
echo "log: $LOG"
echo "done: $(date)"
