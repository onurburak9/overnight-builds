"""Run the real flow code over real first hearings with a simulated caller.

Real: what the recogniser wrote for each recorded person; YES/NO recordings; the flow itself. Synthetic voices: cue answers and corrections
(results/pool_*.json, text exactly as the recogniser wrote it). ASSUMED and swept: how often the caller notices a wrong read-back.
"""
from __future__ import annotations
import json, glob, collections, zlib, sys
import numpy as np
from dataclasses import dataclass
from evals import an4
from evals.align import align
from evals.first_hearing import boot
from sayback.flow import Capture, POLICIES, chunks, WORDS, DIGIT, alike, RIVALS
from sayback.spoken import parse

import sayback.flow as F
real_score = F.score
def shuffled(hs, rng):
    """Control: the same doubts, on the wrong letters."""
    p = rng.permutation([h.p_wrong for h in hs])
    for h, x in zip(hs, p): h.p_wrong = float(x)
    return hs

@dataclass
class Caller:
    notice: float = 0.8        # chance of noticing one clearly wrong character in a read-back of up to 4 characters
    alike: float = 0.6         # multiplied in when the wrong character sounds like the right one (F for S)
    per_extra: float = 0.97    # multiplied in per character beyond 4 in one breath
    says_yes: float = 0.03     # says yes without listening
    fixes: float = 0.726       # of "no" answers, how many already hold the correction (Krahmer et al.)
    cues: float = 0.7          # when asked to use words like Sam, how many do
    which_ok: float = 0.95     # answers a question about one letter for the right letter (else for a neighbour)
    gap: float = 1.0           # seconds for each change of speaker
    second_wait: float = 0.5   # seconds the agent waits for the second recogniser, on every turn that holds a value (assumed)
    own: float = 0.0           # of callers who use a word per letter, how many use their own word and not the one offered
    reader: float = 0.0        # chance per letter that a model reads such an answer right (0 = no model, rules only); measured 189 of 204
    reader1: float = 62 / 68   # the same for an answer about one letter

