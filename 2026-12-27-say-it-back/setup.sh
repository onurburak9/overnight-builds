#!/bin/bash
# Fresh container: python env, speech models and AN4, about 2 minutes. Safe to run again.
set -e; HERE="$(cd "$(dirname "$0")" && pwd)"
python3 -m venv /tmp/work/v; . /tmp/work/v/bin/activate; pip install -q -r "$HERE/requirements.txt"
mkdir -p /tmp/models /tmp/an4; cd /tmp/models; B=https://github.com/k2-fsa/sherpa-onnx/releases/download
get() { [ -d "$2" ] || { curl -sL "$B/$1/$2.tar.bz2" -o "$2.tar.bz2" && tar xjf "$2.tar.bz2" && rm "$2.tar.bz2"; }; }
get tts-models vits-piper-en_US-libritts_r-medium &
for m in nemo-parakeet-tdt-0.6b-v2-int8 whisper-base.en nemotron-speech-streaming-en-0.6b-int8-2026-01-14 streaming-zipformer-en-kroko-2025-08-06; do get asr-models sherpa-onnx-$m & done
[ -d /tmp/an4/an4 ] || (cd /tmp/an4 && curl -sL https://dldata-public.s3.us-east-2.amazonaws.com/an4_sphere.tar.gz | tar xz) &
wait
# The evals also need each recogniser's transcripts of AN4, which are not in the repo: README.md, "Rebuild the transcripts"
