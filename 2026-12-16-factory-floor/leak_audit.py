"""Leak audit with one fixed rule for every build (no per-task share): count 45+ char lines a build's
files share with the hidden suite, split into lines whose text also appears in the spec/brief the
builder saw (expected) and lines that do not (suspicious). Also counts hidden test names found."""
import os, re, json, sys
H = os.path.dirname(os.path.abspath(__file__))
def norm(l): return " ".join(l.split())
def long_lines(t): return {norm(l) for l in t.splitlines() if len(norm(l)) >= 45}
out = []
for b in sorted(os.listdir(os.path.join(H, "builds_saved"))):
    d = os.path.join(H, "builds_saved", b)
    task = re.match(r"([a-z_]+)-", b).group(1)
    hp = os.path.join(H, "hidden", f"test_{task}.py")
    if not os.path.exists(hp): continue
    hid = open(hp).read(); hl = long_lines(hid)
    names = set(re.findall(r"def (test_\w+)", hid))
    sp = os.path.join(d, "SPEC.md")
    if not os.path.exists(sp):
        sp = os.path.join(H, "briefs" if b.endswith("-v") else "specs", f"{task}.md")
    spec = open(sp).read()
    specn = norm(spec)
    shared, found = set(), set()
    for root, _, files in os.walk(d):
        for f in files:
            if f in ("SPEC.md", "meta.json"): continue
            t = open(os.path.join(root, f), errors="ignore").read()
            shared |= hl & long_lines(t); found |= {n for n in names if re.search(r"\b%s\b" % n, t)}
    stripped = lambda s: s.split("#")[0].strip()
    expected = {s for s in shared if any(q in specn for q in re.findall(r'"([^"]{8,})"', s))}
    sus = sorted(shared - expected)
    out.append(dict(build=b, hidden_long_lines=len(hl), shared=len(shared), shared_not_spec=len(sus),
                    names=len(found), hidden_names=len(names), examples=sus[:4], flag=len(sus) >= 3 or len(found) > len(names) / 2))
json.dump(out, open(os.path.join(H, "results", "leak_audit.json"), "w"), indent=1)
for r in out: print(f"{r['build']:28s} shared {r['shared']:2d} not-in-spec {r['shared_not_spec']:2d} names {r['names']:3d}/{r['hidden_names']:3d} {'FLAG' if r['flag'] else ''}")
