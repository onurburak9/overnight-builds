#!/usr/bin/env python3
"""Serve the hot sauce tracker and keep its data in one JSON file on the server.

    python3 server.py --port 8200 --env ../.env --data-dir ../data

Routes (everything else is 404, so .env and data/ can never be fetched):
    GET  /, /index.html  the page (auth)
    GET  /atlas          the Heat Atlas page, when atlas.html sits next to server.py (auth)
    GET  /healthz        "ok" (no auth, for the deploy check)
    GET  /api/data       the JSON, or null before the first save (auth)
    PUT  /api/data       replace the JSON (auth); needs If-Match with the version from the last
                         GET or PUT, answers 412 with the current version if another device saved
                         first

The version travels in the X-Data-Version header rather than ETag, because nginx can weaken
or drop ETags when it compresses a response.

Credentials come from the .env file (HOTSAUCE_USER, HOTSAUCE_PASSWORD). The server refuses to
start without them. Standard library only, so it runs on the droplet's system Python.
"""
import argparse
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MAX_BODY = 900_000          # below nginx's default 1 MB client_max_body_size
KEEP_BACKUPS = 60           # one per day that had a save
EMPTY = "empty"             # version of a store that has never been saved


def load_env(path: Path) -> dict:
    env = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        env[k.strip()] = v
    return env


