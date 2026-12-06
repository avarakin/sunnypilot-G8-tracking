#!/bin/sh
# g8-panda-test.sh v3 — is the "no raw USB" wall real, or was my device node misnamed?
#
# libusb wants /dev/bus/usb/001/002 (zero-padded); v2 made /dev/bus/usb/1/2. So this run
# creates BOTH spellings and then tests the kernel directly with os.open(), with libusb
# removed from the path entirely. ENODEV => nothing serves the dev_t => kernel wall, real.
# Any other errno (or success) => the wall is a mirage and pandad is one udev rule away.
#
# Gated on /data/g8-panda-test/ENABLE. Diagnostic only: no flashing, services untouched.
set -u

D=/data/g8-panda-test
R=$D/RESULT.txt
STICK=$D/stick-copy.log
PY=/usr/local/venv/bin/python3
[ -x "$PY" ] || PY=/data/openpilot/venv/bin/python3
[ -x "$PY" ] || PY=python3
export PYTHONPATH=/data/openpilot

[ -f "$D/ENABLE" ] || exit 0
mkdir -p "$D"
log() { echo "$@" >>"$R" 2>&1; }
sec() { log ""; log "########## $* ##########"; }
up()  { cut -d' ' -f1 /proc/uptime; }

log ""
log "########################################################"
log "# panda raw-USB wall test v3   start up=$(up)s"
log "########################################################"

