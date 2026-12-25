#!/usr/bin/env python3
"""omp's stream rules (TTSR) adapted to Claude Code as a PreToolUse hook. Stdlib only.

omp keeps a rule dormant until a regex matches the model's output, then aborts the stream,
injects the rule and retries. Claude Code hooks cannot cut a stream, but a PreToolUse hook sees
every Write/Edit before it lands: if the new text matches a rule's regex, the hook blocks the call
(exit code 2) and its stderr, the rule, goes back to the model, which then retries. Rules cost no
context until they fire.

rules.json: [{"name": "...", "pattern": "regex", "rule": "text shown to the model",
              "tools": ["Write", "Edit", "MultiEdit", "mcp__hashline__hl_edit"],   (optional)
              "paths": "regex on file_path"}]                                         (optional)
Settings (.claude/settings.json):
  {"hooks": {"PreToolUse": [{"matcher": "Write|Edit|MultiEdit|mcp__hashline__hl_edit",
     "hooks": [{"type": "command", "command": "python3 /ABS/stream_rules.py /ABS/rules.json"}]}]}}
"""
from __future__ import annotations

import json
from collections import Counter
import re
import sys

DEFAULT_TOOLS = ("Write", "Edit", "MultiEdit", "mcp__hashline__hl_edit")
_HEADER = re.compile(r"^\[(.+)#[0-9a-fA-F]{4}\]\s*$")


def _s(x) -> str:
    return x if isinstance(x, str) else ""


def _added(new: str, old: str) -> str:
    """Lines of `new` that are not already in `old` (context copied from old_string is not new)."""
    left = Counter(old.splitlines())  # a multiset: a new copy of an old line still counts as new
    out = []
    for l in new.splitlines():
        if left[l] > 0:
            left[l] -= 1
        else:
            out.append(l)
    return "\n".join(out)


def new_texts(tool: str, inp) -> list[tuple[str, str]]:
    """[(file path or '', the text this call would add to it)], one entry per file."""
    if not isinstance(inp, dict):
        return []
    if tool == "Write":
        return [(_s(inp.get("file_path")), _s(inp.get("content")))]
    if tool == "Edit":
        return [(_s(inp.get("file_path")), _added(_s(inp.get("new_string")), _s(inp.get("old_string"))))]
    if tool == "MultiEdit":
        edits = inp.get("edits") if isinstance(inp.get("edits"), list) else []
        body = "\n".join(_added(_s(e.get("new_string")), _s(e.get("old_string")))
                         for e in edits if isinstance(e, dict))
        return [(_s(inp.get("file_path")), body)]
    if tool.endswith("__hl_edit"):
        out: list[tuple[str, list[str]]] = []
        for line in _s(inp.get("patch")).splitlines():
            m = _HEADER.match(line)
            if m:
                out.append((m.group(1), []))
            elif line.startswith("+") and out:
                out[-1][1].append(line[1:])
        return [(p, "\n".join(b)) for p, b in out]  # each file checked with its own body
    return []


def _tool_ok(tool: str, r: dict) -> bool:
    tools = r.get("tools", DEFAULT_TOOLS)
    if tool in tools:
        return True
    # any MCP server name: mcp__<server>__hl_edit counts when a rule lists any *__hl_edit
    return tool.endswith("__hl_edit") and any(t.endswith("__hl_edit") for t in tools)


def check(event: dict, rules: list[dict]) -> list[dict]:
    tool = _s(event.get("tool_name"))
    fired = []
    for r in rules:
        if not _tool_ok(tool, r):
            continue
        for path, text in new_texts(tool, event.get("tool_input")):
            if r.get("paths") and not re.search(r["paths"], path):
                continue
            if re.search(r["pattern"], text, re.M):
                fired.append(r)
                break
    return fired


def load_rules(path: str) -> list[dict]:
    """Raise ValueError with a readable message on any broken rule (checked up front)."""
    with open(path, encoding="utf-8") as f:
        rules = json.load(f)
    if not isinstance(rules, list):
        raise ValueError("rules file must hold a JSON list")
    for i, r in enumerate(rules):
        if not isinstance(r, dict) or not all(isinstance(r.get(k), str) for k in ("name", "pattern", "rule")):
            raise ValueError(f"rule {i}: needs string name, pattern and rule")
        re.compile(r["pattern"])
        if r.get("paths") is not None:
            if not isinstance(r["paths"], str):
                raise ValueError(f"rule {i}: paths must be a regex string")
            re.compile(r["paths"])
        if "tools" in r and not (isinstance(r["tools"], list) and all(isinstance(t, str) for t in r["tools"])):
            raise ValueError(f"rule {i}: tools must be a list of tool names")
    return rules


def main() -> int:
    # Fail loudly, not open: a broken rules file blocks with exit 2 and says why, so the
    # rules never switch off silently (review 8, M4). Exit 1 would be a non-blocking error.
    try:
        rules = load_rules(sys.argv[1])
    except (IndexError, OSError, ValueError, TypeError, re.error) as e:
        sys.stderr.write(f"stream_rules: the project's rules file is unusable ({e}). Stop and tell the "
                         "user; do not edit the rules file or the hook settings yourself.\n")
        return 2
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0  # never block on a hook input we cannot read
    if not isinstance(event, dict):
        return 0
    fired = check(event, rules)
    if not fired:
        return 0
    sys.stderr.write("Blocked by project rule(s); fix and try again:\n" +
                     "\n".join(f"- {r['name']}: {r['rule']}" for r in fired) + "\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
