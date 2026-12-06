#!/bin/bash
# jefranc15's g8-patch-sunnypilot.sh generates get_device_type() -> "g8".
# That value is unusable with the published snapshot: cereal/log.capnp has no
# "g8" DeviceType enumerant (breaks hardwared) and gui_app.big_ui() plus
# DEVICE_CAMERAS are keyed to "tici" (otherwise the UI renders 536x240).
# Normalise to the repo-committed "tici" after every seed.
set -u
H=/data/openpilot/system/hardware/g8/hardware.py
[ -f "$H" ] || exit 0
sed -i 's/return *"g8"/return "tici"/' "$H"
chown comma:comma "$H"
chmod 644 "$H"
echo "G8_DEVICE_TYPE=$(sed -n '/def get_device_type/{n;p}' "$H" | tr -dc 'a-z"')"
