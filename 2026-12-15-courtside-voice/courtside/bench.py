"""End-to-end benchmark: stream -> VAD -> ASR -> parser -> game, against the labelled script.

python -m courtside.bench [--systems whisper,zip,zip_hw] [--conds clean,gym10,gym5] [--parser courtside.parser]
Writes results/stream_<parser>_<system>_<game>_<cond>.json and a summary table.
"""
from __future__ import annotations
import argparse, importlib, json, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from .audio import read_wav, SR
from .score_text import load_roster, ROOT, label_key, ev_key
from .score_game import load_games, label_event, final_keys
from .game import Game, STATS
from . import asr

import os
AUD = Path(os.environ.get("CV_AUDIO", "/tmp/cv_audio"))
STREAMS = os.environ.get("CV_STREAMS", "streams")   # results/<STREAMS>/ (held-out runs: streams_heldout)


def assign(segs, timeline):
    """Map each VAD segment to the timeline line it overlaps most (or None)."""
    out = []
    for st, en, _, _ in segs:
        best, bo = None, 0.0
        for t in timeline:
            o = min(en, t["end"]) - max(st, t["start"])
            if o > bo:
                best, bo = t["i"], o
        out.append(best)
    return out


def run_one(args):
    system, game, cond, parser_mod, hw_score, vad = args
    roster = load_roster()
    names = [p.name for p in roster.players]
    rec = asr.make(system, names, hw_score=hw_score)
    low = []   # loop guard (vad["guard"]): boost-1.0 recognizer, made on the first loop
    from .loop_guard import has_loop
    _m = importlib.import_module(parser_mod); P = getattr(_m, "Snapper", None)(roster) if hasattr(_m, "Snapper") else _m.Parser(roster)
    g = next(x for x in load_games() if x["game"] == game)
    tl = json.loads((AUD / f"{game}_timeline.json").read_text())
    a, _ = read_wav(AUD / f"{game}_{cond}.wav")
    if vad.get("ptt"):
        # push-to-talk: the keeper holds a button while calling (0.15 s slack each side); chatter is never captured
        segs = [(max(0.0, t["start"] - 0.15), t["end"] + 0.15, None, t["end"] + 0.15) for t in tl if not t["chatter"]]
        if vad.get("jitter"):
            # human button (3:17 run): the press lands 0.1 s early to 0.4 s late, the release 0.1 s early to 0.3 s late
            # (seeded per game), so push-to-talk is no longer the exact call times
            jr = np.random.default_rng(1000 + int(game[1:]))
            segs = []
            for t in tl:
                if t["chatter"]:
                    continue
                st = max(0.0, t["start"] + jr.uniform(-0.1, 0.4)); en = max(st + 0.2, t["end"] + jr.uniform(-0.1, 0.3))
                if vad.get("buffer"):   # the app keeps a rolling buffer and adds the 0.5 s before the press
                    st = max(0.0, st - float(os.environ.get("CV_PTT_BUF", "0.5")))
                segs.append((st, en, None, en))
    elif vad.get("auto"):
        # noise-aware: a crowd keeps the stock VAD on; measure it on the first 60 s, then pick a setting
        from .auto_vad import LIMIT
        first = asr.vad_segments(a[: 60 * SR])
        share = sum(e - s for s, e, _, _ in first) / (min(len(a), 60 * SR) / SR)
        causal = bool(vad.get("causal"))
        vad = {"auto": True, "share": round(share, 3), "picked": "gym" if share > LIMIT else "stock", **({"guard": True} if vad.get("guard") else {}),
               **({"causal": True} if causal else {})}
        gym = {"threshold": 0.7, "min_silence": 0.2, "max_speech": 3.0} if share > LIMIT else {}
        if causal and gym:
            # causal (3:17 run): the stock VAD runs for the first 60 s while the share is measured; the gym setting starts at
            # the first stock-segment boundary after 60 s, so no piece is cut twice and nothing uses audio from the future
            first = asr.vad_segments(a[: min(len(a), 75 * SR)])
            keep = [x for x in first if x[0] < 60.0]
            cut = keep[-1][1] if keep else 60.0
            rest = asr.vad_segments(a[int(cut * SR):], **gym)
            segs = keep + [(st + cut, en + cut, smp, em + cut) for st, en, smp, em in rest]
        else:
            segs = asr.vad_segments(a, **gym)
    else:
        segs = asr.vad_segments(a, **{k: v for k, v in vad.items() if k in ("threshold", "min_silence", "max_speech")})
    owner = assign(segs, tl)
    hyp = Game(roster)
    seg_rows = []
    seg_ev = []   # parsed Event objects, parallel to seg_rows
    for (st, en, _, emit), li in zip(segs, owner):
        pre, post = (0.0, 0.0) if vad.get("tight") else (0.25, 0.1)   # tight: push-to-talk window only, no extra pre-roll
        x = a[max(0, int((st - pre) * SR)): int((en + post) * SR)]
        text, dt = asr.decode(rec, x, pad=0.2)
        if vad.get("guard") and has_loop(text):   # loop guard: boost 1.0, then no boost, while the text loops
            if not low:
                low.append(asr.make(system, names, hw_score=1.0))
            text, dt2 = asr.decode(low[0], x, pad=0.2); dt += dt2
            if has_loop(text) and system.startswith("parakeet"):
                if len(low) < 2:
                    low.append(asr.make("parakeet", names))
                text, dt2 = asr.decode(low[1], x, pad=0.2); dt += dt2
        e = P.parse(text)
        seg_ev.append(e)
        hyp.apply(e)
        seg_rows.append({"start": round(st, 2), "end": round(en, 2), "line": li, "text": text, "decode_s": round(dt, 3),
                         "latency_s": round(emit - en + dt, 3), "event": e.to_dict()})
    truth = Game(roster)
    for ln in g["lines"]:
        truth.apply(label_event(ln["label"], roster))
    # per truth line: text heard = segments assigned to it
    per_line = []
    for i, ln in enumerate(g["lines"]):
        txt = " ".join(r["text"] for r in seg_rows if r["line"] == i)
        e = P.parse(txt)
        # live view (3:17 run): what the keeper's log actually shows for this line = the events its own segments logged,
        # each parsed alone. Right only if exactly one event was logged and it is the labelled one.
        evs = [ev for r, ev in zip(seg_rows, seg_ev) if r["line"] == i and r["event"]["kind"] != "none"]
        live_ok = (len(evs) == 1 and ev_key(evs[0]) == label_key(ln["label"])) if ln["label"]["kind"] != "none" else not evs
        per_line.append({"ref": ln["text"], "hyp": txt, "ok": ev_key(e) == label_key(ln["label"]), "live_ok": live_ok, "kind": ln["label"]["kind"],
                         "player": ln["label"].get("player"), "event": e.to_dict(), "label": ln["label"]})
    T, H = final_keys(truth), final_keys(hyp)
    tp = sum((T & H).values())
    tb, hb = truth.box(), hyp.box()
    chatter_s = sum(t["end"] - t["start"] for t in tl if t["chatter"])
    calls = [p for p in per_line if p["kind"] != "none"]
    false_ev = sum(1 for r in seg_rows if r["event"]["kind"] not in ("none",)
                   and (r["line"] is None or g["lines"][r["line"]]["label"]["kind"] == "none"))
    logged = [r for r in seg_rows if r["event"]["kind"] != "none"]
    flagged = [r for r in logged if r["event"]["confidence"] < 0.75]
    res = {"system": system, "game": game, "cond": cond, "parser": parser_mod, "hw_score": hw_score,
           "vad": vad, "minutes": len(a) / SR / 60, "segments": len(segs),
           "call_acc": sum(p["ok"] for p in calls) / len(calls),
           "live_acc": sum(p["live_ok"] for p in calls) / len(calls),
           "chatter_ignored": sum(p["ok"] for p in per_line if p["kind"] == "none") / max(1, len(per_line) - len(calls)),
           "precision": tp / max(1, sum(H.values())), "recall": tp / max(1, sum(T.values())),
           "box_cells_wrong": sum(1 for p in tb for s in STATS if tb[p][s] != hb[p][s]),
           "score_true": truth.score(), "score_hyp": hyp.score(),
           "false_events": false_ev, "false_per_min": false_ev / (len(a) / SR / 60),
           "latency_p50": float(np.median([r["latency_s"] for r in logged])) if logged else None,
           "latency_p90": float(np.percentile([r["latency_s"] for r in logged], 90)) if logged else None,
           "flagged_share": len(flagged) / max(1, len(logged)),
           "segments_rows": seg_rows, "per_line": per_line}
    out = ROOT / "results" / STREAMS
    out.mkdir(parents=True, exist_ok=True)
    tag = f"{parser_mod.split('.')[-1]}_{system}_{game}_{cond}" + (f"_hw{hw_score:g}" if system.endswith("hw") and hw_score != 2.0 else "") + (
        (("_ptt_human_buf" if vad.get("buffer") else "_ptt_human") if vad.get("jitter") else "_ptt_tight" if vad.get("tight") else "_ptt") if vad.get("ptt") else ("_vadautocausal" if vad.get("causal") else "_vadauto") if vad.get("auto") else f"_vad{vad['threshold']:g}-{vad['min_silence']:g}-{vad['max_speech']:g}" if "threshold" in vad else "") + ("_guard" if vad.get("guard") else "")
    (out / f"{tag}.json").write_text(json.dumps(res, indent=1))
    return {k: v for k, v in res.items() if k not in ("segments_rows", "per_line")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--systems", default="whisper,zip,zip_hw")
    ap.add_argument("--conds", default="clean,gym10,gym5")
    ap.add_argument("--games", default="g1,g2,g3")
    ap.add_argument("--parser", default="courtside.parser")
    ap.add_argument("--hw-score", type=float, default=2.0)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--vad", default="", help="threshold,min_silence,max_speech e.g. 0.7,0.2,3 (default: 0.5,0.3,8), ptt for push-to-talk segments, or auto (noise-aware)")
    ap.add_argument("--guard", action="store_true", help="loop guard: re-decode at boost 1.0 when the text repeats a word 3+ times")
    a = ap.parse_args()
    vad = {"ptt": True} if a.vad == "ptt" else {"ptt": True, "tight": True} if a.vad == "ptt_tight" else {"ptt": True, "tight": True, "jitter": True} if a.vad == "ptt_human" else {"ptt": True, "tight": True, "jitter": True, "buffer": True} if a.vad == "ptt_human_buf" else {"auto": True} if a.vad == "auto" else {"auto": True, "causal": True} if a.vad == "auto_causal" else dict(zip(("threshold", "min_silence", "max_speech"), map(float, a.vad.split(",")))) if a.vad else {}
    if a.guard:
        vad = {**vad, "guard": True}
    jobs = [(s, g, c, a.parser, a.hw_score, vad) for s in a.systems.split(",") for g in a.games.split(",") for c in a.conds.split(",")]
    t0 = time.time()
    with ProcessPoolExecutor(a.jobs) as ex:
        for r in ex.map(run_one, jobs):
            print(json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()}), flush=True)
    print("took", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
