"""Summarise results/streams/*.json into a table (mean over games) per parser x system x condition."""
from __future__ import annotations
import json, collections, sys
from pathlib import Path
from .score_text import ROOT


def vad_label(v: dict) -> str:
    """Group key for a run's VAD/flags. 3:17 review fix: tight push-to-talk and the loop guard are part of the key,
    so guarded and unguarded (or ptt and ptt_tight) runs are never averaged together."""
    vt = (("ptt_human_buf" if v.get("buffer") else "ptt_human") if v.get("jitter") else "ptt_tight" if v.get("tight") else "ptt") if v.get("ptt") else ("auto_causal" if v.get("causal") else "auto") if v.get("auto") else \
        f"{v['threshold']:g}/{v['min_silence']:g}/{v['max_speech']:g}" if "threshold" in v else "0.5/0.3/8"
    return vt + ("+guard" if v.get("guard") else "")


def table(pattern="*.json", folder="streams"):
    rows = collections.defaultdict(list)
    for f in sorted((ROOT / "results" / folder).glob(pattern)):
        r = json.loads(f.read_text())
        v = r.get("vad") or {}
        vt = vad_label(v)
        rows[(r["parser"].split(".")[-1], r["system"], r["cond"], r.get("hw_score", 2.0), vt)].append(r)
    out = []
    for (p, s, c, h, vt), rs in sorted(rows.items()):
        m = lambda k: sum(r[k] for r in rs) / len(rs)
        out.append({"parser": p, "system": s, "cond": c, "hw": h, "vad": vt, "games": len(rs), "call_acc": round(m("call_acc"), 3),
                    "live_acc": round(m("live_acc"), 3) if all("live_acc" in r for r in rs) else None,
                    "precision": round(m("precision"), 3), "recall": round(m("recall"), 3),
                    "box_cells_wrong": round(m("box_cells_wrong"), 1), "false_per_min": round(m("false_per_min"), 2),
                    "latency_p50": round(m("latency_p50"), 2), "flagged": round(m("flagged_share"), 2),
                    "chatter_ignored": round(m("chatter_ignored"), 3)})
    return out


if __name__ == "__main__":
    t = table(sys.argv[1] if len(sys.argv) > 1 else "*.json", sys.argv[2] if len(sys.argv) > 2 else "streams")
    cols = list(t[0].keys())
    print(" | ".join(cols))
    for r in t:
        print(" | ".join(str(r[c]) for c in cols))
