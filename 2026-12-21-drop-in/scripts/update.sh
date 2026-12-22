#!/usr/bin/env bash
# Refresh with the newest games. Models stay as fitted on past seasons, so old picks never change.
set -euo pipefail
cd "$(dirname "$0")/.."; D=/tmp/data; mkdir -p $D
B=https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_nba_pbp
for y in 2022 2023 2024 2025 2026; do [ -s $D/pbp_$y.parquet ] || curl -fsSL -o $D/pbp_$y.parquet $B/play_by_play_$y.parquet; done
curl -fsSL -o $D/new.parquet $B/play_by_play_2027.parquet
python3 -c "import pandas as pd;d=pd.read_parquet('$D/new.parquet',columns=['game_date']);print('games through',d.game_date.max())"
mv $D/new.parquet $D/pbp_2027.parquet
curl -fsSL -o $D/team_box_2027.parquet ${B/espn_nba_pbp/espn_nba_team_boxscores}/team_box_2027.parquet
python3 scripts/build.py; python3 scripts/evaluate.py >/dev/null
# these don't depend on each other, apart from the order inside each line
python3 scripts/export.py & A=$!
(set -e; python3 scripts/still_a_game.py >/dev/null; python3 scripts/teams.py >/dev/null) & B=$!
(set -e; python3 scripts/rule.py >/dev/null; python3 scripts/watcher_replay.py >/dev/null; python3 scripts/earlier.py >/dev/null) & C=$!
for p in $A $B $C; do wait $p; done
python3 scripts/ring_replay.py >/dev/null
python3 -m pytest -q tests & A=$!
(set -e; for t in tests/*.test.js; do node $t; done) & B=$!
wait $A; wait $B
