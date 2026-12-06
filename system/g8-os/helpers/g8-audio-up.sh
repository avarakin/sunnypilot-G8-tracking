#!/bin/sh
# Bring up the LG G8 internal speaker on AGNOS/sunnypilot.
#
# The speaker is a TFA9872 smart amp fed by the secondary MI2S backend
# (SEC_MI2S_RX -> MultiMedia1). Nothing in AGNOS boots the ADSP, and the
# LPASS/MI2S clocks only exist once the ADSP is up, so audio is silent until
# this runs. The TFA container init (tfa_start) still fails with err 78 because
# the ADSP never registers the vendor TFADSP custom module (no ACDB loader on
# AGNOS); that does not stop audio - the amp amplifies the I2S stream.
#
# Steps, all idempotent:
#   1. boot the ADSP and wait for it to come ONLINE
#   2. wait for the ASoC card (sm8150-tavil-snd-card) to register
#   3. create the /dev/snd nodes and /dev/msm_audio_cal: AGNOS' udev creates no
#      nodes for this card and /dev is tmpfs, so they are gone after every boot
#   4. switch on the SEC_MI2S_RX -> MultiMedia1 route (DAPM), off by default
#   5. nudge soundd so PortAudio re-enumerates the now-usable device

set -eu

BOOT_ADSP=/sys/kernel/boot_adsp/boot
SND_CARD=/proc/asound/card0
CAL_NODE=/dev/msm_audio_cal
CAL_MAJOR=10
CAL_MINOR=33
# 0 = adsp in this kernel's subsys ordering; resolved by name below.
ADSP_STATE=""
ROUTE_CTRL='SEC_MI2S_RX Audio Mixer MultiMedia1'
WAIT_CARD_SECS=240

log() { echo "g8-audio: $*"; }

find_adsp_state() {
  for d in /sys/bus/msm_subsys/devices/subsys*; do
    [ "$(cat "$d/name" 2>/dev/null)" = "adsp" ] && { echo "$d/state"; return 0; }
  done
  return 1
}

# 1. ADSP
ADSP_STATE="$(find_adsp_state || true)"
if [ -z "$ADSP_STATE" ]; then
  log "no adsp subsys node found, skipping ADSP boot"
elif [ "$(cat "$ADSP_STATE" 2>/dev/null)" = "ONLINE" ]; then
  log "adsp already ONLINE"
else
  if [ -w "$BOOT_ADSP" ]; then
    echo 1 > "$BOOT_ADSP"
  else
    log "cannot write $BOOT_ADSP"
  fi
  i=0
  while [ "$i" -lt 30 ]; do
    [ "$(cat "$ADSP_STATE" 2>/dev/null)" = "ONLINE" ] && break
    sleep 1
    i=$((i + 1))
  done
  log "adsp state: $(cat "$ADSP_STATE" 2>/dev/null || echo unknown)"
fi

# 2. Sound card. It registers on its own (deferred probe), but late; wait for it
#    so the route switch below actually exists.
i=0
while [ ! -e "$SND_CARD" ] && [ "$i" -lt "$WAIT_CARD_SECS" ]; do
  sleep 2
  i=$((i + 2))
done
if [ ! -e "$SND_CARD" ]; then
  log "sound card never appeared after ${WAIT_CARD_SECS}s, giving up"
  exit 1
fi
log "sound card: $(cat /proc/asound/card0/id 2>/dev/null || echo present)"

# 3a. ALSA nodes. Without these, amixer/aplay/PortAudio cannot see the card even
#     though /proc/asound/card0 exists ("Cannot get card index for 0").
mkdir -p /dev/snd
made=0
for d in /sys/class/sound/*; do
  name="$(basename "$d")"
  case "$name" in
    pcm* | control* | hwC* | compr* | timer | seq) ;;
    *) continue ;;
  esac
  [ -f "$d/dev" ] || continue
  dev="$(cat "$d/dev")"
  node="/dev/snd/$name"
  if [ ! -e "$node" ]; then
    mknod "$node" c "${dev%%:*}" "${dev##*:}" || continue
    chown root:audio "$node"
    chmod 660 "$node"
    made=$((made + 1))
  fi
done
log "created $made /dev/snd nodes"

# 3b. Calibration misc node (used by RTAC cal tooling only; harmless if unused).
if [ ! -c "$CAL_NODE" ]; then
  mknod "$CAL_NODE" c "$CAL_MAJOR" "$CAL_MINOR"
  chown root:audio "$CAL_NODE"
  chmod 660 "$CAL_NODE"
  log "created $CAL_NODE ($CAL_MAJOR:$CAL_MINOR)"
fi

# 4. Route: SEC_MI2S_RX -> MultiMedia1. Two boolean values (both must be on).
if amixer -D hw:0 cset name="$ROUTE_CTRL" on,on >/dev/null 2>&1; then
  log "route '$ROUTE_CTRL' enabled"
else
  # Some card builds expose it as a single-value switch.
  if amixer -D hw:0 cset name="$ROUTE_CTRL" on >/dev/null 2>&1; then
    log "route '$ROUTE_CTRL' enabled (single value)"
  else
    log "WARN: could not enable route '$ROUTE_CTRL'"
    amixer -D hw:0 scontrols 2>/dev/null | grep -i "MI2S_RX Audio Mixer" | sed 's/^/g8-audio:   /' || true
  fi
fi

# 5. soundd may have opened PortAudio before the card existed; let the manager
#    respawn it now that the device is real.
if pgrep -x soundd >/dev/null 2>&1; then
  pkill -x soundd || true
  log "restarted soundd"
fi

log "done"
