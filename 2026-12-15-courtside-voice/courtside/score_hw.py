"""Score one calls_asr jsonl with snap v2 (Snapper2): exact-event accuracy per system spec and condition,
plus how often a 'layup' call came out with a name boosted into it ('lee up' etc.) and name accuracy."""
from __future__ import annotations
import json, sys, collections
from .score_text import load_roster, label_key, ev_key
from .snap2 import Snapper2


def score(path):
    rows = [json.loads(l) for l in open(path)]
    sn = Snapper2(load_roster())
    acc = collections.defaultdict(lambda: [0, 0, 0, 0, 0])  # ok, n, name_ok, n_with_player, layup_lee
    for r in rows:
        e = sn.parse(r["hyp"])
        ok = ev_key(e) == label_key(r["label"])
        a = acc[(r["system"], r["cond"])]
        a[0] += ok; a[1] += 1
        lp = r["label"].get("player")
        if lp:
            a[3] += 1; a[2] += (e is not None and getattr(e, "player", None) == lp)
        if "layup" in r["ref"].lower() and "lee" in r["hyp"].lower() and "lee" not in r["ref"].lower():
            a[4] += 1
    out = {}
    for k, (o, n, no, nn, ll) in sorted(acc.items()):
        out[k] = dict(acc=o / n, name_acc=no / max(nn, 1), layup_as_lee=ll, n=n)
    return out


if __name__ == "__main__":
    for k, v in score(sys.argv[1]).items():
        print(*k, f"exact {v['acc']:.3f}", f"name {v['name_acc']:.3f}", f"layup->lee {v['layup_as_lee']}", v["n"])
