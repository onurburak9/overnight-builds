#!/bin/sh
# Every check, side by side. Needs the page served on 8123. Usage: sh tests/all.sh [python]
cd "$(dirname "$0")/.."; D=$(mktemp -d); PY=${1:-python3}
for t in play walk plan trail phone twin edges2 edges keys nav walk_time drill_check; do (node tests/$t.js >"$D/$t" 2>&1; echo $? >"$D/$t.code")& 
case $t in phone|edges2) wait;; esac; done
("$PY" -m pytest -q tests/test_parity.py >"$D/parity" 2>&1; echo $? >"$D/parity.code")&
wait; bad=0
for f in "$D"/*.code; do n=$(basename "$f" .code); echo "$n: $(grep -v '^ *$' "$D/$n" | tail -1)"; [ "$(cat "$f")" = 0 ] || { bad=1; grep FAIL "$D/$n"; }; done; exit $bad
