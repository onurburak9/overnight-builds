#!/usr/bin/env python3
"""Stdio MCP server exposing hashline edits to Claude Code. Stdlib only.

Tools:
  hl_read(path, start?, end?)  -> `[path#TAG]` header + `N:line` rows
  hl_edit(patch)               -> applies a hashline patch; refuses stale tags

Env:
  HASHLINE_MODE = strict | rebase   (default rebase)
  HASHLINE_ROOT = directory edits are confined to (default: the server's cwd)

Add to a project's .mcp.json:
  {"mcpServers": {"hashline": {"command": "python3", "args": ["/abs/path/hashline_mcp.py"]}}}
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hashline as hl  # noqa: E402

PROTOCOL = "2025-06-18"
FORMAT_DOC = (open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "FORMAT.md")).read()
              if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "FORMAT.md"))
              else hl.__doc__)

TOOLS = [
    {
        "name": "hl_read",
        "description": "Read a text file as `[PATH#TAG]` plus numbered `N:line` rows. Use the tag and "
                       "line numbers with hl_edit. Optional start/end (1-based, inclusive) for a window.",
        "inputSchema": {"type": "object", "properties": {
            "path": {"type": "string"}, "start": {"type": "integer"}, "end": {"type": "integer"}},
            "required": ["path"]},
    },
    {
        "name": "hl_edit",
        "description": "Edit files by line number instead of retyping old text.\n\n" + FORMAT_DOC,
        "inputSchema": {"type": "object", "properties": {"patch": {"type": "string"}},
                        "required": ["patch"]},
    },
]


class Server:
    def __init__(self, root: str | None = None, mode: str | None = None):
        self.root = Path(root or os.environ.get("HASHLINE_ROOT") or os.getcwd()).resolve()
        self.store = hl.Store(mode or os.environ.get("HASHLINE_MODE", "rebase"),
                              key=lambda p: str(self._path(p)))

    def _path(self, p: str) -> Path:
        full = (self.root / p).resolve()
        if full != self.root and self.root not in full.parents:
            raise hl.HashlineError(f"{p} is outside {self.root}")
        return full

    def _get(self, p: str) -> str:
        with open(self._path(p), encoding="utf-8", newline="") as f:  # keep CRLF as is
            return f.read()

    def _put(self, p: str, text: str) -> None:
        # temp file + rename: a reader never sees a half-written file (review 8, L1)
        full = self._path(p)
        st = os.stat(full)
        if not os.access(full, os.W_OK):
            raise PermissionError(f"{p} is read-only")
        if st.st_nlink > 1:  # a hard link: a rename would split it, so write in place
            with open(full, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            return
        tmp = full.with_name(f".{full.name}.hl-tmp-{os.getpid()}")
        try:
            with open(tmp, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            try:
                os.chmod(tmp, st.st_mode & 0o7777)
            except OSError:
                pass
            os.replace(tmp, full)
        finally:
            if tmp.exists():
                tmp.unlink()

    def call(self, name: str, args) -> dict:
        try:
            if not isinstance(args, dict):
                raise TypeError("arguments must be an object")
            if name == "hl_read":
                path = args.get("path")
                if not isinstance(path, str):
                    raise TypeError("path must be a string")
                start, end = args.get("start", 1), args.get("end")
                if not isinstance(start, int) or (end is not None and not isinstance(end, int)):
                    raise TypeError("start and end must be integers")
                text = self.store.read(path, self._get(path), start, end)
            elif name == "hl_edit":
                patch = args.get("patch")
                if not isinstance(patch, str):
                    raise TypeError("patch must be a string")
                res = self.store.edit(patch, self._get, self._put)
                note = ("keep using the tag and line numbers from your last hl_read for further edits, "
                        "or hl_read again" if self.store.mode == "rebase"
                        else "hl_read again before the next edit: line numbers may have moved")
                text = "\n".join(
                    f"edited {r['path']} ({r['ops']} ops{', rebased onto newer file' if r['rebased'] else ''})"
                    for r in res) + "\n" + note
            else:
                return {"content": [{"type": "text", "text": f"unknown tool {name}"}], "isError": True}
            return {"content": [{"type": "text", "text": text}]}
        except Exception as e:  # never let one bad call kill the server
            kind = getattr(e, "kind", type(e).__name__)
            return {"content": [{"type": "text", "text": f"{kind}: {e}"}], "isError": True}

    def handle(self, msg) -> dict | None:
        if not isinstance(msg, dict):
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}
        mid, method = msg.get("id"), msg.get("method")
        if method == "initialize":
            ip = msg.get("params") if isinstance(msg.get("params"), dict) else {}
            result = {"protocolVersion": ip.get("protocolVersion", PROTOCOL),
                      "capabilities": {"tools": {}},
                      "serverInfo": {"name": "hashline", "version": "0.1.0"}}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            p = msg.get("params") if isinstance(msg.get("params"), dict) else {}
            a = p.get("arguments")
            result = self.call(p.get("name", ""), {} if a is None else a)
        elif method == "ping":
            result = {}
        elif mid is None:
            return None  # notification (e.g. notifications/initialized)
        else:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"no method {method}"}}
        return None if mid is None else {"jsonrpc": "2.0", "id": mid, "result": result}


def main() -> None:
    srv = Server()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            out = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            try:
                out = srv.handle(msg)
            except Exception as e:  # one bad message must not end the session (review 8, M1)
                mid = msg.get("id") if isinstance(msg, dict) else None
                out = {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": f"internal error: {e}"}}
        if out is not None:
            sys.stdout.write(json.dumps(out) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
