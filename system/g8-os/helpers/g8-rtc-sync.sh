#!/bin/bash
# LG G8 RTC bridge (R2 kernel: qcom,qpnp-rtc on /dev/rtc0).
# restore: if RTC holds a sane time ahead of the (boot-fallback) system clock, set system clock from it.
# save:    write the (synced) system clock into the RTC.
MODE="${1:-save}"
# AGNOS rootfs lacks the udev rule; create the device node on demand.
if [ ! -e /dev/rtc0 ]; then
  MAJ=$(awk '$2=="rtc" {print $1}' /proc/devices)
  [ -n "$MAJ" ] && mknod /dev/rtc0 c "$MAJ" 0 && chmod 600 /dev/rtc0
fi
/usr/bin/python3 - "$MODE" <<'PY'
import sys, os, time, struct, calendar, subprocess, fcntl
mode = sys.argv[1]
RTC_RD_TIME, RTC_SET_TIME = 0x80247005, 0x40247006
FLOOR = calendar.timegm((2025, 1, 1, 0, 0, 0))  # reject pre-2025 RTC garbage
def unpack(b):
    s, mi, h, d, mo, y, *_ = struct.unpack("9i", b)
    try: return calendar.timegm((y + 1900, mo + 1, d, h, mi, s, 0, 0, 0))
    except Exception: return None
fd = os.open("/dev/rtc0", os.O_RDWR)
if mode == "restore":
    rtc = unpack(fcntl.ioctl(fd, RTC_RD_TIME, b"\0" * 36))
    now = time.time()
    print(f"rtc={rtc} sys={int(now)}", end=" ")
    if rtc and rtc > FLOOR and rtc > now + 120:
        subprocess.run(["date", "-u", "-s", f"@{rtc}"], check=True)
        print(f"system clock set from RTC -> {time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(rtc))}")
    else:
        print("no action")
else:
    now = int(time.time())
    if now < FLOOR:
        print("system clock implausible; not writing RTC"); sys.exit(0)
    tm = time.gmtime(now)
    buf = struct.pack("9i", tm.tm_sec, tm.tm_min, tm.tm_hour, tm.tm_mday,
                      tm.tm_mon - 1, tm.tm_year - 1900, tm.tm_wday, tm.tm_yday - 1, -1)
    fcntl.ioctl(fd, RTC_SET_TIME, buf)
    back = unpack(fcntl.ioctl(fd, RTC_RD_TIME, b"\0" * 36))
    print(f"RTC saved: {back} (delta={back-now})")
PY
