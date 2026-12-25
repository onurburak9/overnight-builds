"""Run every experiment and write results.json (used by the page and findings.md).

python -m handoff.results
"""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from .brief import POLICIES, evaluate, evaluate_cue, make_brief, paired_delta, slot_accuracy, score, summary
from .calls import dev_calls, dev_calls_v2, heldout2_calls_v2, heldout3_calls_v2, heldout_calls, heldout_calls_v2
from .check import INVARIANTS, check, replay, shortest_traces
from .machine import FLAG_NAMES, HARDENED, HARDENED_RETRY, NAIVE, WTT_DEFAULTS
from .sim import Rates, simulate

DEPTH = 40


def _report(p):
    r = check(p, depth=DEPTH)
    return {
        "policy": p.name, "states": r.states, "paths": r.paths, "truncated": r.truncated,
        "outcomes": r.outcomes,
        "violation_share": {k: v / r.paths for k, v in sorted(r.violating_paths.items())},
        "traces": {k: list(v) for k, v in sorted(shortest_traces(p, DEPTH).items())},
    }


def trace_frames(p, trace):
    keep = ("phase", "caller_on", "leg", "hold_audio", "rooms_open", "max_silence_s", "dials",
            "leak", "human_knows", "human_told_left", "outcome")
    return [{k: getattr(s, k) for k in keep} for s in replay(p, trace)]


def main(out: Path = Path(__file__).resolve().parents[1] / "results.json"):
    naive, hard, retry = _report(NAIVE), _report(HARDENED), _report(HARDENED_RETRY)
    wtt = _report(WTT_DEFAULTS)
    sims = {p.name: simulate(p, 20_000) for p in (NAIVE, WTT_DEFAULTS, HARDENED, HARDENED_RETRY)}
    sim_ablation = {f: simulate(replace(HARDENED_RETRY, name=f"without {f}", **{f: False}), 20_000)
                    for f in FLAG_NAMES}
    ablation = []
    for f in FLAG_NAMES:
        rep = _report(replace(HARDENED_RETRY, name=f"without {f}", **{f: False}))
        ablation.append({"flag": f, **rep})
    traces = {inv: {"events": t, "frames": trace_frames(NAIVE, t)} for inv, t in naive["traces"].items()}
    wtt_traces = {inv: {"events": t, "frames": trace_frames(WTT_DEFAULTS, t)} for inv, t in wtt["traces"].items()}

    briefing = {}
    for name, calls in (("dev", dev_calls(300)), ("heldout", heldout_calls(400))):
        for ch in ("whisper", "screen"):
            ev = evaluate(calls, ch)
            briefing[f"{name}/{ch}"] = {p: summary(ev[p]) for p in POLICIES}
    # v2: shuffled order, agent echoes the old date, a line after the escalation, ASR word drops on
    # held-out (15% of caller lines); scored with 75% word overlap for text facts.
    for name, calls in (("dev_v2", dev_calls_v2(300)), ("heldout_v2", heldout_calls_v2(400))):
        for ch in ("whisper", "screen"):
            ev = evaluate(calls, ch, fuzzy=0.75)
            briefing[f"{name}/{ch}"] = {p: summary(ev[p]) for p in POLICIES}
    # H4 follow-up: HELDOUT2 (written before the cue extractor, never used to tune it), with and
    # without the agent reading a corrected date back; cue_card / cue_plus next to the regex card.
    for name, calls in (("dev_v2", dev_calls_v2(300)), ("heldout_v2", heldout_calls_v2(400)),
                        ("heldout2_v2", heldout2_calls_v2(400)),
                        ("heldout2_v2_confirm", heldout2_calls_v2(400, confirm=True)),
                        ("heldout_v2_confirm", heldout_calls_v2(400, confirm=True)),
                        ("heldout3_v2", heldout3_calls_v2(400)),
                        ("heldout3_v2_confirm", heldout3_calls_v2(400, confirm=True))):
        for ch in ("whisper", "screen"):
            key = f"{name}/{ch}"
            base = briefing.get(key)
            if base is None:
                ev = evaluate(calls, ch, fuzzy=0.75)
                base = briefing[key] = {p: summary(ev[p]) for p in POLICIES}
            base.update({p: summary(rows) for p, rows in evaluate_cue(calls, ch, fuzzy=0.75).items()})
    # Review 2 M4: paired bootstrap of the read-back effect (same calls, with and without it).
    readback = {}
    for name, fn in (("heldout", heldout_calls_v2), ("heldout2", heldout2_calls_v2), ("heldout3", heldout3_calls_v2)):
        a = evaluate(fn(400), fuzzy=0.75)["full"]
        b = evaluate(fn(400, confirm=True), fuzzy=0.75)["full"]
        readback[name] = {"all_facts_delta": paired_delta(a, b),
                          "stale_delta_on_corrected": paired_delta(a, b, "stale", True)}
    slots = {f"{n}/{w}": slot_accuracy(c, w) for n, c in (("dev_v2", dev_calls_v2(300)),
                                                           ("heldout3_v2", heldout3_calls_v2(400)))
             for w in ("regex", "cue", "cue2")}
    data = {"slot_accuracy": slots, "readback_paired": readback, "invariants": INVARIANTS, "depth": DEPTH, "naive": naive, "hardened": hard, "hardened_retry": retry, "wtt": wtt, "sim": sims,
            "sim_ablation": sim_ablation, "rates": Rates().__dict__,
            "ablation": ablation, "naive_traces": traces, "wtt_traces": wtt_traces, "briefing": briefing,
            "sample_calls": [{"turns": c.turns, "facts": c.facts, "domain": c.domain,
                              "briefs": {pol: {"text": make_brief(c, pol),
                                               **{k: v for k, v in score(c, make_brief(c, pol)).items()}}
                                         for pol in POLICIES}}
                             for c in [x for x in heldout_calls(40) if "old_date" in x.facts][:3] + heldout_calls(3)]}
    out.write_text(json.dumps(data, indent=1, default=list))
    return data


if __name__ == "__main__":
    d = main()
    print("naive", d["naive"]["violation_share"])
    print("hardened", d["hardened"]["violation_share"], d["hardened"]["paths"])
    for a in d["ablation"]:
        print(a["flag"], {k: round(v, 3) for k, v in a["violation_share"].items()})
