"""Collect every scored build into results/results.json and print a table.
Rung: S = courtside_box, turn_fsm, batch_scaler; M = courtside_game; L = turn_replay; X = turn_replay brownfield; V = turn_replay from a 300-word brief (briefs/turn_replay.md), same hidden suite.
If only some results/*.json are present, rows already in results.json for other builds are kept.
Agent seconds and tokens come from results/agent_calls.json (per call, as the Agent tool reported)."""
import glob, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
RUNG = {"courtside_box": "S", "turn_fsm": "S", "batch_scaler": "S", "courtside_game": "M", "turn_replay": "L"}
calls = {}
for k, v in json.load(open(os.path.join(HERE, "results", "agent_calls.json"))).items():
    if k == "note":
        continue
    if ":" in k:  # older entries: "build:stage": [seconds, tokens]
        b, st = k.split(":", 1)
        calls.setdefault(b, {})[st] = [v["seconds"], v["tokens"]] if isinstance(v, dict) else v
    else:
        calls.setdefault(k, {}).update(v)
fuzz = {}
fp = os.path.join(HERE, "results", "fuzz_turn_replay.json")
if os.path.exists(fp):
    fuzz = json.load(open(fp))
rows = []
for p in sorted(glob.glob(os.path.join(HERE, "results", "*.json"))):
    n = os.path.basename(p)[:-5]
    if n.startswith(("agent_calls", "probe_", "fuzz_", "diff_", "results")):
        continue
    d = json.load(open(p))
    if "build" not in d:
        continue
    snap = n.split(".", 1)[1] if "." in n else "final"
    b = d["build"]
    c = calls.get(b, {}) if snap == "final" else {}
    mode = d.get("mode", "brownfield" if b.endswith("-bf") else "greenfield")
    rung = {"brownfield": "X", "brief": "V"}.get(mode) or RUNG[d["task"]]
    row = {"build": b, "snapshot": snap, "task": d["task"], "rung": rung, "mode": mode,
           "pipeline": d.get("pipeline", b.split("-")[1]), "passed": d["passed"], "total": d["total"], "rate": d["rate"],
           "loc": d.get("loc"), "calls": len(c) or d.get("calls"),
           "agent_seconds": round(sum(v[0] for v in c.values()), 1) if c else None,
           "tokens": sum(v[1] for v in c.values()) if c else None,
           "leak": bool(d.get("leak")),
           "failed_clauses": {k: f"{v['passed']}/{v['total']}" for k, v in d.get("by_clause", {}).items() if v["passed"] < v["total"]}}
    fz = fuzz.get(b)
    if fz and snap == "final":
        row["fuzz_raised"] = f"{fz['raised']}/{fz['logs']}"
    rows.append(row)
old = os.path.join(HERE, "results", "results.json")
have = {(r["build"], r["snapshot"]) for r in rows}
if os.path.exists(old):
    rows = [r for r in json.load(open(old))["builds"] if (r["build"], r["snapshot"]) not in have] + rows
json.dump({"builds": rows}, open(os.path.join(HERE, "results", "results.json"), "w"), indent=1)
print(f"{'build':24s} {'snap':12s} rung pipe  score     calls  agent_s  tokens   fuzz")
for r in rows:
    print(f"{r['build']:24s} {r['snapshot']:12s} {r['rung']:4s} {r['pipeline']:4s} {r['passed']:>3}/{r['total']:<4} {r['calls'] or '':>5}  {r['agent_seconds'] or '':>7}  {r['tokens'] or '':>7}  {r.get('fuzz_raised','')}"
          + (f"  failed {r['failed_clauses']}" if r['failed_clauses'] else ""))
