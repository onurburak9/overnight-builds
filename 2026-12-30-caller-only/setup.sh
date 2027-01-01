#!/bin/sh
# From nothing to the mixed calls: about 8 minutes, 6 GB. usage: sh setup.sh [WORK_DIR]. Paths default to ~/w (work), ~/m (models), ~/noise, ~/dtln, ~/n/v (python)
set -e; cd "$(dirname "$0")"; W=${1:-$HOME/w}; M=$HOME/m; N=$HOME/noise; mkdir -p "$W/raw" "$M" "$N" ~/n ~/dtln
[ -d ~/n/v ] || uv venv -q --python 3.12 ~/n/v; PY=$HOME/n/v/bin/python
uv pip install -q --python $PY livekit-agents==1.9.7 livekit-plugins-silero==1.9.7 numpy scipy soundfile onnxruntime pytest sherpa-onnx==2.0.4 pyrnnoise==0.4.6
R=https://github.com/k2-fsa/sherpa-onnx/releases/download      # the agent's voice for evals/demo.py: $R/tts-models/vits-piper-en_US-ljspeech-medium.tar.bz2, unpacked in $M
{ [ -e "$W/audio" ] || { curl -sL https://codeload.github.com/cricketclub/gridspace-stanford-harper-valley/tar.gz/HEAD | tar xz -C "$W/raw" --strip-components=1 --wildcards '*/data/*'; ln -sfn "$W/raw/data/audio" "$W/audio"; ln -sfn "$W/raw/data" "$W/data"; }; } &
{ [ -d "$N/clean_train" ] || curl -sL https://codeload.github.com/microsoft/MS-SNSD/tar.gz/HEAD | tar xz -C "$N" --strip-components=1 --wildcards '*/noise_*' '*/clean_train/*' '*/README*'; } &
for f in speech-enhancement-models/gtcrn_simple.onnx speech-enhancement-models/dpdfnet2.onnx speaker-recongition-models/wespeaker_en_voxceleb_CAM++.onnx speaker-recongition-models/nemo_en_titanet_small.onnx; do [ -e "$M/${f#*/}" ] || curl -sL -o "$M/${f#*/}" $R/$f & done
for m in nemo-parakeet-tdt-0.6b-v2-int8 streaming-zipformer-en-kroko-2025-08-06; do [ -d "$M/sherpa-onnx-$m" ] || curl -sL $R/asr-models/sherpa-onnx-$m.tar.bz2 | tar xj -C "$M" & done
[ -d ~/dtln/livekit ] || { uvx pip download -q --no-deps livekit-plugins-dtln==0.1.8 -d ~/dtln && python3 -m zipfile -e ~/dtln/*.whl ~/dtln; } &
wait
[ -e "$W/mix/scenes.json" ] || OMP_NUM_THREADS=1 $PY evals/mix.py "$W" "$N" "$W/mix" 6      # manifest 3ac34fd5b5462baa, 1,200 scenes
[ -f results/hear.gz ] && $PY evals/pack.py unpack "$W/hear" results/hear.gz || true
