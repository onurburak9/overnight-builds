"""Per-test gains and losses of review+fix over the shared solo build (pairs 11-30),
plus net changes for pairs 1-10 (their per-test solo snapshots were lost)."""
import json, statistics, math, os
R = "results"
def load(p): return json.load(open(os.path.join(R, p)))
def passed(r): return {t["test"] for t in r["tests"] if t["passed"]}
rows = []
for i in range(1, 31):
    s = load(f"call_flow-C-{i}-v.after_solo.json")
    c = load(f"call_flow-C-{i}-v.json"); d = load(f"call_flow-D-{i}-v.json")
    row = dict(pair=i, solo=s["passed"], C=c["passed"], D=d["passed"])
    if "tests" in s:
        sp = passed(s)
        for k, r in (("C", c), ("D", d)):
            p = passed(r)
            row[k + "_gain"] = len(p - sp); row[k + "_loss"] = len(sp - p)
            row[k + "_gained"] = sorted(p - sp); row[k + "_lost"] = sorted(sp - p)
    rows.append(row)

def sign_p(pos, neg):
    n = pos + neg; k = min(pos, neg)
    if n == 0: return 1.0
    return min(1.0, 2 * sum(math.comb(n, j) for j in range(k + 1)) / 2 ** n)

out = {"rows": rows}
for k in ("C", "D"):
    nets = [r[k] - r["solo"] for r in rows]
    nets2 = [r[k] - r["solo"] for r in rows if r["pair"] > 10]
    pos = sum(n > 0 for n in nets); neg = sum(n < 0 for n in nets); zero = sum(n == 0 for n in nets)
    g = sum(r.get(k + "_gain", 0) for r in rows); l = sum(r.get(k + "_loss", 0) for r in rows)
    out[k] = dict(net_total=sum(nets), net_mean=round(statistics.mean(nets), 2), net_sd=round(statistics.stdev(nets), 2),
                  net_min=min(nets), net_max=max(nets), up=pos, down=neg, same=zero, sign_p=round(sign_p(pos, neg), 4),
                  gain_11_30=g, loss_11_30=l, net_11_30=sum(nets2), final_mean=round(statistics.mean(r[k] for r in rows), 1),
                  final_min=min(r[k] for r in rows), final_max=max(r[k] for r in rows))
# paired C vs D (same solo)
diff = [r["D"] - r["C"] for r in rows]
dp = sum(x > 0 for x in diff); dn = sum(x < 0 for x in diff)
out["D_minus_C"] = dict(total=sum(diff), mean=round(statistics.mean(diff), 2), D_better=dp, C_better=dn, tie=30 - dp - dn, sign_p=round(sign_p(dp, dn), 4))
solos = [r["solo"] for r in rows]
out["solo"] = dict(mean=round(statistics.mean(solos), 1), sd=round(statistics.stdev(solos), 2), min=min(solos), max=max(solos))
# which tests C most often loses / D gains (11-30)
from collections import Counter
for k in ("C", "D"):
    for w in ("lost", "gained"):
        cnt = Counter(t for r in rows for t in r.get(f"{k}_{w}", []))
        out[f"{k}_top_{w}"] = cnt.most_common(12)
json.dump(out, open(os.path.join(R, "analysis.json"), "w"), indent=1)
for k in ("solo", "C", "D", "D_minus_C"): print(k, out[k])
for r in rows: print(r["pair"], r["solo"], r["C"], r["D"], r.get("C_gain"), r.get("C_loss"), r.get("D_gain"), r.get("D_loss"))
for k in ("C_top_lost", "C_top_gained", "D_top_lost", "D_top_gained"): print(k, out[k])
