#!/usr/bin/env python3
"""G8 battery flight recorder: 1 Hz samples of charging state to CSV.

Writes /data/g8-persistent/battery.csv (rotates at 32 MB keeping one .1 file).
Columns are straight from the pm8150b_charger power_supply class.
"""
import os
import time

PS = "/sys/class/power_supply"
TH = "/sys/class/thermal"
GPU_BUSY = "/sys/class/kgsl/kgsl-3d0/gpu_busy_percentage"
CLOCK_FLOOR = 1735689600  # 2025-01-01
CLOCK_FILE = "/data/g8-persistent/last-good-time"
PATH = "/data/g8-persistent/battery.csv"
MAX_BYTES = 32 * 1024 * 1024
HDR = "ts,batt_status,capacity,vbat_uv,ibat_ua,usb_online,usb_volt_uv,usb_cur_ua,pd_vmax_uv,pd_imax_ua,icl_ua,chg_name,cpu_c,gpu_c,batt_c,cpu_pct,gpu_pct\n"


def read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return ""


def max_zone(prefix, suffix):
  vals = []
  try:
    for d in os.listdir(TH):
      try:
        t = open(os.path.join(TH, d, "type")).read().strip()
      except OSError:
        continue
      if t.startswith(prefix) and t.endswith(suffix):
        try:
          vals.append(int(open(os.path.join(TH, d, "temp")).read().strip()) // 1000)
        except (OSError, ValueError):
          pass
  except OSError:
    pass
  return max(vals) if vals else ""


def batt_temp():
  try:
    return round(int(open("/sys/class/power_supply/battery/temp").read().strip()) / 10)
  except (OSError, ValueError):
    return ""



def cpu_snapshot():
  try:
    with open("/proc/stat") as f:
      parts = [int(x) for x in f.readline().split()[1:]]
    idle = parts[3] + (parts[4] if len(parts) > 4 else 0)
    return idle, sum(parts)
  except (OSError, ValueError):
    return None


def gpu_busy():
  try:
    return int(open(GPU_BUSY).read().strip().rstrip("%"))
  except (OSError, ValueError):
    return ""


def save_clock(now):
  # poor-man's RTC: persist wall time so an RTC-less boot can restore it
  if now > CLOCK_FLOOR:
    try:
      with open(CLOCK_FILE, "w") as f:
        f.write(str(int(now)))
    except OSError:
      pass



def rotate():
    try:
        if os.path.getsize(PATH) > MAX_BYTES:
            os.replace(PATH, PATH + ".1")
    except OSError:
        pass


def main():
    new = not os.path.exists(PATH)
    prev_cpu = cpu_snapshot()
    last_clock_save = 0.0
    rotate()
    with open(PATH, "a") as f:
        if new:
            f.write(HDR)
        while True:
            b = os.path.join(PS, "battery")
            u = os.path.join(PS, "usb")
            chg = read(b + "/status")
            cap = read(b + "/capacity")
            vbat = read(b + "/voltage_now")
            ibat = read(b + "/current_now")
            uon = read(u + "/online")
            uv = read(u + "/voltage_now")
            uc = read(u + "/current_now")
            pdv = read(u + "/pd_voltage_max")
            pdi = read(u + "/pd_current_max")
            icl = read(b + "/input_current_limit")
            name = read(b + "/charger_name")
            cur_cpu = cpu_snapshot()
            if prev_cpu and cur_cpu:
              di = cur_cpu[0] - prev_cpu[0]
              dt = cur_cpu[1] - prev_cpu[1]
              cpu_pct = round(100.0 * (dt - di) / dt) if dt > 0 else ""
            else:
              cpu_pct = ""
            prev_cpu = cur_cpu
            gpu_pct = gpu_busy()
            cpu_t = max_zone("cpu-", "-usr")
            gpu_t = max_zone("gpuss-", "usr")
            bat_t = batt_temp()
            f.write(f"{time.time():.0f},{chg},{cap},{vbat},{ibat},{uon},{uv},{uc},{pdv},{pdi},{icl},{name},{cpu_t},{gpu_t},{bat_t},{cpu_pct},{gpu_pct}\n")
            f.flush()
            rotate()
            if time.monotonic() - last_clock_save >= 60:
              last_clock_save = time.monotonic()
              save_clock(time.time())
            time.sleep(1.0)


if __name__ == "__main__":
    main()
