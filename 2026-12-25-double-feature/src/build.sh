#!/bin/sh
# Puts the page, its films and the subway timetable together in out/. With no argument it uses the made-up sample week.
# Your own listing, in the same shape as the sample: sh src/build.sh data/screenings.json
set -e
cd "$(dirname "$0")/.." && mkdir -p out
[ -n "$1" ] || python3 src/sample.py
python3 src/pack.py "${1:-data/sample.json}"
cp timetable/*.json src/index.html src/app.js src/engine.js src/paste.js src/week.js src/ask.js out/
