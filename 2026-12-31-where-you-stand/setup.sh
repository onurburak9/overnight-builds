#!/bin/sh
# Rebuild the data from USGS files and run the experiments (blind tests by readers and the blur check aside), then serve the page at http://localhost:8123
set -e
cd "$(dirname "$0")"; W=${1:-/tmp/gis}; mkdir -p "$W/gnis" "$W/quads"
python3 -m venv /tmp/v; /tmp/v/bin/pip -q install -r requirements.txt
[ -f "$W/gnis.zip" ] || curl -s -o "$W/gnis.zip" https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/DomesticNames/DomesticNames_CA_Text.zip
unzip -qo "$W/gnis.zip" -d "$W/gnis"
npm i --no-save pngjs puppeteer@23
/tmp/v/bin/python tools/build_land.py
/tmp/v/bin/python -W ignore tools/build_marks.py "$W"
/tmp/v/bin/python tools/tidy_water.py
rm -f results/seeds/*.json; mkdir -p results/seeds
AREAS=$(cd tools && python3 -c "from areas import AREAS; print(*[a[0] for a in AREAS])")
each() { echo "$AREAS" | tr ' ' '\n' | xargs -P "$(nproc)" -I{} "$@"; }
each node tools/build_rounds.js {}
each node tools/alike.js {}
node tools/join_rounds.js
for s in 0 1 2 3 4 5; do for a in $AREAS; do echo "$a $s"; done; done | xargs -P "$(nproc)" -L1 node tools/build_walks.js
node tools/join_walks.js
for a in $AREAS; do node tools/clue_worth.js "$a"; done > "$W/clues.jsonl" && python3 tools/clue_sum.py "$W/clues.jsonl" > results/clue_worth.json
python3 -m http.server 8123
