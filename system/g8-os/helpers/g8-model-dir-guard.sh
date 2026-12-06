#!/bin/bash
# G8 model-dir guard: retire stock-bundle chunk pollution of the driving model chain.
#
# Why: sunnypilot's models_manager (or a stock scons compile) can place
# driving_tinygrad.pkl.chunkNNofNN + chunkmanifest in the models dir.
# common/file_chunker.read_file_chunked prefers the manifest+chunks over the
# monolithic pkl, so modeld loads a stock model with no warp for the G8
# camera resolution (2016x1136) -> TypeError crash-loop -> calibration stuck at 0%.
#
# The hand-compiled G8 model is the monolithic driving_tinygrad.pkl; its hash
# must match the backup copy in model-artifacts. If chunks appear while that
# valid monolithic exists, the chunks are pollution: delete them.
#
# NOTE: only touches driving_* files. The seeded dmonitoring_model_tinygrad.pkl
# chunk pair is the legitimate dm model and is never touched.

set -u
MODELS=/data/openpilot/selfdrive/modeld/models
REF=/data/g8-persistent/model-artifacts/driving_tinygrad.new.pkl
LOG=/data/g8-persistent/logs/model-guard.log
MONO="$MODELS/driving_tinygrad.pkl"
MANIFEST="$MODELS/driving_tinygrad.pkl.chunkmanifest"

log() { echo "$(date -u '+%F %T') $*" >> "$LOG"; }

# No manifest -> nothing to do (fast path, keeps ExecStartPre cheap).
[ -f "$MANIFEST" ] || exit 0

if [ ! -f "$MONO" ]; then
  log "WARN manifest present but monolithic driving_tinygrad.pkl MISSING - manual intervention needed, not touching anything"
  exit 0
fi

MONO_SHA=$(sha256sum "$MONO" | cut -d' ' -f1)
REF_SHA=$(sha256sum "$REF" | cut -d' ' -f1)

if [ "$MONO_SHA" != "$REF_SHA" ]; then
  log "WARN manifest present and monolithic exists but HASH MISMATCH (mono=$MONO_SHA ref=$REF_SHA) - not touching anything"
  exit 0
fi

# Manifest present + valid hand-compiled monolithic -> chunks are pollution.
rm -f "$MODELS/driving_tinygrad.pkl.chunk"*
log "RETIRED driving_tinygrad.pkl chunk trio + manifest (valid monolithic $MONO_SHA preserved)"
exit 0
