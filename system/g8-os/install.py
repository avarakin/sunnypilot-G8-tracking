#!/usr/bin/env python3
"""Install the G8 OS customization layer (run: sudo python3 system/g8-os/install.py).
Idempotent. Copies units/dropins/helpers, masks g8-audio, daemon-reload."""
import os, shutil, subprocess, sys

SRC = os.path.dirname(os.path.abspath(__file__))
UNITS = os.path.join(SRC, "units")
DROPINS = os.path.join(SRC, "dropins")
HELPERS = os.path.join(SRC, "helpers")
SD = "/etc/systemd/system"
PERSIST = "/data/g8-persistent"

def run(cmd):
    print("+", cmd)
    subprocess.run(cmd, shell=True, check=False)

def main():
    if os.geteuid() != 0:
        sys.exit("run under sudo")
    os.makedirs(PERSIST, exist_ok=True)
    os.makedirs(os.path.join(SD, "g8-openpilot.service.d"), exist_ok=True)

    for f in sorted(os.listdir(UNITS)):
        dst = os.path.join(SD, f)
        shutil.copy2(os.path.join(UNITS, f), dst)
        print("unit:", dst)
    # mask ADSP audio (boot 5:16 -> 1:05). g8-audio.service unit file above is the backup.
    run(f"ln -sf /dev/null {SD}/g8-audio.service")
    print("masked: g8-audio.service (original kept in units/g8-audio.service)")

    for f in sorted(os.listdir(DROPINS)):
        shutil.copy2(os.path.join(DROPINS, f), os.path.join(SD, "g8-openpilot.service.d", f))
        print("dropin:", f)

    for f in sorted(os.listdir(HELPERS)):
        dst = os.path.join(PERSIST, f)
        shutil.copy2(os.path.join(HELPERS, f), dst)
        os.chmod(dst, 0o755)
    print("helpers ->", PERSIST)

    run("systemctl daemon-reload")
    for u in ("g8-time-sync", "g8-kmsg-log"):
        run(f"systemctl enable --now {u}.service")
    print("DONE. Manual extras NOT automated: timezone (timedatectl set-timezone <your/TZ>),")
    print("WiFi (nmcli), SSH keys, git deploy key (ssh-keygen + GitHub repo key).")

if __name__ == "__main__":
    main()
