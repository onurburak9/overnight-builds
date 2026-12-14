#!/usr/bin/env bash
# Runs every profile. Venvs: PC=/tmp/pc (pipecat-ai==1.18.0), LK=/tmp/lk (livekit-agents==1.9.2).
# OUT=dir (default results) gets one JSON per profile. SCALE=0.5 halves every fake delay.
set -euo pipefail
cd "$(dirname "$0")"
RUNS=${RUNS:-20}
OUT=${OUT:-results}
SCALE=${SCALE:-1.0}
PC=${PC:-/tmp/pc/bin/python}
LK=${LK:-/tmp/lk/bin/python}
mkdir -p "$OUT"
for m in sentence stream; do python3 baseline_asyncio.py --mode $m --runs "$RUNS" --scale "$SCALE" --out "$OUT/baseline_$m.json"; done
for p in defaults token token_10ms; do "$PC" harness_pipecat.py --profile $p --runs "$RUNS" --scale "$SCALE" --out "$OUT/pipecat_$p.json"; done
"$PC" harness_pipecat.py --profile defaults --chunks 1 --runs "$RUNS" --scale "$SCALE" --out "$OUT/pipecat_defaults_10ms.json"
for p in defaults matched matched_short stream; do "$LK" harness_livekit.py --profile $p --runs "$RUNS" --scale "$SCALE" --out "$OUT/livekit_$p.json" 2>/dev/null; done
