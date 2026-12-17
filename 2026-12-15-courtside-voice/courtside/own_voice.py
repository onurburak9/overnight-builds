"""Own-voice kit: get a real-voice number for Courtside Voice from your own recordings.

    python -m courtside.own_voice card [--n 30] [--out card.json]   prints a numbered card of calls to read aloud
    python -m courtside.own_voice score <dir> [--card card.json]      scores <dir>/01.wav, 02.wav, ... against the card

Record one file per card line (wav, flac or ogg; any sample rate or bit depth, mono or stereo;
convert phone m4a first, e.g. ffmpeg -i 01.m4a 01.wav), named by its number (01.wav, 02.wav ...), ideally
as you would on a bench: phone in hand, a normal calling voice, room noise is fine. Each file is treated like a
push-to-talk press: the whole file goes to the speech model. Scoring uses the night's best setup (Parakeet with
roster names boosted at 1.5, re-decoded at 1.0, then without boost, while the text loops on a word, + snap v2) and prints call accuracy, word error rate and every miss.
"""
from __future__ import annotations
import argparse, collections, json, random
from pathlib import Path
import numpy as np
from .audio import read_wav, resample, SR
from .score_text import ROOT, load_roster, label_key, ev_key
from .errsplit import wer_counts

SKIP = {"none"}   # chatter lines are not calls


def make_card(n: int = 30, seed: int = 5) -> list[dict]:
    """A deterministic mix of call types from the blind calls, covering every roster name at least once where possible."""
    rows = [json.loads(l) for l in open(ROOT / "data/blind/calls.jsonl")]
    rows = [r for r in rows if r["label"]["kind"] not in SKIP]
    rng = random.Random(seed)
    rng.shuffle(rows)
    names = [p.name for p in load_roster().players]
    pick, seen = [], set()
    for nm in names:                       # one call per name first
        for r in rows:
            if r["label"].get("player") == nm and r not in pick:
                pick.append(r); seen.add(r["label"]["kind"]); break
    by_kind = collections.defaultdict(list)
    for r in rows:
        if r not in pick:
            by_kind[r["label"]["kind"]].append(r)
    while len(pick) < n and any(by_kind.values()):   # then round-robin over kinds
        for k in sorted(by_kind, key=lambda k: (k in seen, k)):
            if by_kind[k] and len(pick) < n:
                pick.append(by_kind[k].pop()); seen.add(k)
    pick = pick[:n]
    return [{"n": i + 1, "id": r["id"], "text": r["text"], "label": r["label"]} for i, r in enumerate(pick)]


def load_audio(path: Path) -> np.ndarray:
    """wav/flac/ogg of any sample rate, bit depth and channel count (soundfile); plain 16-bit wav without it."""
    try:
        import soundfile as sf
        a, sr = sf.read(str(path), dtype="float32", always_2d=False)
    except ImportError:
        a, sr = read_wav(path)
    a = np.asarray(a, np.float32)
    if a.ndim > 1:
        a = a.mean(axis=1)
    return resample(a, sr)


def score_dir(d: Path, card: list[dict], parse, transcribe) -> dict:
    """parse(text) -> Event; transcribe(samples) -> text. Returns totals and per-line rows."""
    rows, ok, errs, words, missing = [], 0, 0, 0, []
    for c in card:
        f = next((d / f"{num}.{ext}" for num in (f"{c['n']:02d}", str(c["n"])) for ext in ("wav", "flac", "ogg")
                  if (d / f"{num}.{ext}").exists()), None)
        if f is None:
            missing.append(c["n"]); continue
        hyp = transcribe(load_audio(f))
        e = parse(hyp)
        good = ev_key(e) == label_key(c["label"])
        ref_good = ev_key(parse(c["text"])) == label_key(c["label"])
        we, wn = wer_counts(c["text"], hyp)
        ok += good; errs += we; words += wn
        rows.append({"n": c["n"], "said": c["text"], "heard": hyp, "ok": good, "grammar_gap": not ref_good,
                     "logged": e.to_dict()})
    scored = len(rows)
    return {"scored": scored, "missing": missing, "call_acc": ok / scored if scored else None,
            "wer": errs / words if words else None, "rows": rows}


def _default_pipeline():
    from . import asr
    from .snap2 import Snapper2
    roster = load_roster()
    from .loop_guard import guarded
    names = [p.name for p in roster.players]
    rec = asr.make("parakeet_hw", names, hw_score=1.5)
    low, plain = [], []   # boost-1.0 and no-boost recognizers, made only if a loop shows up
    sn = Snapper2(roster)

    def transcribe(x):
        def redo():
            if not low:
                low.append(asr.make("parakeet_hw", names, hw_score=1.0))
            return asr.decode(low[0], x, pad=0.2)[0]
        def redo_plain():
            if not plain:
                plain.append(asr.make("parakeet", names))
            return asr.decode(plain[0], x, pad=0.2)[0]
        return guarded(asr.decode(rec, x, pad=0.2)[0], redo, redo_plain)[0]
    return sn.parse, transcribe


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("card"); c.add_argument("--n", type=int, default=30); c.add_argument("--out", default="card.json")
    s = sub.add_parser("score"); s.add_argument("dir"); s.add_argument("--card", default="card.json")
    a = ap.parse_args()
    if a.cmd == "card":
        card = make_card(a.n)
        Path(a.out).write_text(json.dumps(card, indent=1))
        for x in card:
            print(f"{x['n']:02d}  {x['text']}")
        print(f"\nRecord each line as {{number}}.wav (01.wav ...), then: python -m courtside.own_voice score <dir> --card {a.out}")
        return
    card = json.loads(Path(a.card).read_text())
    parse, transcribe = _default_pipeline()
    r = score_dir(Path(a.dir), card, parse, transcribe)
    for x in r["rows"]:
        if not x["ok"]:
            print(f"{x['n']:02d} said: {x['said']} | heard: {x['heard']} | logged: {x['logged'].get('kind')} {x['logged'].get('player') or ''}"
                  + (" (grammar gap)" if x["grammar_gap"] else ""))
    if r["scored"]:
        print(f"\n{r['scored']} calls scored: {r['call_acc']:.0%} logged right, word error rate {r['wer']:.0%}")
    if r["missing"]:
        print("missing recordings:", r["missing"])


if __name__ == "__main__":
    main()
