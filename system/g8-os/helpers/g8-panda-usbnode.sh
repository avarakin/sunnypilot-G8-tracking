#!/bin/sh
# g8-panda-usbnode.sh — keep libusb's /dev/bus/usb/BBB/DDD node alive for a panda.
#
# Why this exists: AGNOS's kernel never registers the "usb_device" sysfs class, so udev
# never creates the char device libusb opens — but the kernel DOES serve the dev_t
# (verified: raw open() on 189:* completes real URBs, and usb1 found the panda). So we
# create the node ourselves.
#
# Two details that each cost a debugging session to learn:
#   * the path must be ZERO-PADDED (%03d/%03d) — that is the exact string libusb builds;
#     "/dev/bus/usb/1/2" is invisible to it (LIBUSB_ERROR_NO_DEVICE).
#   * match on idVendor, NOT idProduct: a panda re-enumerates at a NEW bus address after
#     enter_bootstub, and flash() reconnects through that new node.
#
# v2: v1 deleted the node it had just created on every poll (the "is it still present"
# test could never match the last list element), so pandad raced a half-present node.
# All presence tests below use a trailing-space list, and a node is only removed after
# its device has been absent for two consecutive polls.
set -u

FAST=0.25
SLOW=2
PATTERN="${PANDA_USB_VIDS:-bbaa|0xbbaa|3801|0x3801}"
SYSFS="${PANDA_USB_SYSFS:-/sys/bus/usb/devices}"   # overridable so the loop is testable
CREATED=""   # " node " list, always trailing-spaced (see v1 bug)
MISS=""      # " node:count " list of consecutive polls the device was absent

while :; do
  HAVE=""

  for d in "$SYSFS"/*/; do
    [ -f "${d}idVendor" ] || continue
    v=$(cat "${d}idVendor" 2>/dev/null)
    printf '%s\n' "$v" | grep -qE "^(${PATTERN})$" || continue

    bus=$(cat "${d}busnum" 2>/dev/null)
    devn=$(cat "${d}devnum" 2>/dev/null)
    dt=$(cat "${d}dev" 2>/dev/null)
    [ -n "$bus" ] && [ -n "$devn" ] && [ -n "$dt" ] || continue
    maj=${dt%%:*}
    min=${dt##*:}

    node=$(printf '/dev/bus/usb/%03d/%03d' "$bus" "$devn")
    HAVE="$HAVE$node "

    want=$(printf '%x:%x' "$maj" "$min")
    cur=$(stat -c '%t:%T' "$node" 2>/dev/null)
    if [ ! -c "$node" ] || [ "$cur" != "$want" ]; then
      mkdir -p "$(dirname "$node")"
      rm -f "$node"
      if mknod "$node" c "$maj" "$min" 2>/dev/null; then
        chmod 666 "$node"
        echo "created $node (${maj}:${min}) idProduct=$(cat "${d}idProduct" 2>/dev/null)"
      else
        echo "FAILED to create $node (${maj}:${min})"
      fi
    fi
  done

  # Drop nodes whose device is gone. A stale node is a trap: pandad retries the flash
  # through the same path and would open a dead address.
  # CREATED = every node present this poll, plus nodes still inside their grace polls.
  # (v2 bug: new nodes were never added to CREATED, so they were never removed.)
  NEWCREATED="$HAVE"
  NEWMISS=""
  for n in $CREATED; do
    case " $HAVE " in *" $n "*) continue ;; esac  # present: kept via HAVE, miss counter reset
    # NB: the haystack is space-padded, not the needle. HAVE is built by appending, so its
    # FIRST element has no leading space — testing "$HAVE" directly misses it (that was v2).

    c=0
    for e in $MISS; do
      case "$e" in
        "$n:"*) c=${e##*:} ;;
        *) NEWMISS="$NEWMISS$e " ;;
      esac
    done

    c=$((c + 1))
    if [ "$c" -ge 2 ]; then
      [ -e "$n" ] && { rm -f "$n"; echo "removed $n (device gone)"; }
    else
      NEWCREATED="$NEWCREATED$n "          # grace poll: do not churn mid-renumeration
      NEWMISS="$NEWMISS$n:$c "
    fi
  done
  CREATED="$NEWCREATED"
  MISS="$NEWMISS"

  case "$HAVE" in
    "") sleep "$SLOW" ;;
     *) sleep "$FAST" ;;
  esac
done
