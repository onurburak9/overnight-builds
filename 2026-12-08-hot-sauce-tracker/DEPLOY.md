# Deploying to hotsauce.onurburak.com

The tracker runs on the `onurburak.com` droplet as a small Python server (`server.py`, standard
library only) under pm2. nginx sits in front of it with a Let's Encrypt certificate. The server
serves the page and keeps the data in one JSON file on the droplet, so every device you log in
from sees the same recipes and batches. The droplet itself is described in `personal/hosting.md`
on the laptop.

| | |
|---|---|
| URL | https://hotsauce.onurburak.com and https://hotsauce.maite.dev (same app, data and login) |
| pm2 app | `hotsauce`, `/usr/bin/python3 -I -u server.py` on `127.0.0.1:8200` |
| Code | `~/hotsauce/app/` (`index.html`, `server.py`, and `atlas.html` copied from `../2026-12-12-heat-atlas/index.html`), replaced by every deploy |
| Heat Atlas | `/atlas` on both domains, behind the same login. It reads the recipes from `/api/data` (read-only), so there is nothing to paste |
| Login | `~/hotsauce/.env`, mode 600, written once on the droplet |
| Data | `~/hotsauce/data/hot-sauce.json`, mode 600 |
| Backups | `~/hotsauce/data/backups/hot-sauce-YYYY-MM-DD.json`: a copy of the previous file before the first save of each day, last 60 kept. DigitalOcean's weekly disk image covers the rest. |

The code lives in `app/`, with `.env` and `data/` beside it, so `rsync --delete` on a deploy can
never remove the data or the login.

## How the page decides where to save

When `index.html` is served over http(s) and `GET api/data` answers, the page saves to the
server: one save at a time, each one 300 ms after the last change. Each save sends the version it
was based on (`If-Match`). If another device saved in between, the server answers 412 and the page
offers **Load the latest** or **Keep this browser's version**. When a tab comes back into view
the page fetches the latest, so a phone and a laptop stay in step. Opened as a file
(`file://`), it falls back to the local JSON file mode.

## First deploy

1. **DNS** (Claude can do this): an A record `hotsauce` → `159.223.27.87`, then wait until
   `dig +short hotsauce.onurburak.com` prints the IP.

2. **Login** (you, on the droplet). Run this in your own terminal, not through Claude, so the
   password stays out of the chat:
   ```
   ssh oby@159.223.27.87
   mkdir -p ~/hotsauce && chmod 700 ~/hotsauce && cd ~/hotsauce
   umask 077
   printf 'HOTSAUCE_USER=onur\nHOTSAUCE_PASSWORD=%s\n' "$(openssl rand -base64 24 | tr -d '/+=')" > .env
   cat .env      # save the password in your password manager, then clear the screen
   ```
   The server refuses to start without both values, or with a password under 12 characters.

3. **App** (Claude can do this): `./deploy.sh` from this folder. It checks that `.env` exists,
   copies the code, starts or restarts the pm2 app, runs `pm2 save` and checks that `/healthz`
   answers and `/` asks for a login.

4. **nginx** (you, with sudo). Create `/etc/nginx/sites-available/hotsauce` with:
   ```
   server {
       server_name hotsauce.onurburak.com;
       location / {
           proxy_pass http://127.0.0.1:8200;
           proxy_http_version 1.1;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
       }
       listen 80;
   }
   ```
   then:
   ```
   sudo ln -s /etc/nginx/sites-available/hotsauce /etc/nginx/sites-enabled/hotsauce
   sudo nginx -t && sudo systemctl reload nginx
   ```

5. **Certificate** (you): `sudo certbot --nginx -d hotsauce.onurburak.com`. Certbot adds the HTTPS
   block and the redirect from http, and renews the certificate on its own. Don't log in on
   the site until this is done: Basic auth over plain http sends the password in the clear.

6. **Check** (Claude can do this): https://hotsauce.onurburak.com answers 401 without a login and
   200 with one, and onurburak.com, footy and campbuddy still answer.

7. **Move your data over:** open the site, log in, click **Import JSON** and pick your
   `hot-sauce.json` from the laptop. That replaces the starter recipe on the server.

## Another domain (e.g. hotsauce.maite.dev)

Every domain points at the same app, data and login.

1. **DNS** (you): an A record for the name → `159.223.27.87`. For `*.maite.dev` that's the
   Cloudflare dashboard, with Proxy status **DNS only** (grey cloud); see `personal/hosting.md`.
2. **nginx and certificate** (you, one command on the droplet):
   ```
   sudo bash ~/hotsauce/add-domain.sh hotsauce.maite.dev
   ```
   `add-domain.sh` (copied to `~/hotsauce/`; it lives next to this file) checks the name resolves
   to the droplet, writes `/etc/nginx/sites-available/hotsauce-maite-dev`, links it, runs
   `nginx -t` (and removes the link again if that fails), reloads nginx, runs certbot with the
   http → https redirect and checks the site asks for a login.

Your browser asks for the login once per domain, and keeps its own working copy per domain; the
server copy is the same.

## Later deploys

`./deploy.sh`. It only replaces `~/hotsauce/app/` and restarts the `hotsauce` pm2 app.

## Changing the password

Edit `~/hotsauce/.env` on the droplet, then `pm2 restart hotsauce`. Browsers will ask for the new
one.

## API

| Request | Answer |
|---|---|
| `GET /healthz` | `ok`, no login |
| `GET /api/data` | the JSON (or `null` before the first save), version in `X-Data-Version` |
| `PUT /api/data` with `If-Match: "<version>"` | 200 and the new version; 412 and the current version if it moved; 428 without `If-Match`; 400 if it isn't JSON with a `recipes` or `batches` list; 413 over 900 KB |
| any other path | 404 |
| `POST`, `DELETE`, `PATCH` | 405 |

A wrong password gets its 401 after a one-second pause, to slow down guessing.
