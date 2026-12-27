"""Helpers the orchestrating session uses to run builds by hand, one agent call per stage.

  python3 runner.py prep <task> <pipeline A|B|C> <rep>      -> makes the build folder, prints its path
  python3 runner.py prompt <build> <stage>                   -> prints the exact prompt for a stage
  python3 runner.py mark <build> <stage> start|end           -> logs wall-clock times in meta.json
  python3 runner.py vault lock|unlock                        -> moves hidden/, reference/, mutants/
                                                                out of the factory folder during builds
  python3 runner.py score <build>                            -> scores and writes results/<build>.json

Stages: A: solo; B: plan, tests, build, review, fix; C: solo, review, fix.
"""
import json, os, re, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
BUILDS = os.path.join(os.path.dirname(HERE), "builds")
VAULT = "/tmp/.vf_q7x2"
STAGES = {"A": ["solo"], "B": ["plan", "tests", "build", "review", "fix"], "C": ["solo", "review", "fix"],
          "D": ["solo", "greview", "gfix"]}


def read(p):
    return open(os.path.join(HERE, "pipelines", p)).read()


def section(md, title):
    m = re.search(rf"## {title}\n(.*?)(?=\n## |\Z)", md, re.S)
    return m.group(1).strip()


def prompt(build, stage):
    meta = json.load(open(os.path.join(BUILDS, build, "meta.json")))
    task, pipe = meta["task"], meta["pipeline"]
    ws = os.path.join(BUILDS, build)
    common = read("common.md").strip()
    if stage == "solo" and meta.get("mode") == "brownfield":
        body = section(read("brownfield.md"), "X1 Fixer")
    elif stage == "solo":
        body = read("solo.md").split("\n", 2)[2].strip()
    elif stage in ("greview", "gfix"):
        body = section(read("grounded.md"), {"greview": "D2 Reviewer", "gfix": "D3 Fixer"}[stage])
        body = body.replace("turn_replay.py", "{TASK}.py")
    else:
        fac = read("factory.md")
        title = {"plan": "B1 Planner", "tests": "B2 Test writer", "build": "B3 Builder",
                 "review": "B4 Reviewer", "fix": "B5 Fixer"}[stage]
        body = section(fac, title)
        if pipe == "C" and stage == "fix":
            body = body.replace("{WS}/test_visible.py", "any tests the earlier engineer wrote in {WS}")
            body = body.replace("run `pytest -q test_visible.py`", "run those tests and your own checks")
            body = body.replace("(and the visible tests if they were wrong)", "(and those tests if they were wrong)")
    return body.replace("{COMMON}", common).replace("{WS}", ws).replace("{TASK}", task)


def prep(task, pipe, rep, mode=None):
    name = f"{task}-{pipe}-{rep}" + {"brownfield": "-bf", "brief": "-v"}.get(mode, "")
    ws = os.path.join(BUILDS, name)
    if os.path.exists(ws):
        sys.exit(f"exists: {ws}")
    os.makedirs(ws)
    src_doc = os.path.join(HERE, "briefs" if mode == "brief" else "specs", f"{task}.md")
    shutil.copy(src_doc, os.path.join(ws, "SPEC.md"))
    meta = {"task": task, "pipeline": pipe, "rep": int(rep), "stages": {}}
    if mode == "brief":
        meta["mode"] = "brief"
    if mode == "brownfield":
        src = os.path.join(HERE, "buggy", f"{task}.py")
        if not os.path.exists(src):
            src = os.path.join(VAULT, "buggy", f"{task}.py")
        shutil.copy(src, os.path.join(ws, f"{task}.py"))
        meta["mode"] = "brownfield"
    json.dump(meta, open(os.path.join(ws, "meta.json"), "w"), indent=1)
    print(ws)


def mark(build, stage, what):
    p = os.path.join(BUILDS, build, "meta.json")
    meta = json.load(open(p))
    meta["stages"].setdefault(stage, {})[what] = time.time()
    json.dump(meta, open(p, "w"), indent=1)


def vault(action):
    names = ["hidden", "reference", "mutants", "buggy", "specs"]
    if action == "lock":
        os.makedirs(VAULT, exist_ok=True)
        for n in names:
            if os.path.exists(os.path.join(HERE, n)):
                shutil.move(os.path.join(HERE, n), os.path.join(VAULT, n))
    else:
        for n in names:
            if os.path.exists(os.path.join(VAULT, n)):
                shutil.move(os.path.join(VAULT, n), os.path.join(HERE, n))
    print(action, sorted(os.listdir(HERE)))


def do_score(build):
    sys.path.insert(0, HERE)
    import score
    meta = json.load(open(os.path.join(BUILDS, build, "meta.json")))
    r = score.score(meta["task"], os.path.join(BUILDS, build))
    secs = sum(v.get("end", 0) - v.get("start", 0) for v in meta["stages"].values() if "end" in v)
    r.update(mode=meta.get("mode", "greenfield"), pipeline=meta["pipeline"], rep=meta["rep"], calls=len(meta["stages"]), minutes=round(secs / 60, 2))
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    json.dump(r, open(os.path.join(HERE, "results", f"{build}.json"), "w"), indent=1)
    print(f"{build}: {r['passed']}/{r['total']} ({r['rate']:.1%}) calls={r['calls']} min={r['minutes']}"
          + (f" LEAK {r['leak']}" if r.get("leak") else "") + (f" ERR {r['error']}" if r.get("error") else ""))
    for c, v in r.get("by_clause", {}).items():
        if v["passed"] < v["total"]:
            print(f"  {c}: {v['passed']}/{v['total']}")


def pair(build):
    """Copy a C build (after its solo stage) to the matching D build, sharing the solo stage."""
    src = os.path.join(BUILDS, build)
    dst = os.path.join(BUILDS, build.replace("-C-", "-D-"))
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    keep = os.path.join(BUILDS, "_solo", build)
    if not os.path.exists(keep):
        shutil.copytree(src, keep, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    meta = json.load(open(os.path.join(dst, "meta.json")))
    meta["pipeline"] = "D"
    meta["solo_from"] = build
    json.dump(meta, open(os.path.join(dst, "meta.json"), "w"), indent=1)
    print(dst)


def snap(build, label):
    """Score the build as it is now and save results/<build>.<label>.json."""
    out = os.path.join(HERE, "results", f"{build}.{label}.json")
    if os.path.exists(out):
        sys.exit(f"refusing to overwrite {out}")
    sys.path.insert(0, HERE)
    import score
    meta = json.load(open(os.path.join(BUILDS, build, "meta.json")))
    r = score.score(meta["task"], os.path.join(BUILDS, build))
    r.update(mode=meta.get("mode", "greenfield"), pipeline=meta["pipeline"], rep=meta["rep"])
    json.dump(r, open(out, "w"), indent=1)
    print(f"{build}.{label}: {r['passed']}/{r['total']}")


if __name__ == "__main__":
    cmd, *a = sys.argv[1:]
    {"prep": lambda: prep(*a), "prompt": lambda: print(prompt(*a)), "mark": lambda: mark(*a),
     "vault": lambda: vault(*a), "score": lambda: do_score(*a), "pair": lambda: pair(*a),
     "snap": lambda: snap(*a)}[cmd]()
