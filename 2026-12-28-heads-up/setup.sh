#!/bin/sh
# Data, models and exports from nothing. Needs python3, node and about 5 GB in /tmp.
set -e
cd "$(dirname "$0")"; mkdir -p results
python3 -m venv /tmp/v && /tmp/v/bin/pip -q install -r requirements.txt
python3 model/fetch.py
for s in data prepare train check choose export readable readable_checks readers_export shape forward forward_free payoff teams teams_export thumb thumb_checks held held_players runup; do echo "== $s"; /tmp/v/bin/python model/$s.py > results/$s.txt; tail -3 results/$s.txt; done
/tmp/v/bin/python -m pytest -q tests
