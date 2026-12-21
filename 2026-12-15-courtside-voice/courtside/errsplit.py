"""Split stream call errors into ASR-caused vs parser-caused, and report word error rate.

For every call line in a stream result: the same parser reads the reference text (what was said).
- ok: right event from ASR text.
- asr: parser gets the reference right, but not the ASR text (the words heard were wrong or missing).
- parser: parser is wrong even on the reference text (grammar gap).
- missed: VAD/ASR produced no text for the line at all (a subset of asr).
python -m courtside.errsplit [glob]   (reads results/streams/*.json)
"""
from __future__ import annotations
import collections, importlib, json, sys
from .score_text import ROOT, load_roster, label_key, ev_key
from .parser import normalize


def wer_counts(ref: str, hyp: str):
    r, h = normalize(ref).split(), normalize(hyp).split()
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)], len(r)


def split_file(res: dict, parser) -> dict:
    c = collections.Counter()
    errs = words = 0
    name_wrong = 0
    for p in res["per_line"]:
        if p["kind"] == "none":
            continue
        e, n = wer_counts(p["ref"], p["hyp"])
        errs += e; words += n
        ref_ok = ev_key(parser.parse(p["ref"])) == label_key(p["label"])
        if p["ok"]:
            c["ok"] += 1
        elif not ref_ok:
            c["parser"] += 1
        else:
            c["asr"] += 1
            if not p["hyp"].strip():
                c["missed"] += 1
            elif p["event"].get("kind") == p["label"]["kind"] and p["event"].get("player") != p["label"].get("player"):
                name_wrong += 1
    c["asr_wrong_player"] = name_wrong
    c["calls"] = sum(v for k, v in c.items() if k in ("ok", "parser", "asr"))
    c["wer"] = errs / max(1, words)
    return c


def main(pattern="*.json"):
    roster = load_roster()
    agg = collections.defaultdict(collections.Counter)
    for f in sorted((ROOT / "results/streams").glob(pattern)):
        r = json.loads(f.read_text())
        m = importlib.import_module(r["parser"])
        P = m.Snapper(roster) if hasattr(m, "Snapper") else m.Parser(roster)
        c = split_file(r, P)
        v = r.get("vad") or {}
        k = (r["parser"].split(".")[-1], r["system"], r["cond"], r.get("hw_score", 2.0), "ptt" if v.get("ptt") else "auto" if v.get("auto") else "/".join(f"{v[x]:g}" for x in ("threshold", "min_silence", "max_speech")) if v else "0.5/0.3/8")
        w = c.pop("wer"); agg[k].update(c); agg[k]["wer_sum"] += w; agg[k]["n"] += 1
    print("parser | system | cond | hw | vad | calls | ok | asr_err | of_which_no_text | of_which_wrong_player | parser_err | WER")
    for (p, s, cnd, h, vt), c in sorted(agg.items()):
        n = c["calls"]
        print(f"{p} | {s} | {cnd} | {h:g} | {vt} | {n} | {c['ok']/n:.0%} | {c['asr']/n:.0%} | {c['missed']/n:.0%} | "
              f"{c['asr_wrong_player']/n:.0%} | {c['parser']/n:.0%} | {c['wer_sum']/c['n']:.0%}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "*.json")
