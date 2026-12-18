"""Score one build against the hidden suite of its task.

Usage: python3 score.py <task> <build_dir> [--json out.json]

Copies <build_dir>/<task>.py and the hidden suite into a fresh temp folder, runs pytest with a
JUnit report, and prints per-clause results. Also runs a leak check: a build whose files contain
a hidden test function name is flagged (the build may have seen the hidden suite).
"""
import json, os, re, shutil, subprocess, sys, tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))


def clause_of(test_name):
    """'test_P4_undo_fifth_foul_restores[...]' -> 'P4'; 'test_custom_params' -> 'other'."""
    m = re.match(r"test_([A-Z]\d+)_", test_name)
    return m.group(1) if m else "other"


def parse_junit(path):
    tree = ET.parse(path)
    results = []
    for tc in tree.iter("testcase"):
        name = tc.get("name")
        failed = any(child.tag in ("failure", "error") for child in tc)
        skipped = any(child.tag == "skipped" for child in tc)
        if skipped:
            continue
        msg = ""
        for child in tc:
            if child.tag in ("failure", "error"):
                msg = (child.get("message") or "")[:300]
        results.append({"test": name, "clause": clause_of(name), "passed": not failed, "message": msg})
    return results


def hidden_names(task):
    src = open(os.path.join(HERE, "hidden", f"test_{task}.py")).read()
    return set(re.findall(r"def (test_[A-Za-z0-9_]+)", src))


def _long_lines(text):
    return {" ".join(l.split()) for l in text.splitlines() if len(" ".join(l.split())) >= 45}


def leak_check(task, build_dir, min_lines=6, line_share=0.1, name_share=0.5):
    """Flag a build whose files share >= max(min_lines, line_share of the hidden long lines) long
    (45+ char) lines with the hidden suite (a few shared asserts are expected: both suites copy the
    spec's wording; courtside_game-B-1 shared 3 with the vault locked), or
    contain more than name_share of its test function names. Names alone are weak evidence:
    test writers told to name tests test_<clause>_<what> pick some of the same names by chance."""
    src = open(os.path.join(HERE, "hidden", f"test_{task}.py")).read()
    names, lines = hidden_names(task), _long_lines(src)
    hits = []
    for root, dirs, files in os.walk(build_dir):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".pytest_cache")]
        for f in files:
            p = os.path.join(root, f)
            try:
                text = open(p, errors="ignore").read()
            except OSError:
                continue
            same = sorted(lines & _long_lines(text))
            found = [n for n in names if n in text]
            if len(same) >= max(min_lines, line_share * len(lines)) or len(found) > name_share * len(names):
                hits.append({"file": os.path.relpath(p, build_dir), "lines": same[:3], "names": len(found)})
    return hits


def score(task, build_dir):
    module = os.path.join(build_dir, f"{task}.py")
    out = {"task": task, "build": os.path.basename(os.path.normpath(build_dir))}
    if not os.path.exists(module):
        out.update(error="module missing", passed=0, total=expected_total(task), rate=0.0, tests=[])
        return out
    d = tempfile.mkdtemp(prefix=f"score_{task}_")
    try:
        shutil.copy(module, d)
        shutil.copy(os.path.join(HERE, "hidden", f"test_{task}.py"), d)
        junit = os.path.join(d, "junit.xml")
        subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        f"--junitxml={junit}", "--timeout=60"] if _has_timeout() else
                       [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={junit}"],
                       capture_output=True, text=True, cwd=d, timeout=300)
        tests = parse_junit(junit) if os.path.exists(junit) else []
    finally:
        shutil.rmtree(d, ignore_errors=True)
    passed = sum(t["passed"] for t in tests)
    total = expected_total(task)
    if len(tests) != total:
        out["error"] = f"collected {len(tests)} of {total} tests (import or collection failure)"
    by_clause = {}
    for t in tests:
        c = by_clause.setdefault(t["clause"], [0, 0])
        c[0] += t["passed"]
        c[1] += 1
    loc = sum(1 for line in open(module) if line.strip() and not line.strip().startswith("#"))
    out.update(passed=passed, total=total, rate=round(passed / total, 4) if total else 0.0,
               by_clause={k: {"passed": v[0], "total": v[1]} for k, v in sorted(by_clause.items())},
               tests=tests, loc=loc, leak=leak_check(task, build_dir))
    return out


def expected_total(task):
    """Number of hidden test cases, from a run against the reference implementation."""
    d = tempfile.mkdtemp(prefix="ref_")
    try:
        shutil.copy(os.path.join(HERE, "reference", f"{task}.py"), d)
        shutil.copy(os.path.join(HERE, "hidden", f"test_{task}.py"), d)
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "--collect-only", "-p", "no:cacheprovider"],
                           capture_output=True, text=True, cwd=d)
        m = re.search(r"(\d+) tests? collected", r.stdout)
        return int(m.group(1)) if m else 0
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _has_timeout():
    try:
        import pytest_timeout  # noqa: F401
        return True
    except ImportError:
        return False


if __name__ == "__main__":
    args = sys.argv[1:]
    js = None
    if "--json" in args:
        i = args.index("--json")
        js = args[i + 1]
        args = args[:i] + args[i + 2:]
    task, build = args
    r = score(task, build)
    print(f"{r['task']} {r['build']}: {r['passed']}/{r['total']} ({r['rate']:.1%})"
          + (f" LEAK {r['leak']}" if r.get("leak") else ""))
    for c, v in r.get("by_clause", {}).items():
        if v["passed"] < v["total"]:
            print(f"  {c}: {v['passed']}/{v['total']}")
    if js:
        json.dump(r, open(js, "w"), indent=1)
