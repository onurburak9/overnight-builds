#!/bin/sh
# Real speech-to-text, optional; run setup.sh first. usage: sh setup_stt.sh [WORK_DIR] [MODELS_DIR]
# results/stt.json.gz holds what the recognisers wrote: with it this takes seconds. Without it: 1.5 GB of models, about 35 minutes on 4 cores.
set -e; cd "$(dirname "$0")"; W=${1:-/tmp/w}; M=${2:-/tmp/models}; PY=/tmp/lk/bin/python; mkdir -p "$W/stt" "$M"
if [ -f results/stt.json.gz ]; then $PY evals/pack_stt.py unpack "$W/stt" results/stt.json.gz; else
  uv pip install -q --python $PY sherpa-onnx==2.0.4
  for m in nemotron-speech-streaming-en-0.6b-int8-2026-01-14 nemo-parakeet-tdt-0.6b-v2-int8 streaming-zipformer-en-kroko-2025-08-06; do
    [ -d "$M/sherpa-onnx-$m" ] || curl -sL https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-$m.tar.bz2 | tar xj -C "$M"; done
  for n in kroko nemotron parakeet parakeet-grow; do $PY evals/real_stt.py "$W" "$M" $n "$W/stt/$n.json" 2>/dev/null; done; $PY evals/pack_stt.py pack "$W/stt" results/stt.json.gz; fi
$PY evals/real_words.py "$W" "$W/stt"; $PY evals/digits.py "$W" "$W/stt"
