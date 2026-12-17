#!/bin/sh
# v10 (Dec 15 3:40 AM): the EXACT CLI default (resegment, --noise auto, v6 weights, edge check) on freshly rendered streams.
# usage: tools/cli_bench.sh ID SCRIPTS_JSON  (writes /tmp/b10/ID/: stream.wav truth.json, out/clips/clips.json)
set -e
ID=$1; SJ=$2; D=/tmp/b10/$ID
PY=/tmp/cf/bin/python
[ -f $D/stream.wav ] || $PY -m clipfactory.gen_stream $SJ $ID $D
K=$($PY -c "import json;print(len(json.load(open('$D/truth.json'))['highlights']))")
$PY -m clipfactory run $D/stream.wav --out $D/out -k $K > $D/run.log 2>&1
echo "$ID done"
