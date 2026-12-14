"""Builds index.html from bakeoff/results/*.json and concepts.md (data embedded inline, no fetch).

Usage: python3 build_page.py   (run from this folder)
"""
import html
import json
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = Path(os.environ.get("RESULTS", HERE / "bakeoff" / "results" / "runs50_v4"))
S05 = Path(os.environ.get("RESULTS_S05", HERE / "bakeoff" / "results" / "s05_v3"))
BARGE = HERE / "bakeoff" / "results"

PROFILES = [
    # key, file stem, label, sdk, what it is, text mode (sentence|hold|stream)
    ("lk_defaults", "livekit_defaults", "LiveKit, defaults", "livekit", "Streaming TTS, default text filters (markdown, emoji)", "hold"),
    ("lk_stream", "livekit_stream", "LiveKit, no text filters", "livekit", "Streaming TTS, tts_text_transforms off", "stream"),
    ("pc_token_10ms", "pipecat_token_10ms", "Pipecat, token chunks, 10 ms output", "pipecat", "TTS aggregation TOKEN, audio_out_10ms_chunks=1", "stream"),
    ("pc_token", "pipecat_token", "Pipecat, token chunks, default output", "pipecat", "TTS aggregation TOKEN, default 40 ms output chunks", "stream"),
    ("pc_defaults", "pipecat_defaults", "Pipecat, defaults", "pipecat", "TTS text aggregation SENTENCE (default)", "sentence"),
    ("pc_defaults_10ms", "pipecat_defaults_10ms", "Pipecat, defaults, 10 ms output", "pipecat", "SENTENCE aggregation, audio_out_10ms_chunks=1", "sentence"),
    ("lk_matched_short", "livekit_matched_short", "LiveKit, sentence TTS, short sentences allowed", "livekit", "Non-streaming TTS in StreamAdapter, SentenceTokenizer(min_sentence_len=1)", "sentence"),
    ("lk_matched", "livekit_matched", "LiveKit, sentence TTS, default tokenizer", "livekit", "Non-streaming TTS, default StreamAdapter (min_sentence_len=20)", "sentence"),
    ("base_sentence", "baseline_sentence", "Plain asyncio, sentence", "baseline", "No framework, same fakes, waits for first sentence", "sentence"),
    ("base_stream", "baseline_stream", "Plain asyncio, streaming", "baseline", "No framework, same fakes, streams tokens", "stream"),
]


def load(stem, base=None):
    p = (base or RES) / f"{stem}.json"
    return json.loads(p.read_text()) if p.exists() else None


def slim(d):
    if not d:
        return None
    r = lambda x: round(x, 1)
    return {
        "delays": d["delays_ms"], "runs": d["runs"], "n": d["first_audio_ms"]["n"],
        "fa": {k: r(d["first_audio_ms"][k]) for k in ("median", "p90")},
        "ideal": {k: r(d["ideal_first_audio_ms"][k]) for k in ("median", "p90")},
        "oh": {k: r(d["overhead_ms"][k]) for k in ("median", "p90")},
        "mw": {k: r(d["mode_wait_ms"][k]) for k in ("median", "p90")} if "mode_wait_ms" in d else None,
        "fw": {k: r(d["framework_ms"][k]) for k in ("median", "p90")} if "framework_ms" in d else None,
        "hold": {k: r(d["output_hold_ms"][k]) for k in ("median", "p90")} if "output_hold_ms" in d else None,
        "stages": {short: r(d["stages_ms"][long]["median"]) for short, long in
                   (("tx", "transcript_ms"), ("llm", "llm_first_token_ms"), ("txt", "tts_first_text_ms"),
                    ("fa", "first_audio_ms")) if long in d.get("stages_ms", {})} or None,
        "turns": [{"fa": {k: r(t["first_audio_ms"][k]) for k in ("median", "p90")}, "ideal": t["ideal_ms"]}
                  for t in d["per_turn"] if t["first_audio_ms"].get("n")],
        "sample": [{"tx": r(t["transcript_ms"]) if t.get("transcript_ms") is not None else None, "llm": r(t["llm_first_token_ms"]) if t.get("llm_first_token_ms") is not None else None,
                    "txt_ms": r(t["tts_first_text_ms"]) if t.get("tts_first_text_ms") is not None else None,
                    "txt": (t.get("extra") or {}).get("tts_first_text"), "fa": r(t["first_audio_ms"]) if t.get("first_audio_ms") is not None else None}
                   for t in d.get("sample_run", [])],
    }


def concepts():
    rows = []
    for line in (HERE / "concepts.md").read_text().splitlines():
        if line.startswith("| ") and not line.startswith("| Concept") and not line.startswith("|---"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) == 4:
                rows.append(cells)
    return rows


def md_inline(s):
    s = html.escape(s, quote=False)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", s)


def bargein():
    out = {}
    for key, stem in [("pipecat", "bargein_pipecat"), ("livekit", "bargein_livekit"), ("livekit_sync", "bargein_livekit_sync"), ("livekit_vad", "bargein_livekit_vad"), ("pipecat_vad", "bargein_pipecat_vad200")]:
        d = load(stem, BARGE)
        if not d:
            continue
        sc = {}
        for name, v in d["scenarios"].items():
            s = v["summary"]
            first = v["runs"][0]
            sc[name] = {
                "stop": s["t_audio_stopped_ms_median"], "played": s["played_s_median"],
                "signal": s.get("t_signal_ms_median"), "from_signal": s.get("t_from_signal_ms_median"),
                "decision": s.get("t_decision_ms_median"),
                "outcome": s["outcomes"][0], "next": s["t_second_audio_ms_median"],
                "words_played": first.get("words_played"), "words_stored": first.get("words_stored"),
                "runs": len(v["runs"]), "vad": bool(d.get("fake_vad")),
                "resume": (lambda xs: round(sorted(xs)[len(xs) // 2], 1) if xs else None)(
                    [e[1] for r in v["runs"] for e in r.get("speaker_events_ms", []) if e[0] == "resume"]),
            }
        out[key] = sc
    return out


def main():
    data = {"profiles": []}
    for key, stem, label, sdk, what, mode in PROFILES:
        full, half = slim(load(stem)), slim(load(stem, S05))
        if sdk == "pipecat" and half and half.get("fw") is None:
            half = None  # half-delay Pipecat files predate the output-transport sink (review H2)
        if full:
            data["profiles"].append({"key": key, "label": label, "sdk": sdk, "what": what, "mode": mode,
                                     "s1": full, "s05": half})
    data["bargein"] = bargein()
    tpl = (HERE / "page_template.html").read_text()
    crow = "".join(
        "<tr>" + "".join(f"<td>{md_inline(c)}</td>" for c in r) + "</tr>" for r in concepts())
    page = tpl.replace("/*DATA*/null", json.dumps(data, separators=(",", ":"))).replace("<!--CONCEPTS-->", crow)
    (HERE / "index.html").write_text(page)
    print("wrote index.html", len(page), "bytes,", len(data["profiles"]), "profiles")


if __name__ == "__main__":
    main()
