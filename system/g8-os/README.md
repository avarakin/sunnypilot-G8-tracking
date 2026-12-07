# G8 OS customization layer (ours, on top of jfrank AGNOS 18.2 G8-R2)

Everything we add at the *system* level (not the openpilot tree, which lives
elsewhere in this repo). Install: `sudo python3 system/g8-os/install.py`.

## units/
- `g8-time-sync.service` — clock sync (systemd-timesyncd is broken by AGNOS mount ns; unit runs `/data/g8-persistent/g8-time-sync.sh`).
- `g8-kmsg-log.service` — persistent kernel log to `/data/g8-persistent/kmsg.log` (32 MB rotation; `dmesg` is broken, read `/dev/kmsg`).
- `g8-battlog.service` — battery flight recorder: 1 Hz sysfs sampler to `/data/g8-persistent/battery.csv` (32 MB rotation), columns incl. pd_voltage_max/pd_current_max — used to prove the 5 V/1 A hub ceiling.
- `g8-audio.service` — ORIGINAL unit kept as backup; installer MASKS it (null-symlink). ADSP audio never boots; unmasked it cost 4m30s of boot time. Undo: `rm /etc/systemd/system/g8-audio.service; cp units/g8-audio.service /etc/systemd/system/; systemctl daemon-reload`.

## dropins/ (for g8-openpilot.service.d)
- `block-unsupported.conf` — `BLOCK=micd,soundd` (micd has no ALSA backend, soundd needs ADSP).
- `main-wide-only.conf` — driver camera re-enable marker (P1 fix vs old DISABLE_DRIVER state).
- `road-1928.conf` — `G8_ROAD_1928=1`, IMX363 1928x1208 mode required by POPv2.
- `46-g8-icp.conf`, `47-g8-icp-merged-path.conf` — firmware_class.path -> `/data/g8-firmware-merged-static` (venus/encoder + a640_zap load from there).
- `*.G8_*` files — decision markers, inert.

## helpers/
Runtime scripts referenced by the units + bench/panda/diagnostic tooling
(model benches, panda test, rtc sync, model-dir guard, screenshot, dummy
publisher). `/data/local/tmp` is wiped on reboot — this layer persists to `/data/g8-persistent/`.

## Not automated (do manually after reflash)
- `timedatectl set-timezone <zone>`
- WiFi: `nmcli device wifi connect <SSID> password <pass>` (never `connection add`)
- SSH authorized_keys for `comma`, passwordless sudo drop-in
- git push: `ssh-keygen -t ed25519 -f /data/g8-persistent/g8-phone-deploy`, register as repo Deploy Key (write), `git config core.sshCommand "ssh -i /data/g8-persistent/g8-phone-deploy -o UserKnownHostsFile=/data/g8-persistent/known_hosts"`
- firmware staging dir `/data/g8-firmware-merged-static/` (large binaries — not in git; see host project repo 27-r2upgrade notes)
- `DisablePowerDown=1` + model pkl swap are openpilot params/files, see 28-models/POPV2-DEPLOY.md