class World:
    def __init__(self, system, cond="phone", which="dev", second=None):
        self.system = system
        T = {r["id"]: r for r in map(json.loads, open(f"results/stt_{system}_{cond}_all.jsonl"))}
        T2 = {}
        S1 = {r["id"]: r["text"] for r in map(json.loads, open(f"results/stt_{second}_{cond}_all.jsonl"))} if second else {}
        try: S2 = {r["id"]: r["text"] for r in map(json.loads, open(f"results/stt_{second}_{cond}2_all.jsonl"))} if second else {}
        except FileNotFoundError: S2 = S1
        try: T2 = {r["id"]: r for r in map(json.loads, open(f"results/stt_{system}_{cond}2_all.jsonl"))}
        except FileNotFoundError: pass
        U = [u for u in an4.load() if u["id"] in T]
        self.items = [dict(u=u, r=T[u["id"]], r2=T2.get(u["id"], T[u["id"]]), s1=S1.get(u["id"]), s2=S2.get(u["id"]), sec=len(open(u["path"], "rb").read()) / 32000)
                      for u in U if u["ref"] and not u["cmd"] and len(u["ref"]) >= 3 and an4.held_out(u) == (which == "held")]
        from evals.name_list import load; self.known = load()
        self.yn = {w: [T[u["id"]]["text"] for u in U if u["words"] == w] for w in ("YES", "NO")}
        self.pool = collections.defaultdict(list)
        for p in [x for f in sorted(glob.glob(f"results/pool_{system}_*.json")) for x in json.load(open(f)) if (x["voice"] >= 50) == (which == "held")]: self.pool[p["form"], p["want"]].append((p["text"], p["sec"]))
        self.ownpool = collections.defaultdict(list)          # words the rules have never seen
        for p in [x for f in sorted(glob.glob(f"results/own_{system}_*.json")) for x in json.load(open(f)) if (x["voice"] >= 50) == (which == "held")]: self.ownpool[p["letter"]].append((p["text"], p["sec"]))
        D = [x for x in json.load(open("results/once_twice.json")) if (x["voice"] >= 50) == (which == "held") and x["form"].lower().find("double" if x["want"] == "two" else "single") >= 0]
        self.doubles = {w: [x["text"] for x in D if (x["want"] == "two") == w] for w in (True, False)}      # they say back the word that was offered, garbled as measured
        self.a, self.b = json.load(open("results/tts_seconds.json"))["fit"]

    def seconds(self, say): return self.a + self.b * len(say)

    def notices(self, c: Caller, said, truth, rng, words=""):
        """Does the caller object to this read-back?"""
        if said == truth: return rng.random() < 0.01                       # a false alarm now and then
        if rng.random() < c.says_yes: return False
        p = 1.0
        for op, i, j in align(truth, said):
            if op == "ok": continue
            q = c.notice * (c.alike if op == "swap" and alike(truth[i], said[j]) and said[j] not in words else c.alike if op == "drop" and ((i and truth[i-1] == truth[i]) or (i + 1 < len(truth) and truth[i+1] == truth[i])) else 1)
            p *= 1 - q * c.per_extra ** max(0, len(said) - 4)
        return rng.random() < 1 - p

    def pick(self, rng, form, ch):
        L = self.pool[form, ch]; return L[rng.integers(len(L))]

    def cue(self, c, rng, ch, own):
        if own and self.ownpool[ch]: L = self.ownpool[ch]; return L[rng.integers(len(L))]
        return self.pick(rng, "cue", ch)

    def run(self, item, policy, c: Caller, rng, use_list=False, shuffle=False, know_length=False, **kw):
        truth = item["u"]["ref"]
        if know_length and item["u"]["kind"] != "letters": kw["length"] = len(truth)
        cap = Capture(kind={"letters": "name", "digits": "digits", "mixed": "code"}[item["u"]["kind"]], policy=policy, system=self.system, known=self.known if use_list else None, **kw)
        F.score = (lambda hs, w=None: shuffled(real_score(hs, w), rng)) if shuffle else real_score
        own = c.own > 0 and rng.random() < c.own
        s = cap.start(); r = item["r"]; s = cap.on_answer(r["text"], r["tokens"], r["ts"], r["lp"], second=item["s1"]); wait2 = c.second_wait * (policy.startswith("second")); t = wait2; turns = 0
        while not s.done and turns < 40:
            turns += 1; t += self.seconds(s.say) + 2 * c.gap
            if s.expect == "keypad": t += 0.5 * len(truth); s = cap.on_keypad(truth if rng.random() < 0.98 else truth[:-1] + str(rng.integers(10))); continue
            if s.expect == "value":
                if cap.kind == "digits" or rng.random() > c.cues:
                    r = item["r2"]; t += item["sec"] + wait2; s = cap.on_answer(r["text"], r["tokens"], r["ts"], r["lp"], second=item["s2"])
                else:
                    w = [self.cue(c, rng, ch, own) if ch.isalpha() else (DIGIT[ch], 0.5) for ch in truth]
                    t += sum(x[1] for x in w); 
                    read = "".join(ch if rng.random() < c.reader or not ch.isalpha() else str(rng.choice(list("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))) for ch in truth) if c.reader else None
                    s = cap.on_answer(" ".join(x[0] for x in w), read=read)
                continue
            if s.expect == "which":
                i, alt = cap._at
                if alt == "double":
                    k = [a for op, a, b in align(truth, cap.value) if b == i]; k = k[0] if k and k[0] is not None else None
                    two = k is not None and ((k and truth[k-1] == truth[k]) or (k + 1 < len(truth) and truth[k+1] == truth[k]))
                    t += 0.6; L = self.doubles[two]; s = cap.on_answer(L[rng.integers(len(L))]); continue
                ops = [(op, a) for op, a, b in align(truth, cap.value) if b == i]
                if rng.random() > c.which_ok: j = i + (1 if i + 1 < len(cap.value) else -1); ops = [(op, a) for op, a, b in align(truth, cap.value) if b == j]
                ch = truth[ops[0][1]] if ops and ops[0][1] is not None else cap.value[i]
                txt, sec = self.cue(c, rng, ch, own) if ch.isalpha() else (DIGIT[ch], 0.5); t += sec
                read = (ch if rng.random() < c.reader1 else str(rng.choice([x for x in (cap.value[i], alt or RIVALS.get(cap.value[i])) if x and x != ch] or [ch]))) if c.reader else None
                s = cap.on_answer(txt, read=read); continue
            part = cap._mode == "part"; said = cap._parts[cap._part] if part else cap.value
            if part:
                k = len("".join(cap._parts[:cap._part])); al = align(truth, cap.value)
                upto = lambda n: max([a + 1 for op, a, b in al if a is not None and b is not None and b < n], default=0)
                lo = upto(k); last = cap._part == len(cap._parts) - 1       # a letter lost between two parts belongs to the later one
                want = truth[lo:len(truth) if last else max(lo, upto(k + len(said)))]
            else: want = truth
            if not self.notices(c, said, want, rng, cap.read_words):
                L = self.yn["YES"]; t += 0.5; s = cap.on_answer(L[rng.integers(len(L))]); continue
            wrong = [(op, a, b) for op, a, b in align(want, said) if op != "ok"]
            if len(wrong) == 1 and wrong[0][0] == "swap" and rng.random() < c.fixes:
                ch = want[wrong[0][1]]; txt, sec = self.cue(c, rng, ch, True) if own and ch.isalpha() else self.pick(rng, "fix", ch)
                if own and ch.isalpha(): txt = "No, it's " + txt         # spliced text, not a recording of the whole sentence
            else:
                L = self.yn["NO"]; txt, sec = L[rng.integers(len(L))], 0.5
            t += sec; s = cap.on_answer(txt)
        return dict(status=s.status or "unresolved", right=s.value == truth, value=s.value, sec=t, turns=turns)

def table(W: World, kinds=("letters", "mixed"), policies=("accept", "readback", "chunks", "doubt", "doubt+readback"), caller=Caller(), reps=20, seed=1, **kw):
    out = {}
    for p in policies:
        R = []
        for it in W.items:
            if it["u"]["kind"] not in kinds: continue
            for k in range(reps):
                rng = np.random.default_rng([seed, k, zlib.crc32(it["u"]["id"].encode())]); x = W.run(it, p, caller, rng, **kw)
                R.append((it["u"]["spk"], x["status"] != "unresolved" and not x["right"], x["status"] == "unresolved", x["sec"]))
        out[p] = R
    return out

if __name__ == "__main__":
    system, which = sys.argv[1], sys.argv[2]; W = World(system, which=which)
    for kinds in (("letters",), ("mixed",), ("digits",)):
        for n in (0.5, 0.8, 0.95):
            T = table(W, kinds, caller=Caller(notice=n), reps=5)
            for p, R in T.items():
                lo, hi = boot([(s, w) for s, w, _, _ in R])
                print(f"{system} {kinds[0]:8} notice {n:.2f} {p:15} wrong/100 {100*np.mean([r[1] for r in R]):5.1f} [{100*lo:.0f}-{100*hi:.0f}] unresolved {100*np.mean([r[2] for r in R]):4.1f}  +{np.mean([r[3] for r in R]):.1f} s")
