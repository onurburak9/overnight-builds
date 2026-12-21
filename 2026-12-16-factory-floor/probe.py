"""Ambiguity probe: run inputs the spec leaves open (or that only reviewers found) on every saved
build of a task and print which builds answer what. Not a score: the hidden suite stays frozen.
Usage: python3 probe.py courtside_game"""
import importlib.util, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROSTER = {"Home": ["Kai", "Maya", "Jo", "Sam", "Lee"], "Away": ["Ava", "Ben", "Cy", "Dee", "Eli"]}

def load(path, name):
    spec = importlib.util.spec_from_file_location(f"{name}_{abs(hash(path))}", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def run(m, steps, roster=None):
    try:
        g = m.Game({k: list(v) for k, v in (roster or ROSTER).items()})
        out = None
        for line, clock in steps:
            out = g.call(line, clock)
        if isinstance(out, dict):
            return "ok " + str(out.get("event", "")) if out.get("ok") else str(out.get("error"))
        return str(out)
    except Exception as e:
        return f"raises {type(e).__name__}"

PROBES = {
    "courtside_game": [
        ("timeout to unknown team with bad clock", [("timeout Nobody", "99:99")], None),
        ("clock with trailing newline", [("Kai two", "9:58\n")], None),
        ("clock with spaces", [("Kai two", " 9:58 ")], None),
        ("player named Sub scores", [("sub two", "9:58")], {"Home": ["Sub", "Kai"], "Away": ["Ava"]}),
        ("undo with nothing to undo, bad clock", [("undo", "99:99")], None),
    ],
}

def main(task):
    builds = {"reference": os.path.join(HERE, "reference", f"{task}.py")}
    sb = os.path.join(HERE, "builds_saved")
    for b in sorted(os.listdir(sb)):
        if b.startswith(task + "-"):
            builds[b] = os.path.join(sb, b, f"{task}.py")
    mods = {b: load(p, task) for b, p in builds.items() if os.path.exists(p)}
    rows = []
    for label, steps, roster in PROBES[task]:
        rows.append({"probe": label, **{b: run(m, steps, roster) for b, m in mods.items()}})
    print(json.dumps(rows, indent=1))

if __name__ == "__main__":
    main(sys.argv[1])
