"""Score your own speech-to-text on your own calls. Nothing leaves your machine.

    python -m evals.my_calls calls.csv

calls.csv needs a header with: truth, text        what the caller really said (ABC123) and what your speech-to-text wrote
optional columns:              kind               name, code or digits (guessed from truth when missing)
                               line               any label to compare, such as G722 and PCMU
                               text2              what a second speech-to-text wrote for the same audio: shows when a read-back can be skipped.
                                                  With text2, rows without truth still count (give them a kind), and the rows to listen to are listed
                               wav                a 16-bit mono file; used when text is empty, written down with Parakeet here
Words are turned into characters by this project's rules, so a few mistakes may be the rules' and not your speech-to-text's.
Prints: how often each kind is fully right per line, the letters that get swapped, and what a read-back would have to catch."""
import csv, sys, wave, collections, unicodedata, numpy as np
from evals.align import align
from sayback.flow import CUES
from sayback.spoken import cue_words, parse

def load(path):
    out = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        R = csv.DictReader(f)
        if not {"truth"} <= set(R.fieldnames or []) and not {"text", "text2"} <= set(R.fieldnames or []) or not {"text", "wav"} & set(R.fieldnames): sys.exit("calls.csv needs the columns truth and text (or wav)")
        for n, r in enumerate(R, 2):
            t = "".join(c for c in unicodedata.normalize("NFKD", (r.get("truth") or "").upper()) if c.isalnum() and c.isascii())
            two = (r.get("text2") or "").strip()
            if not t and not (two and (r.get("kind") or "").strip()): print(f"line {n}: no truth (and no kind with a text2), skipped"); continue
            kind = (r.get("kind") or "").strip().lower() or ("digits" if t.isdigit() else "name" if t.isalpha() else "code")
            if kind not in ("name", "code", "digits"): print(f"line {n}: kind {kind!r} is not name, code or digits, skipped"); continue
            out.append(dict(truth=t, kind=kind, row=n, line=(r.get("line") or "all").strip(), text=(r.get("text") or "").strip(), text2=two if "text2" in R.fieldnames else None, wav=(r.get("wav") or "").strip()))
    return out

def heard(text, kind):
    if kind == "digits": return "".join("0" if c == "O" else c for c in parse(text, False) if c.isdigit() or c == "O")
    return cue_words(text, CUES) or parse(text)

def interval(k, n):
    """95% Wilson interval for k of n, in percent."""
    if not n: return 0, 100
    z, p = 1.96, k / n; m = (p + z*z/2/n) / (1 + z*z/n); h = z * ((p*(1-p)/n + z*z/4/n/n) ** .5) / (1 + z*z/n); return 100*(m-h), 100*(m+h)

def report(rows):
    G = collections.defaultdict(list); swaps = collections.Counter(); L = ["kind    line        right          per 100 characters"]
    for r in rows:
        if not r["truth"]: continue
        h = heard(r["text"], r["kind"])
        if r["kind"] == "digits" and len(r["truth"]) == 11 and r["truth"][0] == "1" and h == r["truth"][1:]: h = r["truth"]         # +1 left out
        ops = align(r["truth"], h); G[r["kind"], r["line"]].append((h == r["truth"], collections.Counter(o for o, _, _ in ops)))
        swaps.update(f"{r['truth'][i]}>{h[j]}" for o, i, j in ops if o == "swap")
    for (k, l), v in sorted(G.items()):
        ok, n = sum(x for x, _ in v), len(v); lo, hi = interval(ok, n); c = sum((x for _, x in v), collections.Counter()); t = max(1, c["ok"] + c["swap"] + c["drop"])
        L.append(f"{k:7} {l:10} {ok:3}/{n:<3} {100*ok/n:3.0f}% [{lo:.0f}-{hi:.0f}]  swapped {100*c['swap']/t:.1f}, lost {100*c['drop']/t:.1f}, added {100*c['extra']/t:.1f}")
    if swaps: L.append("most swapped (said>written): " + ", ".join(f"{a} {b}" for a, b in swaps.most_common(12)))
    return "\n".join(L)

def two(rows):
    """Where two recognisers agree, and whether that was right. Read-backs can go only for values you know to be complete."""
    G = collections.defaultdict(list); L = ["", "two recognisers    agree          of those, right"]; look = []
    for r in rows:
        if r["text2"] is None: continue
        a, b = heard(r["text"], r["kind"]), heard(r["text2"], r["kind"]); same = bool(a) and a == b
        right = None if not r["truth"] else a == r["truth"] or r["kind"] == "digits" and "1" + a == r["truth"]
        G[r["kind"], r["line"]].append((same, right))
        if not same and not r["truth"] or same and right is False: look.append(f"  line {r['row']}: {a or '-'} / {b or '-'}" + (f", really {r['truth']}" if r["truth"] else ""))
    if not G: return ""
    for (k, l), v in sorted(G.items()):
        n, s = len(v), sum(x for x, _ in v); T = [y for x, y in v if x and y is not None]; lo, _ = interval(sum(T), len(T))
        L.append(f"{k:7} {l:10} {s:3}/{n:<3} {100*s/n:3.0f}%   " + (f"{sum(T)}/{len(T)}; at least {lo:.0f} in 100 with 95% confidence" if T else "they never agreed" if not s else "no truth given for these"))
    if look: L += ["worth listening to (both wrong together, or no truth and they differ):", *look[:20]] + ([f"  and {len(look) - 20} more"] if len(look) > 20 else [])
    return "\n".join(L)

def main(path):
    rows = load(path); need = [r for r in rows if not r["text"] and r["wav"]]
    if need:
        from evals import stt, phone; rec = stt.make("parakeet", 2)
        for r in need:
            with wave.open(r["wav"]) as w:
                if w.getsampwidth() != 2 or w.getnchannels() != 1: sys.exit(f"{r['wav']}: needs to be 16-bit mono")
                x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768; sr = w.getframerate()
            r["text"] = stt.run(rec, phone.resample(x, sr, 16000))["text"]
    empty = [r["row"] for r in rows if not r["text"]]
    if empty: print(f"{len(empty)} rows have nothing written (counted as wrong): lines {', '.join(map(str, empty[:10]))}")
    print(report(rows) + two(rows).replace("\n", "\n\n", 1))

if __name__ == "__main__": main(sys.argv[1]) if len(sys.argv) > 1 else print(__doc__)
