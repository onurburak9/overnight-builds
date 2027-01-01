#!/bin/sh
# From nothing to every number: about 40 minutes on 4 cores, nearly all of it the turn detectors. Needs uv, node, 6 GB of disk.
# usage: sh setup.sh [WORK_DIR]      (default /tmp/w). results/ holds the turns and the detectors' answers: with them, steps 3 and 4 are skipped.
# The voice detector's last digits differ between processors, so a rebuild moves a few turns in a hundred; use both files or neither.
set -e; cd "$(dirname "$0")"; W=${1:-/tmp/w}; mkdir -p "$W/raw"
[ -d /tmp/lk ] || uv venv -q --python 3.12 /tmp/lk; uv pip install -q --python /tmp/lk/bin/python -r requirements.txt; PY=/tmp/lk/bin/python
# 1. recordings and transcripts (CC BY 4.0), 680 MB
[ -e "$W/audio" ] || { curl -sL https://codeload.github.com/cricketclub/gridspace-stanford-harper-valley/tar.gz/HEAD | tar xz -C "$W/raw" --strip-components=1 --wildcards '*/data/*'; ln -s "$W/raw/data/audio" "$W/audio"; ln -s "$W/raw/data" "$W/data"; }
# 2. voice detector over every channel (1 min)   3. caller turns
export OMP_NUM_THREADS=1; [ -d "$W/vad" ] || $PY evals/vad_all.py "$W/audio" "$W/vad"
# 4. turn detectors over every pause (about 30 min); smart-turn's model comes out of the pipecat package
if [ -f results/p.json.gz ]; then gunzip -c results/p.json.gz > "$W/p.json"; gunzip -c results/turns.json.gz > "$W/turns.json"; else
  $PY evals/make_turns.py "$W" "$W/turns.json"; uvx pip download -q --no-deps pipecat-ai==1.19.0 -d "$W/pc"
  unzip -qoj "$W"/pc/pipecat*.whl '*smart-turn-v3.2-cpu.onnx' -d "$W"; SMART_TURN="$W/smart-turn-v3.2-cpu.onnx" $PY evals/detect.py "$W" "$W/turns.json" "$W/p.json"; fi
$PY page/export.py "$W"; $PY page/clips.py "$W"
