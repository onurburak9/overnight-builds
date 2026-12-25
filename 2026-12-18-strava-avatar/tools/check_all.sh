#!/bin/sh
# Runs the unit tests and every headless page check. Usage: sh tools/check_all.sh
# Needs: node 22; puppeteer@23 installed in $SHOT (default /tmp/shot), where the .cjs checks are copied.
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd); SHOT=${SHOT:-/tmp/shot}
cd "$ROOT" && node --test test/*.test.mjs 2>&1 | grep -E '^# (pass|fail)'
CAL=1 node tools/backtest_route.mjs | tail -2
node tools/ask_eval.mjs test/ask_dev.json test/ask_heldout.json test/ask_blind.json test/ask_blind2.json test/ask_blind3.json test/ask_review.json test/ask_blind4.json test/ask_blind5.json test/ask_blind6.json
node tools/ask_voice_score.mjs test/ask_voice_base_en.json && node tools/ask_voice_score.mjs test/ask_voice_b6_base_en.json && node tools/ask_voice_score.mjs test/ask_voice_b6_lessac_base_en.json && node tools/ask_voice_score.mjs test/ask_voice_lessac_base_en.json
mkdir -p "$SHOT" && cp "$ROOT"/tools/*.cjs "$SHOT"/ && cd "$SHOT"
[ -d node_modules/puppeteer ] || npm i -q puppeteer@23 >/dev/null 2>&1
for t in shot interact route fade mix nh kb save save-stub recap ask kbask whatif askphone; do
  printf '%s: ' "$t"; node "$t.cjs" "$ROOT" 2>&1 | grep -v -e agent-proxy -e google.com -e README | tr '\n' ' ' | cut -c1-220; echo
done
