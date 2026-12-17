"""Build the page's data (page/data.json) and audio (page/audio/*.mp3) from results/streams/*.json.

python -m courtside.export_page
"""
from __future__ import annotations
import json, subprocess
from pathlib import Path
from .score_text import ROOT, load_roster
from .score_game import load_games, label_event
from .game import Game, STATS
from .parser import Event
from .summary import table
from . import errsplit

AUD = Path("/tmp/cv_audio")
PAGE = ROOT / "page"
# systems shown on the page, best first: (file tag prefix, label)
SHOW = [("snap2_parakeet_hw", "_hw1.5_ptt_tight_guard", "Push-to-talk: Parakeet + name boost + snapping v2 + loop guard"),
        ("snap2_parakeet_hw", "_hw1.5_vadauto", "Parakeet + name boost + snapping v2 + noise-aware VAD"),
        ("snap2_parakeet_hw", "_hw1.5_vad0.7-0.2-3_guard", "Parakeet + name boost + snapping v2 + gym VAD + loop guard"),
        ("snap_parakeet_hw", "_hw1.5_vad0.7-0.2-3", "Parakeet + name boost + snapping + gym VAD"),
        ("snap_parakeet_hw", "_hw1.5", "Parakeet + name boost + snapping"),
        ("snap_parakeet", "", "Parakeet + snapping"),
        ("snap_whisper", "", "Whisper base + snapping"),
        ("snap_whisper", "_vad0.7-0.2-3", "Whisper base + snapping + gym VAD"),
        ("parser_parakeet_hw", "_hw1.5", "Parakeet + name boost, plain rules"),
        ("parser_whisper", "", "Whisper base, plain rules")]
CONDS = ["clean", "gym10", "gym5", "other10", "cafe10"]


def short(e: dict) -> str:
    k = e["kind"]
    p = e.get("player") or ""
    if k == "none":
        return ""
    if k == "shot":
        pts = {1: "FT", 2: "2", 3: "3"}.get(e.get("points"), "?")
        s = f"{p} {pts} {'made' if e.get('made') else 'miss'}"
        return s + (f", ast {e['assist']}" if e.get("assist") else "")
    names = {"reb": "rebound", "ast": "assist", "stl": "steal", "blk": "block", "tov": "turnover", "foul": "foul",
             "sub": "sub", "undo": "undo last", "fix_player": "fix: was", "fix_points": "fix points", "and1": "and one"}
    return f"{names.get(k, k)} {p}".strip() + (f" {e['points']}" if k == "fix_points" else "")


def box(g: Game):
    b = g.box()
    return {p: [b[p][s] for s in ["PTS", "REB", "AST", "STL", "BLK", "TOV", "PF"]] for p in b}


def ev(d: dict) -> Event:
    keep = {k: d.get(k) for k in ("kind", "player", "team", "points", "made", "assist", "offensive", "other")}
    return Event(**keep, confidence=d.get("confidence", 1.0))


def vad_sweep_rows(path=None):
    """results/vad_sweep.txt (VAD coverage without ASR) -> [{cond, setting, covered, segments, asr_s}]."""
    path = path or (ROOT / "results" / "vad_sweep.txt")
    rows = []
    for ln in path.read_text().splitlines()[1:]:
        c = [x.strip() for x in ln.split("|")]
        if len(c) < 8:
            continue
        rows.append({"cond": c[0], "setting": f"{c[1]}/{c[2]}/{c[3]}", "covered": float(c[4].rstrip("%")) / 100,
                     "segments": int(c[5]), "asr_s": float(c[7])})
    return rows


