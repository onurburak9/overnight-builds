"""Hotword loop guard. With roster names boosted at 1.5, Parakeet's beam search sometimes loops on a short name
("Kai Kai Kai Kai ... Kai assist"). Boost 1.0 and no boost never did on the tuning set. Guard: if the boosted text
repeats a word 3+ times in a row, decode again with boost 1.0 and use that text.
python -m courtside.loop_guard [results/calls_asr/hwsweep2.jsonl]  scores the guard offline from stored hyps."""
from __future__ import annotations
import json, re, sys, collections
from .score_text import load_roster, label_key, ev_key
from .snap2 import Snapper2


def has_loop(text: str, n: int = 3) -> bool:
    w = re.findall(r"[a-z0-9]+", text.lower())
    return any(len(set(w[i:i + n])) == 1 for i in range(len(w) - n + 1))


def guarded(hyp_main: str, *redecoders) -> tuple[str, bool]:
    """Each redecoder() -> text from a weaker setup (e.g. boost 1.0, then no boost); tried in order, only while the
    text still loops. Returns (text, whether any re-decode ran)."""
    t, used = hyp_main, False
    for redo in redecoders:
        if not has_loop(t):
            break
        t, used = redo(), True
    return t, used


def offline(path, main="parakeet_hw@1.5", fallback="parakeet_hw@1.0"):
    rows = collections.defaultdict(dict)
    for l in open(path):
        r = json.loads(l)
        rows[(r["id"], r["cond"])][r["system"]] = r
    sn = Snapper2(load_roster())
    acc = collections.defaultdict(lambda: [0, 0, 0, 0])
    for (cid, cond), by in rows.items():
        if main not in by or fallback not in by:
            continue
        lab = label_key(by[main]["label"])
        t, used = guarded(by[main]["hyp"], lambda: by[fallback]["hyp"])
        a = acc[cond]
        a[0] += ev_key(sn.parse(by[main]["hyp"])) == lab
        a[1] += ev_key(sn.parse(t)) == lab
        a[2] += used; a[3] += 1
    return {c: {"boost": o / n, "guarded": g / n, "redecoded": u / n, "n": n} for c, (o, g, u, n) in acc.items()}


if __name__ == "__main__":
    for c, v in offline(sys.argv[1] if len(sys.argv) > 1 else "results/calls_asr/hwsweep2.jsonl").items():
        print(c, f"boost 1.5 {v['boost']:.3f}", f"with loop guard {v['guarded']:.3f}", f"re-decoded {v['redecoded']:.1%}", v["n"])