def version_of(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()[:20]


def valid_shape(d) -> bool:
    return (isinstance(d, dict)
            and isinstance(d.get("recipes", []), list)
            and isinstance(d.get("batches", []), list)
            and ("recipes" in d or "batches" in d))


class Store:
    def __init__(self, data_dir: Path):
        self.dir = data_dir
        self.file = data_dir / "hot-sauce.json"
        self.backups = data_dir / "backups"
        self.lock = threading.Lock()
        self.backups.mkdir(parents=True, exist_ok=True)

    def read(self):
        """(raw bytes or None, version)"""
        try:
            raw = self.file.read_bytes()
        except FileNotFoundError:
            return None, EMPTY
        return raw, version_of(raw)

    def write(self, raw: bytes, if_match: str):
        """Returns (ok, version). ok is False when if_match is stale; version is then the current one."""
        with self.lock:
            _, current = self.read()
            if if_match != current:
                return False, current
            self._backup()
            fd, tmp = tempfile.mkstemp(dir=self.dir, prefix=".hot-sauce.", suffix=".tmp")
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(raw)
                    f.flush()
                    os.fsync(f.fileno())
                os.chmod(tmp, 0o600)
                os.replace(tmp, self.file)
            except BaseException:
                Path(tmp).unlink(missing_ok=True)
                raise
            return True, version_of(raw)

    def _backup(self):
        """Before the first save of each day, keep a copy of what was there."""
        if not self.file.exists():
            return
        target = self.backups / f"hot-sauce-{dt.date.today().isoformat()}.json"
        if not target.exists():
            shutil.copy2(self.file, target)
            os.chmod(target, 0o600)
            for old in sorted(self.backups.glob("hot-sauce-*.json"))[:-KEEP_BACKUPS]:
                old.unlink(missing_ok=True)


def make_handler(page: Path, store: Store, user: str, password: str, atlas: Path = None):
    expected = base64.b64encode(f"{user}:{password}".encode()).decode()

    class Handler(BaseHTTPRequestHandler):
        server_version = "hotsauce"
        sys_version = ""

        def log_message(self, fmt, *args):
            sys.stderr.write("%s %s\n" % (self.headers.get("X-Real-IP") or self.client_address[0], fmt % args))

        def send(self, code, body=b"", ctype="text/plain; charset=utf-8", headers=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def authed(self) -> bool:
            h = self.headers.get("Authorization", "")
            if h.startswith("Basic ") and hmac.compare_digest(h[6:].strip().encode(), expected.encode()):
                return True
            if h:
                time.sleep(1)  # slow down password guessing
            self.send(HTTPStatus.UNAUTHORIZED, b"Login required\n",
                      headers={"WWW-Authenticate": 'Basic realm="Hot sauce tracker", charset="UTF-8"'})
            return False

        def path_only(self):
            return self.path.split("?", 1)[0]

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            p = self.path_only()
            if p == "/healthz":
                return self.send(HTTPStatus.OK, b"ok\n")
            has_atlas = atlas is not None and atlas.is_file()
            if p == "/atlas/" and has_atlas:
                return self.send(HTTPStatus.MOVED_PERMANENTLY, b"", headers={"Location": "/atlas"})
            if p not in ("/", "/index.html", "/api/data") and not (p == "/atlas" and has_atlas):
                return self.send(HTTPStatus.NOT_FOUND, b"Not found\n")
            if not self.authed():
                return
            if p == "/api/data":
                raw, ver = store.read()
                return self.send(HTTPStatus.OK, raw if raw is not None else b"null",
                                 "application/json; charset=utf-8",
                                 {"X-Data-Version": ver, "Cache-Control": "no-store"})
            self.send(HTTPStatus.OK, (atlas if p == "/atlas" else page).read_bytes(), "text/html; charset=utf-8",
                      {"Cache-Control": "no-cache"})

        def do_PUT(self):
            if self.path_only() != "/api/data":
                return self.send(HTTPStatus.NOT_FOUND, b"Not found\n")
            if not self.authed():
                return
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                return self.send(HTTPStatus.LENGTH_REQUIRED, b"Content-Length required\n")
            if length > MAX_BODY:
                return self.send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, b"Too large\n")
            if_match = self.headers.get("If-Match", "").strip().removeprefix("W/").strip('"')
            if not if_match:
                return self.send(HTTPStatus.PRECONDITION_REQUIRED, b"If-Match required\n")
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw)
            except (ValueError, UnicodeDecodeError):
                return self.send(HTTPStatus.BAD_REQUEST, b"Not JSON\n")
            if not valid_shape(data):
                return self.send(HTTPStatus.BAD_REQUEST, b"Needs a recipes or batches list\n")
            raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()
            ok, ver = store.write(raw, if_match)
            body = json.dumps({"version": ver}).encode()
            self.send(HTTPStatus.OK if ok else HTTPStatus.PRECONDITION_FAILED, body,
                      "application/json; charset=utf-8",
                      {"X-Data-Version": ver, "Cache-Control": "no-store"})

        def do_POST(self):
            self.send(HTTPStatus.METHOD_NOT_ALLOWED, b"Method not allowed\n")

        do_DELETE = do_PATCH = do_POST

    return Handler


def main():
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8200)
    ap.add_argument("--env", type=Path, default=here.parent / ".env")
    ap.add_argument("--data-dir", type=Path, default=here.parent / "data")
    ap.add_argument("--page", type=Path, default=here / "index.html")
    ap.add_argument("--atlas", type=Path, default=here / "atlas.html",
                    help="Heat Atlas page served at /atlas; /atlas is 404 when the file is missing")
    a = ap.parse_args()

    if not a.env.is_file():
        sys.exit(f"missing {a.env}: create it with HOTSAUCE_USER and HOTSAUCE_PASSWORD (see DEPLOY.md)")
    env = load_env(a.env)
    user, password = env.get("HOTSAUCE_USER", ""), env.get("HOTSAUCE_PASSWORD", "")
    if not user or len(password) < 12:
        sys.exit(f"{a.env} needs HOTSAUCE_USER and a HOTSAUCE_PASSWORD of at least 12 characters")
    if not a.page.is_file():
        sys.exit(f"missing page {a.page}")

    store = Store(a.data_dir)
    httpd = ThreadingHTTPServer((a.host, a.port), make_handler(a.page, store, user, password, a.atlas))
    print(f"hot sauce tracker on http://{a.host}:{a.port} (data in {store.file})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
