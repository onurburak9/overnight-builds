"""Does the simulator (evals/simulate.py) match whole calls with sound? The same held-out recordings, the same assumed caller (notices 80% of clear
mistakes; answers a question about one letter correctly and always uses the words offered), once with text drawn from pools and once with real sound.
usage: NOTICE=0.8 python -m evals.sound_vs_sim held"""
import sys, zlib, numpy as np
from evals.simulate import World, Caller
from evals.first_hearing import boot
from evals.calls import NOTICE, kept
if __name__ == "__main__":
    which = sys.argv[1]; S = kept(which)
    W = World("parakeet", which=which, second="whisper"); I = {it["u"]["id"]: it for it in W.items}; C = Caller(notice=NOTICE, cues=1, which_ok=1); bad = lambda r: r["status"] not in ("unresolved", "stuck") and not r["right"]
    G = {}
    for kind in ("letters", "digits", "mixed"):
        for pol in ("readback", "second+ask"):
            L = {r["id"]: r for r in S if r["kind"] == kind and r["policy"] == pol}
            if not L: continue
            M = {i: [W.run(I[i], pol, C, np.random.default_rng([7, k, zlib.crc32(i.encode())]), use_list=True, know_length=True) for k in range(40)] for i in L}
            G[kind, pol] = {i: (L[i]["spk"], bad(L[i])) for i in L}; spk = [(L[i]["spk"], bad(L[i]) - np.mean([bad(m) for m in M[i]])) for i in L]; lo, hi = 100 * boot(spk); wlo, whi = 100 * boot(list(G[kind, pol].values()))
            print(f"{kind:8}{pol:11}{len(L):4} recordings: with sound {100*np.mean([bad(r) for r in L.values()]):4.1f} wrong per 100 [{wlo:.0f}-{whi:.0f}], simulated {100*np.mean([bad(m) for x in M.values() for m in x]):4.1f} (gap [{lo:+.1f} to {hi:+.1f}]); "
                  f"given up {100*np.mean([r['status'] in ('unresolved', 'stuck') for r in L.values()]):.1f} and {100*np.mean([m['status'] == 'unresolved' for x in M.values() for m in x]):.1f}; {np.mean([r['sec'] for r in L.values()]):.1f} s and {np.mean([m['sec'] for x in M.values() for m in x]):.1f} s")
        a, b = G.get((kind, "readback")), G.get((kind, "second+ask"))
        if a and b: ids = sorted(a.keys() & b.keys()); d = [(a[i][0], int(b[i][1]) - int(a[i][1])) for i in ids]; lo, hi = 100 * boot(d); print(f"{kind:8}second+ask against read-back, with sound: {100*np.mean([x for _, x in d]):+.1f} per 100 [{lo:+.1f} to {hi:+.1f}], {len(ids)} recordings")