# ---- 1. wait for enumeration (this kernel's sysfs idVendor has no 0x prefix) ------------
i=0; dev=""
while [ "$i" -lt 150 ]; do
  for d in /sys/bus/usb/devices/*/; do
    [ -f "$d/idVendor" ] || continue
    v=$(tr -d ' \n\r' <"$d/idVendor" 2>/dev/null)
    case "$v" in bbaa|0xbbaa|3801|0x3801) dev=$d; break ;; esac
  done
  [ -n "$dev" ] && break
  i=$((i+1)); sleep 1
done
log "detected after ${i}s: dev=[$dev]  up=$(up)s"
log "role = $(cat /sys/bus/platform/devices/a600000.ssusb/mode 2>/dev/null)"
if [ -z "$dev" ]; then
  log "!! no panda enumerated — attach before power-on and retry"
  log "DONE (no device) up=$(up)s"; exit 0
fi
BUS=$(tr -d '\n' <"$dev/busnum" 2>/dev/null)
DEVN=$(tr -d '\n' <"$dev/devnum" 2>/dev/null)
log "bus=$BUS devnum=$DEVN  sysfs dev_t=$(cat "$dev/dev" 2>/dev/null)"

# ---- 2. create the node under BOTH spellings -------------------------------------------
sec "A create nodes for both spellings"
DT=$(cat "$dev/dev" 2>/dev/null)
MAJ=${DT%%:*}; MIN=${DT##*:}
PAD=$(printf '%03d/%03d' "$BUS" "$DEVN")
for path in "/dev/bus/usb/$PAD" "/dev/bus/usb/$BUS/$DEVN"; do
  mkdir -p "$(dirname "$path")"
  if [ -e "$path" ]; then
    log "  $path already exists"
  elif [ -n "$MAJ" ] && mknod "$path" c "$MAJ" "$MIN" 2>>"$R"; then
    chmod 666 "$path"; log "  created $path"
  else
    log "  could NOT create $path"
  fi
  ls -l "$path" 2>&1 | sed 's/^/    /' >>"$R"
done
log "  kernel-side registration markers:"
log "    /sys/dev/char/$MAJ:$MIN -> $(ls -l /sys/dev/char/$MAJ:$MIN 2>/dev/null || echo ABSENT)"
log "    /sys/class/usb_device   -> $(ls -ld /sys/class/usb_device 2>/dev/null || echo ABSENT)"
log "    mount -t usbfs          -> $(mount -t usbfs none /dev/bus/usb 2>&1 | head -1 || true)"

# ---- 3. THE TEST: raw open(), no libusb in the path ------------------------------------
sec "B raw os.open() on the node — libusb removed from the equation"
GPBUS=$BUS GPDEV=$DEVN timeout 60 "$PY" - <<'PYEOF' >>"$R" 2>&1
import os, errno, sys
bus, dev = int(os.environ["GPBUS"]), int(os.environ["GPDEV"])
paths = ["/dev/bus/usb/%03d/%03d" % (bus, dev), "/dev/bus/usb/%d/%d" % (bus, dev)]
for p in paths:
    try:
        st = os.stat(p)
        print(f"{p}: exists, char {os.major(st.st_rdev)}:{os.minor(st.st_rdev)}")
    except OSError as e:
        print(f"{p}: stat failed {errno.errorcode.get(e.errno)}"); continue
    try:
        fd = os.open(p, os.O_RDWR)
        print(f"{p}: ** OPEN OK ** (fd {fd}) -> kernel DOES serve this device")
        os.close(fd)
    except OSError as e:
        print(f"{p}: OPEN FAILED errno {e.errno} {errno.errorcode.get(e.errno)} \"{e.strerror}\"")
print()
print("verdict:")
print("  ENODEV (19)  -> nothing serves the dev_t: kernel exposes no raw-USB path. wall is REAL.")
print("  EACCES (13)  -> kernel serves it, permissions only. wall is NOT real.")
print("  EBUSY (16)   -> kernel serves it and someone else holds it. wall is NOT real.")
print("  OK           -> kernel serves it. wall is NOT real; pandad needs a node + rule.")
PYEOF
log "  raw test rc=$?"

# ---- 4. libusb's own account, verbose ---------------------------------------------------
sec "C libusb with LIBUSB_DEBUG=4 (which paths does it actually try)"
LIBUSB_DEBUG=4 timeout 60 "$PY" - <<'PYEOF' >>"$R" 2>&1
import os
os.environ.setdefault("LIBUSB_DEBUG", "4")
try:
    import usb1
    ctx = usb1.USBContext()
    for d in ctx.getDeviceIterator(skip_on_error=False):
        if d.getVendorID() in (0xbbaa, 0x3801):
            print(f"found bus{d.getBusNumber()} dev{d.getDeviceAddress()}")
            try:
                h = d.open(); print("  open OK"); h.close()
            except Exception as e:
                print("  open:", type(e).__name__, e)
except Exception as e:
    print("libusb failed:", type(e).__name__, e)
print("--- Panda.list() ---")
try:
    from panda import Panda
    print("Panda.list() ->", Panda.list())
except Exception as e:
    print("Panda.list():", type(e).__name__, e)
PYEOF
log "  libusb test rc=$?"
log "  usb-related kernel log lines:"
systemctl stop g8-kmsg-capture.service 2>/dev/null
timeout 4 cat /dev/kmsg > "$D/kmsg.txt" 2>/dev/null
systemctl start g8-kmsg-capture.service 2>/dev/null
grep -aiE "xhci|usb [0-9]-|bbaa|ddcc|denied|ep [0-9]" "$D/kmsg.txt" 2>/dev/null | tail -12 | sed 's/^/    /' >>"$R"

# ---- 5. who holds what -----------------------------------------------------------------
sec "D state of the live stack (untouched this run)"
ppid=$(pgrep -f pandad 2>/dev/null | head -1)
log "  pandad pid=[$ppid] holding $(ls -l /proc/$ppid/fd 2>/dev/null | grep -c 'bus/usb') bus/usb fd(s)"
journalctl -b --no-pager 2>/dev/null | grep -aiE "panda|usb 1-1" | tail -8 | sed 's/^/    /' >>"$R"

# ---- 6. copy results to a USB stick, so we get them without unplugging the panda -------
sec "E stick copy (USB_STORAGE=y, so this should work)"
DST=""
for mnt in /media/* /run/media/*; do
  [ -d "$mnt" ] || continue
  [ -w "$mnt" ] || continue
  DST=$mnt
  break
done
if [ -z "$DST" ]; then
  for blk in /dev/block/sd[a-z][0-9] /dev/sd[a-z][0-9]; do
    [ -b "$blk" ] || continue
    mkdir -p /mnt/stick
    if mount -o rw "$blk" /mnt/stick 2>>"$STICK"; then DST=/mnt/stick; log "  mounted $blk at /mnt/stick"; break
    else
      log "  $blk: $(tail -1 "$STICK" 2>/dev/null)"
      umount /mnt/stick 2>/dev/null
    fi
  done
fi
if [ -n "$DST" ]; then
  mkdir -p "$DST/g8-panda-test"
  for f in RESULT.txt kmsg.txt; do
    [ -f "$D/$f" ] && cp "$D/$f" "$DST/g8-panda-test/$f" 2>>"$STICK" && log "  copied $f -> $DST/g8-panda-test/"
  done
  sync
  log "  stick contents: $(ls -l "$DST/g8-panda-test" 2>/dev/null | tr '\n' ' ')"
else
  log "  no writable mounted storage found (that is fine; the panda is still attached so adb is away)"
fi

log "DONE up=$(up)s"
