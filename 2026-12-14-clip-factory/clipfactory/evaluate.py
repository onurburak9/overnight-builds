"""Benchmark: recall@K (IoU >= 0.3), precision, decoy hits, boundary safety and WER.

Usage: python -m clipfactory.evaluate BENCH_DIR [A B C D] -> prints a table, writes results.json
"""
from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

from . import score as S

IOU_HIT = 0.3


def iou(a, b):
    inter = max(0.0, min(a["end"], b["end"]) - max(a["start"], b["start"]))
    union = max(a["end"], b["end"]) - min(a["start"], b["start"])
    return inter / union if union > 0 else 0.0


def hits(clips, labels, thr=IOU_HIT):
    """Labels matched one-to-one (greedy by IoU) to clips with IoU >= thr."""
    pairs = sorted(((iou(c, l), ci, li) for ci, c in enumerate(clips) for li, l in enumerate(labels)), reverse=True)
    used_c, used_l = set(), set()
    for v, ci, li in pairs:
        if v < thr:
            break
        if ci in used_c or li in used_l:
            continue
        used_c.add(ci)
        used_l.add(li)
    return [li in used_l for li in range(len(labels))]


def precision(clips, labels):
    tot = sum(c["end"] - c["start"] for c in clips) or 1
    inside = 0.0
    for c in clips:
        # seconds of c inside the union of labels
        ivs = sorted((max(c["start"], l["start"]), min(c["end"], l["end"])) for l in labels)
        cur_s = cur_e = None
        for s, e in ivs:
            if e <= s:
                continue
            if cur_e is None or s > cur_e:
                if cur_e is not None:
                    inside += cur_e - cur_s
                cur_s, cur_e = s, e
            else:
                cur_e = max(cur_e, e)
        if cur_e is not None:
            inside += cur_e - cur_s
    return inside / tot


def boundary_violations(clips, lines, tol=0.05):
    bad = 0
    for c in clips:
        for t in (c["start"], c["end"]):
            if any(l["start"] + tol < t < l["end"] - tol for l in lines):
                bad += 1
    return bad


def _norm_words(t):
    return re.findall(r"[a-z0-9']+", t.lower().replace("-", " "))


def wer(ref_text, hyp_text):
    r, h = _norm_words(ref_text), _norm_words(hyp_text)
    prev = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        cur = [i] + [0] * len(h)
        for j in range(1, len(h) + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r[i - 1] != h[j - 1]))
        prev = cur
    return prev[-1] / max(len(r), 1)


def bootstrap_ci(flags, n=2000, seed=0):
    rng = random.Random(seed)
    if not flags:
        return (0.0, 0.0)
    vals = sorted(sum(rng.choice(flags) for _ in flags) / len(flags) for _ in range(n))
    return (vals[int(0.025 * n)], vals[int(0.975 * n) - 1])


def paired_cluster_ci(a, b, n=4000, seed=0):
    """95% CI of mean(a - b) over labels, resampling streams and then labels inside each stream.
    a, b: {stream: [hit flags]} for the same labels."""
    rng = random.Random(seed)
    ids = sorted(a)
    if not ids:
        return (0.0, 0.0)
    vals = []
    for _ in range(n):
        tot = cnt = 0
        for sid in rng.choices(ids, k=len(ids)):
            fa, fb = a[sid], b[sid]
            for i in rng.choices(range(len(fa)), k=len(fa)) if fa else []:
                tot += fa[i] - fb[i]
                cnt += 1
        vals.append(tot / cnt if cnt else 0.0)
    vals.sort()
    return (round(vals[int(0.025 * n)], 3), round(vals[int(0.975 * n) - 1], 3))


def random_baseline(windows, durations, seed):
    """Length-matched random picks: one random window per factory clip, of similar duration."""
    rng = random.Random(seed)
    chosen = []
    for d in durations:
        pool = [w for w in windows if abs((w["end"] - w["start"]) - d) <= 4
                and all(w["end"] + 3 <= c["start"] or w["start"] >= c["end"] + 3 for c in chosen)]
        if pool:
            chosen.append(rng.choice(pool))
    return chosen


def evaluate_stream(transcript, truth, k=None, weights=None, edge_ok=None):
    """weights=None means the FROZEN default (score.DEFAULT_WEIGHTS), unlike score.rank and the CLI, where None
    means TUNED_WEIGHTS. Pass --weights to evaluate anything else (review fix, Dec 15)."""
    segs = transcript["segments"]
    labels = truth["highlights"]
    k = k or len(labels)
    wins = S.featurize(segs, S.make_windows(segs))
    out = {}
    for mode in ("text", "all"):
        S.score(wins, weights, mode)
        clips = [dict(c) for c in S.pick(wins, k, edge_ok=edge_ok)]
        out[f"factory_{mode}"] = clips
    durations = [c["end"] - c["start"] for c in out["factory_text"]]
    # structure-only baseline (v5): clip length near 35 s plus share of time in long segments; no words used
    for w in wins:
        w["_b"] = w["f"]["length"] + w["f"]["sustained"]
    out["structure_only"] = [dict(c) for c in S.pick(wins, k, key="_b")]
    for name, key in (("loudness_only", "loudness"), ("hook_only", "hook")):
        for w in wins:
            w["_b"] = w["raw"][key]
        out[name] = [dict(c) for c in S.pick(wins, k, key="_b")]
        # v9 (review fix): length-matched versions, picking only among 25-45 s windows (labels average ~30 s)
        out[name + "_25_45"] = [dict(c) for c in S.pick([w for w in wins if 25 <= w["end"] - w["start"] <= 45], k, key="_b")]
    rnd = [random_baseline(wins, durations, s) for s in range(100)]
    rnd_hits_total = sum(sum(hits(c, labels)) for c in rnd) / 100
    res = {}
    for name, clips in out.items():
        res[name] = {"hits": hits(clips, labels), "hits_iou50": hits(clips, labels, 0.5), "precision": precision(clips, labels),
                     "decoy_hits": sum(hits(clips, truth["decoys"])), "boundary_bad": boundary_violations(clips, truth.get("sentences") or truth["lines"]),
                     "boundary_bad_lines": boundary_violations(clips, truth["lines"]),
                     "clips": [{"start": c["start"], "end": c["end"], "score": c.get("score")} for c in clips]}
    res["random_100"] = {"hits_mean": rnd_hits_total, "recall_mean": sum(sum(hits(c, labels)) for c in rnd) / (100 * len(labels)),
                         "precision_mean": sum(precision(c, labels) for c in rnd) / 100,
                         "decoy_hits_mean": sum(sum(hits(c, truth["decoys"])) for c in rnd) / 100}
    ref = " ".join(l["text"] for l in truth["lines"])
    hyp = " ".join(s["text"] for s in segs)
    res["wer"] = wer(ref, hyp)
    return res


