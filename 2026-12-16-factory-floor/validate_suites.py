"""Check each hidden suite: the reference passes 100%, and every mutant fails at least one test.

Usage: python3 validate_suites.py [task ...]   (run from this folder)
"""
import json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TASKS = ["courtside_box", "turn_fsm", "batch_scaler", "courtside_game", "turn_replay"]


def run_suite(module_src, task):
    d = tempfile.mkdtemp(prefix=f"val_{task}_")
    with open(os.path.join(d, f"{task}.py"), "w") as f:
        f.write(module_src)
    shutil.copy(os.path.join(HERE, "hidden", f"test_{task}.py"), d)
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", d],
                       capture_output=True, text=True, cwd=d)
    shutil.rmtree(d)
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
    return r.returncode, last


def validate(task):
    ok = True
    ref = open(os.path.join(HERE, "reference", f"{task}.py")).read()
    rc, last = run_suite(ref, task)
    print(f"{task}: reference -> {last}")
    ok &= rc == 0
    mpath = os.path.join(HERE, "mutants", f"{task}.json")
    for m in json.load(open(mpath)):
        if ref.count(m["old"]) != 1:
            print(f"  {m['id']}: patch text not found exactly once"); ok = False; continue
        rc, last = run_suite(ref.replace(m["old"], m["new"]), task)
        caught = rc != 0
        print(f"  {m['id']}: {'caught' if caught else 'NOT CAUGHT'} ({last})")
        ok &= caught
    return ok


if __name__ == "__main__":
    tasks = sys.argv[1:] or [t for t in TASKS if os.path.exists(os.path.join(HERE, "hidden", f"test_{t}.py"))]
    results = [validate(t) for t in tasks]
    sys.exit(0 if all(results) else 1)
