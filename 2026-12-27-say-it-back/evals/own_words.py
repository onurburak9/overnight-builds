"""Whole names spelled with a word per letter: ours, common ones, and words the parser has never seen. Dev names, synthetic voices."""
import json, sys, glob, collections, numpy as np
from evals import an4
from sayback.flow import CUES
from sayback.spoken import cue_words, parse
from sayback.flow import fuse
from sayback.doubt import heard, score, weights
T = {r['id']: r for r in map(json.loads, open('results/stt_parakeet_phone_all.jsonl'))}
U = [u for u in an4.load() if u["kind"] == "letters" and not u["cmd"] and not an4.held_out(u) and len(u["ref"]) > 2]
for name, pat in (("our words", None), ("mixed common words", "results/alphabet_parakeet_*.json"), ("words never seen", "results/own_parakeet_*.json")):
    P = collections.defaultdict(list)
    for p in [x for f in glob.glob("results/pool_parakeet_*.json") for x in json.load(open(f))] if pat is None else [x for f in glob.glob(pat) for x in json.load(open(f))]:
        if pat is None and p["form"] != "cue": continue
        P[p.get("letter", p.get("want"))].append(p["text"])
    if len([k for k in P if k.isalpha()]) < 26: print(name, "not ready"); continue
    rng = np.random.default_rng(0); ok = n = w0 = wf = 0; bad = collections.Counter(); ex = []
    for u in U:
        s = u['ref']; hs = score(heard(*[T[u['id']][k] for k in ('text', 'tokens', 'ts', 'lp')]), weights()['parakeet']); first = ''.join(h.char for h in hs)
        for _ in range(4):
            t = [P[c][rng.integers(len(P[c]))] for c in s]; g = cue_words(" ".join(t), CUES, True) or ""; ok += g == s; n += 1
            if first != s: w0 += 1; wf += (fuse(hs, g) if g else first) == s
            if g != s and len(ex) < 4: ex.append((s, g, " ".join(t)[:110]))
    print(f"{name}: whole name right {ok}/{n} = {ok/n:.0%}; first hearing wrong {w0}, right after combining both {wf} = {wf/w0:.0%}"); print("   ", *ex, sep="\n    ")
