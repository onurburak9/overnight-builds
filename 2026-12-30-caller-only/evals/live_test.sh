#!/bin/sh
# Real sessions on the test calls, in real time: 27 calls at once, about 9 minutes. usage: live_test.sh MIX HEAR OUT_DIR KIND TO
PY=${PY:-$HOME/n/v/bin/python}; mkdir -p "$3"
for f in $(seq 0 27 $(($5 - 1))); do for io in out in; do
  $PY evals/whole.py "$1" "$2" test $4 $f $((f + 27)) $io on "$3/$4-$io-on-$f.json" greet=1,back=1.0
  $PY evals/whole.py "$1" "$2" test $4 $f $((f + 27)) $io off "$3/$4-$io-off-$f.json" off
done; done
