# sunnypilot-G8-tracking

Experimental fork of [sunnypilot](https://github.com/sunnyhaibin/sunnypilot)
(`staging-tici` line) carrying the delta required to run on an
**LG G8 ThinQ (LM-G820UM1, codename alphaplus)** on AGNOS — a Qualcomm
SM8150 Android 12 phone used as a driver-assistance computer.

This repository exists to make the G8 build **reproducible and upgradable**:
it tracks upstream sunnypilot on one side and our phone-specific work on
the other, so upstream can be re-merged and our changes re-applied cleanly.

> **Not affiliated with or endorsed by comma.ai, sunnypilot, or jefranc15.**
> This is an experimental driver-assistance device. Nothing here is
> safe or legal for public-road use without your own validation.

## Credit and base

The phone runs **AGNOS 18.2 for the G8**, provided by
[jefranc15/sunnypilot-G8](https://github.com/jefranc15/sunnypilot-G8)
(release `AGNOS-18.2-G8-R2`) — Android images, sensor bring-up (IMX363
road / IMX520 driver), OIS centering, DNGA safety, and the LG subsystem
glue. We intentionally build *on top of* his work and do not mirror his
artifacts here. Our delta starts at his branch tip; `git log --oneline
| grep -v jefranc` shows our commits.

## What our delta adds (branch `g8-local`)

| Area | Files | What it does |
|---|---|---|
| GPS | `system/g8gpsd/`, `locationd.py`, `locationd.cc`, `process_config.py` | Modem GNSS over QMI-on-QRTR daemon (no hardware GPS); disables stock ublox gpsd; IMU remap + GPS time-offset fixes |
| Camera | `imx363_g8*`, `camera_qcom2.cc`, `spectra.h` | Opt-in 1928×1208 road mode (`G8_ROAD_1928=1`), per-camera frame stall watchdog (auto-relaunch) |
| Models | `modeld.py`, `SConscript` | Community pkl adapter (POP Model v2 dict interface), GPU-probe build fallback, prebuilt-pkl compile skip |
| Manager | `cereal/services.py`, `process_config.py` | Kill models_manager at root; block micd/soundd; encoderd enabled |
| Car | `card.py`, `selfdrived.py` | SecOC hex-parse guard; ignore wideRoadCameraState (no wide cam) |
| UI | `battery_status.py`, `hud_renderer.py` | Onroad HUD battery widget |
| Bench | `scripts/dummy/g8_dummy_onroad.py` | Fake-panda onroad for parked testing (fixed drop-in ordering + ownership handling) |
| OS layer | `system/g8-os/` | Our systemd units, drop-ins, persistent helpers + idempotent installer (see its README) |

## Building the system from scratch

Hardware: LM-G820UM1 (unlocked bootloader), Black Panda + USB-C data
path (a USB hub is convenient), WiFi or USB ethernet.

1. **Flash AGNOS-G8.** Download jefranc15's `AGNOS-18.2-G8-R2` release
   images and follow his flashing instructions in his repo. Verify the
   phone boots and reaches the login shell (adb/ssh per his docs). We add
   nothing to and modify nothing inside his images.
2. **Install the OS customization layer.** Clone this repo's branch and run
   the installer (units, openpilot drop-ins, helper scripts, audio mask):
   ```sh
   git clone -b g8-local https://github.com/avarakin/sunnypilot-G8-tracking.git /data/openpilot
   cd /data/openpilot && sudo python3 system/g8-os/install.py
   ```
3. **Manual system setup** (deliberately not automated — contains
   site-specific credentials):
   - timezone: `timedatectl set-timezone <region/city>`
   - WiFi: `nmcli device wifi connect <SSID> password <pass>`
     (do **not** use `nmcli connection add` — it has aborted NM here)
   - ssh authorized_keys for user `comma` + passwordless sudo
   - git push (optional): `ssh-keygen -t ed25519 -f /data/g8-persistent/g8-phone-deploy`,
     register the public half as a repo Deploy Key, then
     `git config core.sshCommand "ssh -i /data/g8-persistent/g8-phone-deploy -o UserKnownHostsFile=/data/g8-persistent/known_hosts"`
   - firmware staging for venus/encoder + audio DSP:
     populate `/data/g8-firmware-merged-static/` and point
     `firmware_class.path` at it (drop-ins `46/47-g8-icp*` do the wiring;
     the binaries come from your own backups — they are not in this repo)
4. **Driving model.** Never download models via the sunnypilot Models UI
   on this device (stock bundles don't fit this fork's tinygrad build).
   Deploy a community pkl manually:
   - fetch POP Model v2 from the community model catalog
     (sunnypilot model docs page → GitLab artifacts; large files are
     chunked — reassemble and verify the sha256 against the manifest)
   - place it at `selfdrive/modeld/models/driving_tinygrad.pkl`
   - enable the matching sensor mode: keep drop-in `road-1928.conf`
     (`G8_ROAD_1928=1`) — the IMX363 1928×1208@20 mode exists in this
     tree for exactly this purpose
   - the `G8_COMMUNITY_PKL_V1` adapter in `modeld.py` handles the
     community dict-pkl interface automatically
   - expected cost (bench, this hardware): 20.0 fps, 0 dropped frames,
     ~22 ms median model time, ~60 % GPU
5. **Params:** `DisablePowerDown=1`, keep params files `comma:comma 600`
   (a root-owned param crashes the manager at bootlog — see commit
   history around AlphaLongitudinalEnabled).
6. **Rebuild & first drive.** `sudo systemctl restart g8-openpilot`;
   parked validation with `scripts/dummy/g8_dummy_onroad.py` (then stop
   it!); first real drive expect 1.5–2 h for steering self-learning +
   calibration convergence.

## Verifying a bench run without a car

```sh
sudo python3 scripts/dummy/g8_dummy_onroad.py start
# modeld blocks at params.get("CarParams", block=True) until card has a
# fingerprint — with CarParams persisted from any past real drive, the
# full stack (camerad+modeld+dmon) runs. `pip install py-spy` +
# `py-spy dump --pid` tells blocked from crashed instantly.
sudo python3 scripts/dummy/g8_dummy_onroad.py stop   # ALWAYS clean up
```

## Repository conventions

- Branch `g8-local` = production. Upstream merges land on a separate
  branch first; we do not merge upstream into `g8-local` blind.
- `/data/local/tmp` is wiped on reboot — anything persistent belongs in
  `/data/g8-persistent/` (or tracked under `system/g8-os/helpers/`).
- Large binaries (images, pkls, firmwares, route logs) are intentionally
  excluded everywhere.