def main():
    roster = load_roster()
    games = {g["game"]: g for g in load_games()}
    out = {"summary": table(), "systems": [], "games": {}, "split": []}
    for gid, g in games.items():
        tl = json.loads((AUD / f"{gid}_timeline.json").read_text())
        truth = Game(roster)
        for ln in g["lines"]:
            truth.apply(label_event(ln["label"], roster))
        out["games"][gid] = {"lines": [{"t0": round(t["start"], 2), "t1": round(t["end"], 2), "ref": ln["text"],
                                        "call": ln["label"]["kind"] != "none", "truth": short(ln["label"] | {"player": ln["label"].get("player")})}
                                       for t, ln in zip(tl, g["lines"])],
                             "truth_box": box(truth), "truth_score": truth.score(), "runs": {}}
    for tag, suf, label in SHOW:
        have = False
        for gid in games:
            for c in CONDS:
                f = ROOT / "results/streams" / f"{tag}_{gid}_{c}{suf}.json"
                if not f.exists():
                    continue
                have = True
                r = json.loads(f.read_text())
                hyp = Game(roster)
                segs = []
                for s in r["segments_rows"]:
                    msg = hyp.apply(ev(s["event"]))
                    segs.append({"t0": s["start"], "t1": s["end"], "line": s["line"], "heard": s["text"], "ev": short(s["event"]),
                                 "conf": s["event"]["confidence"], "say": msg, "score": hyp.score()})
                lines = [{"heard": p["hyp"], "ev": short(p["event"]), "ok": p["ok"]} for p in r["per_line"]]
                out["games"][gid]["runs"][f"{tag}{suf}|{c}"] = {"segs": segs, "lines": lines, "box": box(hyp), "score": hyp.score(),
                                                           "call_acc": round(r["call_acc"], 3)}
        if have:
            out["systems"].append({"id": tag + suf, "label": label})
            hw = 1.5 if "_hw1.5" in suf else 2.0
            vt = ("ptt_tight" if "_ptt_tight" in suf else "ptt") if "_ptt" in suf else "auto" if "_vadauto" in suf else suf.split("_vad")[1].replace("_guard", "").replace("-", "/") if "_vad" in suf else "0.5/0.3/8"
            vt += "+guard" if suf.endswith("_guard") else ""   # matches summary.table's labels (3:17 fix)
            p, sysname = tag.split("_", 1)
            out.setdefault("sysrows", {})[tag + suf] = {r["cond"]: r for r in out["summary"]
                                                       if r["parser"] == p and r["system"] == sysname and r["hw"] == hw and r["vad"] == vt}
    # error split rows for shown systems
    import collections, importlib
    for tag, suf, label in SHOW:
        for c in CONDS:
            agg = collections.Counter()
            for gid in games:
                f = ROOT / "results/streams" / f"{tag}_{gid}_{c}{suf}.json"
                if not f.exists():
                    continue
                r = json.loads(f.read_text())
                m = importlib.import_module(r["parser"])
                P = m.Snapper(roster) if hasattr(m, "Snapper") else m.Parser(roster)
                s = errsplit.split_file(r, P); s.pop("wer"); agg.update(s)
            if agg:
                n = agg["calls"]
                out["split"].append({"sys": tag + suf, "cond": c, "ok": agg["ok"] / n, "asr": agg["asr"] / n, "parser": agg["parser"] / n,
                                     "missed": agg["missed"] / n, "wrong_player": agg["asr_wrong_player"] / n})
    # confirm cost for the best always-on setup: ask the keeper when confidence < T
    from .calib import rows as calib_rows
    data = list(calib_rows("snap2_parakeet_hw_*_hw1.5_vad0.7-0.2-3_guard.json"))
    wrong = sum(1 for _, ok, _ in data if not ok)
    out["confirm"] = [{"T": T, "asked": sum(1 for c, _, _ in data if c < T) / max(1, len(data)),
                       "caught": sum(1 for c, ok, _ in data if c < T and not ok) / max(1, wrong)} for T in (0.6, 0.75, 0.9)]
    out["confirm_n"] = len(data)
    out["vad_sweep"] = vad_sweep_rows()
    from .own_voice import make_card
    from .render_var import table as rv_table
    out["card"] = [c["text"] for c in make_card(30)]
    try:
        out["render_var"] = [{"setup": k[0], "cond": k[1], "vals": [round(x[1], 3) for x in v]} for k, v in rv_table().items()]
    except Exception:  # streams_r1..r4 live in another container; keep the published spread rows
        out["render_var"] = json.loads((ROOT / "data.json").read_text())["render_var"] if (ROOT / "data.json").exists() else []
    out["stats_cols"] = ["PTS", "REB", "AST", "STL", "BLK", "TOV", "PF"]
    out["roster"] = {p.name: p.team for p in roster.players}
    PAGE.mkdir(exist_ok=True)
    (PAGE / "data.json").write_text(json.dumps(out, separators=(",", ":")))
    (PAGE / "audio").mkdir(exist_ok=True)
    for gid in games:
        for c in CONDS:
            dst = PAGE / "audio" / f"{gid}_{c}.mp3"
            if not dst.exists() and (AUD / f"{gid}_{c}.wav").exists():
                subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(AUD / f"{gid}_{c}.wav"), "-ac", "1",
                                "-b:a", "32k", str(dst)], check=True)
    print("systems", [s["id"] for s in out["systems"]], "bytes", (PAGE / "data.json").stat().st_size)


if __name__ == "__main__":
    main()
