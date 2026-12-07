#!/usr/bin/env python3
"""G8 battery flight recorder: 1 Hz samples of charging state to CSV.

Writes /data/g8-persistent/battery.csv (rotates at 32 MB keeping one .1 file).
Columns are straight from the pm8150b_charger power_supply class.
"""
import os
import time

PS = "/sys/class/power_supply"
PATH = "/data/g8-persistent/battery.csv"
MAX_BYTES = 32 * 1024 * 1024
HDR = "ts,batt_status,capacity,vbat_uv,ibat_ua,usb_online,usb_volt_uv,usb_cur_ua,pd_vmax_uv,pd_imax_ua,icl_ua,chg_name\n"


def read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return ""


def rotate():
    try:
        if os.path.getsize(PATH) > MAX_BYTES:
            os.replace(PATH, PATH + ".1")
    except OSError:
        pass


def main():
    new = not os.path.exists(PATH)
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
            f.write(f"{time.time():.0f},{chg},{cap},{vbat},{ibat},{uon},{uv},{uc},{pdv},{pdi},{icl},{name}\n")
            f.flush()
            rotate()
            time.sleep(1.0)


if __name__ == "__main__":
    main()
