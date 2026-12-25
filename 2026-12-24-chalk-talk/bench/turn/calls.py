"""Does the last word tell whether a real person is done? 36 real phone calls between strangers (the Switchboard sample that NLTK ships; words, silences, both sides).
curl -sLO https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/switchboard.zip; python bench/turn/calls.py switchboard.zip > results/calls.txt

A pause = one side falls silent for 0.3 s or more.
 went on:     the same side speaks again within 3 s and the other side said nothing (or only "uh-huh" and the like) in between. An agent answering in there cuts in.
 handed over: the other side takes the floor with real words before that. An agent waiting here is just slow.
The marked stretches are padded by up to about a second and silences under half a second are mostly unmarked, so this says which WORDS people pause on, not
how long to wait. Nothing from the calls is copied into this folder. The word list was fixed before this file was written, except that right, no, you and they
were taken out after its first run (33% against 17% then, before listener noises such as a lone "yeah" were dropped on both sides).
Stretches where both sides talk at once are left out: more than a third of all gaps."""
import re, sys, zipfile
from collections import Counter
from pathlib import Path
from random import Random
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "agent"))
from hold import unfinished
BACK = re.compile(r"^(uh-huh|um-hum|yeah|yes|right|okay|oh|huh|hm|mhm|uh|um|sure|really|wow|i see|yep|no)( (uh-huh|yeah|yes|right|okay|oh|really|sure|i see|huh))*$")

def clean(t):
    t = re.sub(r"\[(silence|noise|laughter|vocalized-noise|[a-z]*noise|.*?)\]", lambda m: " ", t) if t.strip().startswith("[") and t.strip().endswith("]") and " " not in t.strip() else t
    t = re.sub(r"\[laughter-([^\]]*)\]", r"\1", t); t = re.sub(r"\[(?:silence|noise|laughter|vocalized-noise)\]", " ", t)
    t = re.sub(r"<[^>]*>", " ", t); t = re.sub(r"\[[^\]/]*/([^\]]*)\]", r"\1", t); t = re.sub(r"\w*\[[^\]]*\]\w*-?", " CUTWORD ", t)
    return " ".join(re.sub(r"[{}_]", " ", t).split())

def sides(path):
    out, last = [], 1e9
    for l in zipfile.ZipFile(path).read("switchboard/timed-transcript").decode("latin1").splitlines():
        m = re.match(r"^([\d.]+) ([\d.]+) (.*)$", l)
        if not m: continue
        a, b, t = float(m[1]), float(m[2]), clean(m[3])
        if a < last - 5: out.append([])
        last = a
        if t: out[-1].append((a, b, t))
    return out

def pauses(me, other):
    for (a, b, t), nxt in zip(me, me[1:]):
        gap = nxt[0] - b
        if gap < 0.3 or BACK.match(t.lower()): continue  # only listening: no turn of their own
        real = [x for x in other if x[1] > b + 0.05 and x[0] < min(nxt[0], b + 3) and not BACK.match(x[2].lower())]
        if real and real[0][0] < b - 1.0: continue  # both talking: nobody's turn ended here
        if real: yield "handed", gap, t
        elif gap <= 3: yield "went on", gap, t

def last_open(t): return t.endswith("CUTWORD") or unfinished(t)

if __name__ == "__main__":
    S = sides(sys.argv[1]); print(len(S), "sides,", sum(len(s) for s in S), "stretches of speech")
    P = [(i // 2, *p) for i, me in enumerate(S) for p in pauses(me, S[i ^ 1])]
    on, over = [p for p in P if p[1] == "went on"], [p for p in P if p[1] == "handed"]
    print(f"{len(on)} pauses where the speaker went on, {len(over)} where the other side took over")
    sh = lambda X: 100 * sum(last_open(p[3]) for p in X) / len(X); calls = sorted({p[0] for p in P}); rnd = Random(1)
    def ci(kind):
        by = {k: [p for p in P if p[0] == k and p[1] == kind] for k in calls}; v = sorted(sh([p for k in rnd.choices(calls, k=len(calls)) for p in by[k]]) for _ in range(1000)); return f"{v[25]:.0f} to {v[974]:.0f}"
    print(f"stopped on an open word: {sh(on):.0f}% (95% {ci('went on')}, by call) of the pauses that went on, {sh(over):.0f}% ({ci('handed')}) of the turns handed over")
    for n, X in (("went on", on), ("handed over", over)):
        c = Counter("(cut-off word)" if p[3].endswith("CUTWORD") else p[3].split()[-1].lower() for p in X if last_open(p[3])); print(f"  open words, {n}: " + ", ".join(f"{w} {k}" for w, k in c.most_common(12)))
    alone = [p for p in over if last_open(p[3]) and len(p[3].split()) == 1]; print(f"  {len(alone)} of the {sum(last_open(p[3]) for p in over)} open handovers are a single word, such as a lone \"um\"")