def main(argv=None, weights=None, transcript_name="transcript.json", out_name="results.json"):
    argv = list(argv or sys.argv[1:])
    if "--tr" in argv:  # e.g. --tr transcript_rs.json (resegmented)
        n = argv.index("--tr")
        transcript_name = argv[n + 1]
        del argv[n:n + 2]
    if "--weights" in argv:  # a tune.py output file
        n = argv.index("--weights")
        weights = json.loads(Path(argv[n + 1]).read_text())["weights"]
        del argv[n:n + 2]
    if "--out" in argv:
        n = argv.index("--out")
        out_name = argv[n + 1]
        del argv[n:n + 2]
    edges = "--edges" in argv  # check clip edges by decoding neighbouring segments together (needs stream.wav)
    if edges:
        argv.remove("--edges")
        from .edges import EdgeChecker
        from .ingest import load_audio, load_whisper
        rec = load_whisper()
    bench = Path(argv[0])
    ids = argv[1:] or ["A", "B", "C", "D"]
    per = {}
    for sid in ids:
        tr = json.loads((bench / sid / transcript_name).read_text())
        truth = json.loads((bench / sid / "truth.json").read_text())
        ec = EdgeChecker(tr["segments"], load_audio(bench / sid / "stream.wav"), rec).ok_after if edges else None
        per[sid] = evaluate_stream(tr, truth, weights=weights, edge_ok=ec)
    names = ["factory_text", "factory_all", "structure_only", "hook_only", "loudness_only", "hook_only_25_45", "loudness_only_25_45"]
    summary = {}
    for n in names:
        flags = [h for sid in ids for h in per[sid][n]["hits"]]
        strict = [h for sid in ids for h in per[sid][n]["hits_iou50"]]
        split = {sid: f"{sum(per[sid][n]['hits'])}/{len(per[sid][n]['hits'])}" for sid in ids}
        summary[n] = {"recall": sum(flags) / len(flags), "ci95": bootstrap_ci(flags),
                      "recall_iou50": sum(strict) / len(strict), "per_stream": split,
                      "precision": sum(per[s][n]["precision"] for s in ids) / len(ids),
                      "decoy_hits": sum(per[s][n]["decoy_hits"] for s in ids),
                      "boundary_bad": sum(per[s][n]["boundary_bad"] for s in ids),
                      "boundary_bad_lines": sum(per[s][n]["boundary_bad_lines"] for s in ids)}
    # v9 (review fix): paired, stream-clustered bootstrap of factory_text minus structure_only (resample streams, then
    # labels inside each), because labels in one stream compete for the same K picks and there are only 4 streams
    summary["factory_minus_structure_ci95"] = paired_cluster_ci(
        {s: per[s]["factory_text"]["hits"] for s in ids}, {s: per[s]["structure_only"]["hits"] for s in ids})
    summary["random_100"] = {k: sum(per[s]["random_100"][k] for s in ids) / len(ids)
                             for k in ("recall_mean", "precision_mean", "decoy_hits_mean")}
    # pooled over all labels, the same way method recall is (the mean above is per stream)
    summary["random_100"]["recall_pooled"] = sum(per[s]["random_100"]["hits_mean"] for s in ids) / sum(
        len(per[s]["factory_text"]["hits"]) for s in ids)
    summary["wer"] = {s: round(per[s]["wer"], 4) for s in ids}
    print(f"{'method':16} recall  ci95          iou50 precision decoys boundary_bad per_stream")
    for n in names:
        r = summary[n]
        print(f"{n:16} {r['recall']:.2f}   [{r['ci95'][0]:.2f}, {r['ci95'][1]:.2f}]   {r['recall_iou50']:.2f}  {r['precision']:.2f}"
              f"      {r['decoy_hits']:3d}    {r['boundary_bad']}  {' '.join(f'{k}:{v}' for k, v in r['per_stream'].items())}")
    r = summary["random_100"]
    print(f"{'random (100)':16} {r['recall_mean']:.2f}                 {r['precision_mean']:.2f}      {r['decoy_hits_mean']:.1f}")
    print("random pooled", round(summary["random_100"]["recall_pooled"], 3), " factory_text minus structure_only, 95% CI (stream-clustered):",
          summary["factory_minus_structure_ci95"])
    print("WER", summary["wer"])
    (bench / out_name).write_text(json.dumps({"summary": summary, "per_stream": per, "weights": weights,
                                              "transcript": transcript_name}, indent=1))
    return summary


if __name__ == "__main__":
    main()
