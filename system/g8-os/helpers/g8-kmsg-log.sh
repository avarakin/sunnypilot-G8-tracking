#!/bin/sh
# G8 persistent kernel log capture: journald does not carry kernel here and
# /dev/kmsg is live-only. Filter known chatty noise (uevent dumps, watchdog
# pets, audio probes); rotate at 32 MB into kmsg.log.old.
F=/data/g8-persistent/kmsg.log
while :; do
  [ -f "$F" ] || : > "$F"
  s=$(stat -c %s "$F" 2>/dev/null || echo 0)
  [ "$s" -gt 33554432 ] && mv -f "$F" "$F.old"
  cat /dev/kmsg | grep --line-buffered -Ev ' SUBSYSTEM=| DEVICE=| aplay|pet_watchdog|lge_sbu|usbpd| swapper' >> "$F"
  sleep 1
done
