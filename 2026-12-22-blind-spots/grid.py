"""Join the rule sweep, the judges' verdicts and the predictions into results.json."""
import json, collections, glob
key = {**json.load(open("judge/key.json")), **json.load(open("judge/key2.json")), **{k: v for k, v in json.load(open("judge/key4.json")).items()}}; V = [json.load(open(f)) for f in sorted(glob.glob("judge/verdicts[_24]*.json"))]
P = json.load(open("predictions.json"))["catches"]
votes = {i: [v[i] for v in V if i in v] for i in key}
def score(i): return sum(x["verdict"] == "fail" for x in votes[i]), len(votes[i])
rows, false_alarm = [], collections.defaultdict(list)
by = collections.defaultdict(list)
for i, k in key.items():
    if k["bug"] != "clean": by[k["bug"], k["kind"]].append(i)
for i, k in key.items():
    if k["bug"] == "clean": false_alarm[k["kind"]].append((k["call"], *score(i), [x["why"] for x in votes[i] if x["verdict"] != "pass"]))
for o in json.load(open("sweep1.json")):
    r = dict(id=o["id"], group=o["group"], family=o["family"], reached=list(o["changed"]), layers={})
    for l in ("tools", "record", "clock", "mirror"): r["layers"][l] = l in o["found"]
    for l, kind in (("transcript", "history"), ("heard", "heard")):
        ids = by[o["id"], kind]
        r["layers"][l] = any(score(i)[0] >= 2 for i in ids)  # a call counts when 2 of 3 judges fail it
        r[l + "_votes"] = {key[i]["call"]: score(i)[0] for i in ids}
        r[l + "_why"] = {key[i]["call"]: [x["verdict"] + ": " + x["why"] for x in votes[i]] for i in ids}
    r["predicted"] = P[o["id"]]; rows.append(r)
json.dump({"bugs": rows, "false_alarms": false_alarm}, open("results.json", "w"), indent=1)
L = "tools record transcript heard clock mirror".split(); C = "TRJHCM"
if __name__ == "__main__":
    for r in rows:
        print(f"{r['group'][:4]} {r['id']:30}", " ".join((c if r["layers"][l] else ".") for c, l in zip(C, L)), f"J{list(r['transcript_votes'].values())} H{list(r['heard_votes'].values())} pred {r['predicted']:6}", "" if r["reached"] else "NOT REACHED")
    R = [r for r in rows if r["reached"]]
    for l in L: print(l, sum(r["layers"][l] for r in R), "of", len(R), "| only this layer:", [r["id"] for r in R if r["layers"][l] and sum(r["layers"].values()) == 1])
    for g in ("real", "invented", "organic"):
        G = [r for r in R if r["group"] == g]; print(g, len(G), {l: sum(r["layers"][l] for r in G) for l in L})
    import itertools
    allc = {r["id"] for r in R if any(r["layers"].values())}
    for k in range(1, 7):
        best = max(itertools.combinations(L, k), key=lambda c: sum(any(r["layers"][l] for l in c) for r in R))
        print(k, best, sum(any(r["layers"][l] for l in best) for r in R))
    print("none:", [r["id"] for r in R if not any(r["layers"].values())])
    print("clean false alarms:", {k: [(a, b, w) for a, b, c, w in v if b] for k, v in false_alarm.items()})
