"""Would a cheap guard fix the identical-line case? (Dec 20, 1:17 run)
Guard tried: refuse a rebase target when an old line with the same text within W lines was
removed or changed by the other writer. Fuzz with known line origins (mutate() from the
line-map review). Result: it removes only ~25-30% of wrong mappings on code-like files while
refusing 3-23x more good targets; not adopted. Run: python3 -I review_probes/guard_fuzz.py"""
import sys, random
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import hashline as hl

def mutate(o, rng, alpha):
    # returns new list and truth: old idx(1-based) -> new idx or None
    items = [(x, i+1) for i, x in enumerate(o)]
    for _ in range(rng.randint(1, 3)):
        k = rng.random()
        p = rng.randint(0, len(items))
        if k < .4:
            items[p:p] = [(rng.choice(alpha), None) for _ in range(rng.randint(1, 3))]
        elif k < .7 and items:
            del items[p:p+rng.randint(1, 3)]
        elif items:
            for q in range(p, min(len(items), p+rng.randint(1, 2))):
                items[q] = (rng.choice(alpha), None)  # changed line (may equal old text!)
    nl = [x for x, _ in items]
    truth = {src: j+1 for j, (_, src) in enumerate(items) if src}
    return nl, truth

def guard(o, m, t, W):
    return any(o[j-1] == o[t-1] and j not in m for j in range(max(1, t-W), min(len(o), t+W)+1) if j != t)
def run(seed, gen, N, W):
    rng = random.Random(seed); s = dict(targets=0, wrong=0, wrong_after=0, refused_good=0)
    for _ in range(N):
        o, alpha = gen(rng)
        if not o: continue
        n, truth = mutate(o, rng, alpha)
        m = hl._line_map(o, n)
        for t, j in m.items():
            s["targets"] += 1
            bad = truth.get(t) != j
            g = guard(o, m, t, W)
            s["wrong"] += bad
            s["wrong_after"] += bad and not g
            s["refused_good"] += (not bad) and g
    return s
def tiny(rng):
    a = ["", ")", "x", "y"][:rng.randint(1,4)]; return [rng.choice(a) for _ in range(rng.randint(0,8))], a
def codey(rng):
    a = ["", ")", "}", "    return None"] + [f"stmt{k}" for k in range(40)]
    w = [6, 4, 3, 2] + [1]*40
    return rng.choices(a, w, k=rng.randint(5, 60)), a
for W in (3, 10):
    print(W, "tiny", run(1, tiny, 50000, W), "code", run(2, codey, 30000, W))
