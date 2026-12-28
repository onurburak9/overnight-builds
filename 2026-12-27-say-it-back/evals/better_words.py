"""Are there better example words than the ones picked for the letters that went wrong in whole calls (B, P, V, Z, D, E)? Development voices only.
Scored as the caller's answer to a question about one letter: right letter out of the rules, whatever the word, so new words are not helped by the word list.
"plain" = the letter itself was written right; "word" = the word was written right, which is enough once the word is on the list.
usage: better_words.py [first_voice] [voices] [Z=zebra,zipper ...]"""
import sys, json, re, zlib, numpy as np
from multiprocessing import Pool
W = {"Z": "zebra Zulu zoo zero Zurich zipper zigzag zucchini", "B": "boy bravo Boston banana baseball butter Barbara basketball", "V": "Virginia Victor violin Vegas vanilla volcano Vermont video",
     "P": "Peter papa pizza Paris pepper pumpkin Portland pencil", "D": "delta David Denver Dallas dolphin December doctor dinner", "E": "Edward echo elephant eleven Egypt energy engine"}
if len(sys.argv) > 3: W = {l.split("=")[0]: l.split("=")[1].replace(",", " ") for l in sys.argv[3:]}
def run(a):
    sysname, v = a
    from evals import stt, phone; from evals.replies import tts
    T = tts(); rec = stt.make(sysname, 1); out = []; sid = zlib.crc32(f"v{v}".encode()) % 904
    for c, ws in W.items():
        for w in ws.split():
            a = T.generate(f"{c} as in {w}.", sid=sid, speed=1.0); x = np.asarray(a.samples, np.float32); x = x / (np.sqrt(np.mean(x**2)) + 1e-6) * 0.06; z = np.zeros(a.sample_rate // 2, np.float32)
            t = stt.run(rec, phone.channel(np.concatenate([z, x, z]), a.sample_rate, np.random.default_rng([v, ord(c)]), noise_db=-45))["text"]
            out.append(dict(rec=sysname, letter=c, word=w, voice=v, text=t, w=w.lower() in re.sub(r"[^a-z ]", "", t.lower()).split(), l=re.match(rf"\W*{c}\b", t, re.I) is not None))
    return out
if __name__ == "__main__":
    v0, n = (list(map(int, sys.argv[1:3])) + [0, 10])[:2] if len(sys.argv) > 1 else (0, 10)
    with Pool(4) as p: R = []; [(R.extend(L), print(len(R), end=" ", file=sys.stderr, flush=True)) for L in p.imap_unordered(run, [(s, v) for s in ("parakeet", "whisper") for v in range(v0, v0 + n)])]
    json.dump(R, open(f"results/better_words_{v0}.json", "w"), indent=0)
    for c, ws in W.items():
        rows = [(w, *[sum(r[k] for r in R if r["rec"] == s and r["letter"] == c and r["word"] == w) for s in ("parakeet", "whisper") for k in ("w", "l")]) for w in ws.split()]
        print(c, "  ".join(f"{w} {a}/{b}" for w, a, _, b, _ in sorted(rows, key=lambda r: -r[1] - r[3])), "   letter itself", sum(r[2] for r in rows), sum(r[4] for r in rows), "of", n * len(rows))
