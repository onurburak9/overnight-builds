#!/usr/bin/env python3
"""Command-line driver for the hashline MCP server, for agents without MCP: each call sends one
tools/call to a fresh server process and keeps the session's snapshots in .hl_state.json, so
rebase works across calls as it would inside one MCP session.

  python3 hl_cli.py read PATH [START END]
  python3 hl_cli.py edit PATCHFILE          (the patch text is read from PATCHFILE)
Env: HASHLINE_MODE=strict|rebase, HASHLINE_ROOT=dir (default cwd)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hashline_mcp as M  # noqa: E402

state = os.path.join(os.environ.get("HASHLINE_ROOT") or os.getcwd(), ".hl_state.json")
root = os.environ.get("HASHLINE_ROOT") or os.getcwd()
mode_file = os.path.join(root, ".hl_mode")
mode = os.environ.get("HASHLINE_MODE") or (open(mode_file).read().strip() if os.path.exists(mode_file) else "rebase")
srv = M.Server(root=root, mode=mode)
if os.path.exists(state):
    srv.store.snaps = {tuple(k.split("\0", 1)): v for k, v in json.load(open(state)).items()}
# Test-harness hook for the live "teammate" check, off unless HL_INJECT_FILE names a JSON list of
# changes another writer makes just before the Nth edit call (failed calls count too):
#   [{"before_edit": N, "path": P, "old": A, "new": B}, ...]
# or {"after_ok_edits": K, ...}: fires before the first edit call made once K edits have succeeded.
# P must stay inside root; A must occur exactly once. Each injection is written to .hl_log.
inject_log = []
inject_file = os.environ.get("HL_INJECT_FILE")
if sys.argv[1] == "edit" and inject_file:
    import fcntl
    real_root = os.path.realpath(root)
    with open(os.path.join(root, ".hl_edits.lock"), "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        count_file = os.path.join(root, ".hl_edits")
        try:
            n = int(open(count_file, encoding="utf-8").read().strip() or 0) + 1
        except (OSError, ValueError):
            n = 1
        tmp = count_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(str(n))
        os.replace(tmp, count_file)
        ok_file = os.path.join(root, ".hl_edits_ok")
        try:
            k = int(open(ok_file, encoding="utf-8").read().strip() or 0)
        except (OSError, ValueError):
            k = 0
        fired_file = os.path.join(root, ".hl_fired")
        fired = set(open(fired_file, encoding="utf-8").read().split()) if os.path.exists(fired_file) else set()
        for i, it in enumerate(json.load(open(inject_file, encoding="utf-8"))):
            if "after_ok_edits" in it:
                if it["after_ok_edits"] != k or str(i) in fired:
                    continue
                with open(fired_file, "a", encoding="utf-8") as f:
                    f.write(f"{i}\n")
            elif it.get("before_edit") != n:
                continue
            fp = os.path.realpath(os.path.join(root, it["path"]))
            if os.path.commonpath([fp, real_root]) != real_root:
                inject_log.append(f"inject refused: {it['path']} is outside the root")
                continue
            with open(fp, encoding="utf-8", newline="") as f:
                t = f.read()
            if t.count(it["old"]) != 1:
                inject_log.append(f"inject refused: anchor found {t.count(it['old'])} times in {it['path']}")
                continue
            with open(fp + ".inject.tmp", "w", encoding="utf-8", newline="") as f:
                f.write(t.replace(it["old"], it["new"]))
            os.replace(fp + ".inject.tmp", fp)
            inject_log.append(f"injected before edit call {n} into {it['path']}")
    if inject_log:
        with open(os.path.join(root, ".hl_log"), "a", encoding="utf-8") as f:
            for m in inject_log:
                f.write(json.dumps({"cmd": ["inject"], "error": m.startswith("inject refused"), "first": m, "chars": 0}) + "\n")
        for m in inject_log:
            if m.startswith("inject refused"):
                print("HARNESS " + m, file=sys.stderr)
if sys.argv[1] == "read":
    args = {"path": sys.argv[2]}
    if len(sys.argv) > 4:
        args.update(start=int(sys.argv[3]), end=int(sys.argv[4]))
    res = srv.call("hl_read", args)
else:
    res = srv.call("hl_edit", {"patch": open(sys.argv[2]).read()})
json.dump({"\0".join(k): v for k, v in srv.store.snaps.items()}, open(state, "w"))
if inject_file and sys.argv[1] == "edit" and not res.get("isError"):
    okf = os.path.join(root, ".hl_edits_ok")
    try:
        k_ok = int(open(okf, encoding="utf-8").read().strip() or 0)
    except (OSError, ValueError):
        k_ok = 0
    with open(okf, "w", encoding="utf-8") as f:
        f.write(str(k_ok + 1))
out = ("ERROR " if res.get("isError") else "") + res["content"][0]["text"]
with open(os.path.join(os.path.dirname(state), ".hl_log"), "a") as f:
    f.write(json.dumps({"cmd": sys.argv[1:], "error": bool(res.get("isError")),
                        "first": out.splitlines()[0][:120], "chars": len(out)}) + "\n")
print(out)
