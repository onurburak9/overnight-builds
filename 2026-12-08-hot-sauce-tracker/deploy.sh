#!/usr/bin/env bash
# Put the tracker on the droplet, (re)start it under pm2 and check it answers.
#
#   ./deploy.sh
#
# Layout on the droplet (DEPLOY.md has the why):
#   ~/hotsauce/app/    index.html + server.py + atlas.html (the Heat Atlas, from
#                      ../2026-12-12-heat-atlas/index.html), replaced on every deploy (rsync --delete)
#   ~/hotsauce/.env    HOTSAUCE_USER / HOTSAUCE_PASSWORD, written once by hand, never touched here
#   ~/hotsauce/data/   hot-sauce.json + backups/, never touched here
#
# It never touches nginx, certbot or any other pm2 app.
# Settings (environment): HOTSAUCE_HOST (default oby@159.223.27.87), HOTSAUCE_DIR (hotsauce),
# HOTSAUCE_APP (pm2 name, hotsauce), HOTSAUCE_PORT (8200).
set -euo pipefail

HOST="${HOTSAUCE_HOST:-oby@159.223.27.87}"
DIR="${HOTSAUCE_DIR:-hotsauce}"
APP="${HOTSAUCE_APP:-hotsauce}"
PORT="${HOTSAUCE_PORT:-8200}"

cd "$(dirname "$0")"
SSH=(ssh -o BatchMode=yes -o ConnectTimeout=15 "$HOST")
say() { printf '\n== %s\n' "$*"; }

say "1/4 check ~/$DIR/.env on $HOST"
if ! "${SSH[@]}" "test -s ~/$DIR/.env"; then
  echo "~/$DIR/.env is missing on the droplet. Write it first (DEPLOY.md, step 2)." >&2
  exit 1
fi
"${SSH[@]}" "mkdir -p ~/$DIR/app ~/$DIR/data && chmod 700 ~/$DIR ~/$DIR/data && chmod 600 ~/$DIR/.env"

say "2/4 code -> $HOST:~/$DIR/app"
stage="$(mktemp -d)"; trap 'rm -rf "$stage"' EXIT
cp index.html server.py "$stage/"
cp ../2026-12-12-heat-atlas/index.html "$stage/atlas.html"
rsync -az --delete "$stage/" "$HOST:$DIR/app/"

say "3/4 pm2 app $APP on 127.0.0.1:$PORT"
"${SSH[@]}" bash -s -- "$DIR" "$APP" "$PORT" <<'REMOTE'
set -euo pipefail
dir=$1 app=$2 port=$3
if pm2 describe "$app" >/dev/null 2>&1; then
  pm2 restart "$app" >/dev/null
else
  pm2 start /usr/bin/python3 --name "$app" --cwd "$HOME/$dir/app" --interpreter none -- \
    -I -u server.py --port "$port" --env "$HOME/$dir/.env" --data-dir "$HOME/$dir/data" >/dev/null
fi
pm2 save >/dev/null
REMOTE

say "4/4 check"
for _ in $(seq 1 20); do
  if "${SSH[@]}" "curl -fsS http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1; then
    code="$("${SSH[@]}" "curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:$PORT/")"
    if [ "$code" = 401 ]; then
      atlas="$("${SSH[@]}" "curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:$PORT/atlas")"
      if [ "$atlas" != 401 ]; then
        echo "unexpected status from /atlas: $atlas" >&2
        exit 1
      fi
      echo "up: /healthz ok, / and /atlas ask for a login (401)"
      exit 0
    fi
    echo "unexpected status from /: $code" >&2
    exit 1
  fi
  sleep 1
done
echo "the app didn't answer on port $PORT; last log lines:" >&2
"${SSH[@]}" "pm2 logs $APP --lines 20 --nostream" >&2 || true
exit 1
