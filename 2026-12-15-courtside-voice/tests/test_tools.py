from courtside.errsplit import wer_counts, split_file
from courtside.export_page import short
from courtside.parser import Parser
from courtside.score_text import load_roster


def test_wer_counts():
    assert wer_counts("Mike three, no good", "mike three no good") == (0, 4)
    assert wer_counts("board Dev", "for dev") == (1, 2)
    assert wer_counts("board Dev", "") == (2, 2)


def _line(ref, hyp, ok, label, event):
    return {"ref": ref, "hyp": hyp, "ok": ok, "kind": label["kind"], "label": label, "event": event}


def test_split_categories():
    P = Parser(load_roster())
    reb = {"kind": "reb", "player": "Dev", "points": None, "made": None, "assist": None, "other": None}
    res = {"per_line": [
        _line("board Dev", "board Dev", True, reb, {"kind": "reb", "player": "Dev"}),
        _line("board Dev", "", False, reb, {"kind": "none"}),
        _line("board Dev", "board Kai", False, reb, {"kind": "reb", "player": "Kai"}),
        _line("let's go", "let's go", True, {"kind": "none"}, {"kind": "none"}),
    ]}
    c = split_file(res, P)
    assert c["calls"] == 3 and c["ok"] == 1 and c["asr"] == 2 and c["missed"] == 1 and c["asr_wrong_player"] == 1
    assert c["parser"] == 0


def test_short_labels():
    assert short({"kind": "shot", "player": "Mike", "points": 3, "made": False}) == "Mike 3 miss"
    assert short({"kind": "shot", "player": "Ana", "points": 2, "made": True, "assist": "Sam"}) == "Ana 2 made, ast Sam"
    assert short({"kind": "reb", "player": "Dev"}) == "rebound Dev"
    assert short({"kind": "none"}) == ""


def test_snap2_fixes_and_subs():
    from courtside.snap2 import Snapper2
    S = Snapper2(load_roster())
    e = S.parse("Rosa Lee up no good.")
    assert (e.kind, e.player, e.points, e.made) == ("shot", "Rosa", 2, False)
    e = S.parse("Rosa too")
    assert (e.kind, e.player, e.points) == ("shot", "Rosa", 2)
    e = S.parse("Lee in four Mike")
    assert (e.kind, e.player, e.other) == ("sub", "Lee", "Mike")
    assert S.parse("let's go blue").kind == "none"


def test_vad_sweep_rows(tmp_path):
    from courtside.export_page import vad_sweep_rows
    f = tmp_path / "v.txt"
    f.write_text("cond | threshold | min_silence | max_speech | calls with a segment | segments | segments on no line | seconds passed to ASR\n"
                 "gym10 | 0.7 | 0.2 | 3 | 96% | 248 | 43 | 773\nbad line\n")
    r = vad_sweep_rows(f)
    assert r == [{"cond": "gym10", "setting": "0.7/0.2/3", "covered": 0.96, "segments": 248, "asr_s": 773.0}]


def test_calls_asr_spec_drops_names(monkeypatch):
    from courtside import calls_asr
    seen = {}
    monkeypatch.setattr(calls_asr.asr, "make", lambda s, names, hw_score: seen.update(s=s, names=names, hw=hw_score))
    calls_asr.make_spec("parakeet_hw@1.0-Lee", ["Mike", "Lee", "Sam"], 1.5)
    assert seen == {"s": "parakeet_hw", "names": ["Mike", "Sam"], "hw": 1.0}
    calls_asr.make_spec("parakeet_hw", ["Mike"], 1.5)
    assert seen["hw"] == 1.5


def test_render_var_pools_games(tmp_path, monkeypatch):
    import json
    from courtside import render_var
    monkeypatch.setattr(render_var, "ROOT", tmp_path)
    for r, oks in (("streams_r1", [1, 0]), ("streams_r2", [1, 1])):
        d = tmp_path / "results" / r; d.mkdir(parents=True)
        for g in ("g1", "g2", "g3"):
            pl = [{"kind": "shot", "ok": o} for o in oks] + [{"kind": "none", "ok": True}]
            (d / render_var.SETUPS["gym VAD (always on)"].format(g=g, c="clean")).write_text(
                json.dumps({"call_acc": sum(oks) / 2, "per_line": pl}))
    t = render_var.table(conds=("clean",))
    assert [round(x[1], 3) for x in t[("gym VAD (always on)", "clean")]] == [0.5, 1.0]
    assert t[("push-to-talk (tight)", "clean")] == []


def test_vad_label_keeps_flags_apart():
    from courtside.summary import vad_label
    assert vad_label({}) == "0.5/0.3/8"
    assert vad_label({"guard": True}) == "0.5/0.3/8+guard"   # used to crash (KeyError)
    assert vad_label({"ptt": True}) != vad_label({"ptt": True, "tight": True})
    assert vad_label({"auto": True, "share": 0.7, "picked": "gym", "guard": True}) == "auto+guard"
    assert vad_label({"threshold": 0.7, "min_silence": 0.2, "max_speech": 3.0, "guard": True}) == "0.7/0.2/3+guard"


def test_run_all_presets():
    from courtside.run_all import commands
    env, cmds = commands("heldout", 3)
    assert env["CV_AUDIO"] == "/tmp/cv_heldout" and env["CV_STREAMS"] == "streams_heldout"
    assert all("--jobs" in c and "3" in c for c in cmds)
    assert any("auto_causal" in c for c in cmds) and any("ptt_human" in c for c in cmds)
    env, cmds = commands("page")
    assert env["CV_STREAMS"] == "streams" and len(cmds) == 7


def test_vad_label_ptt_human():
    from courtside.summary import vad_label
    assert vad_label({"ptt": True, "tight": True, "jitter": True, "guard": True}) == "ptt_human+guard"


def test_confirm_sim_policies():
    """confirm_sim: a wrong low-confidence event is dropped (drop) or replaced by the true call (fix); a right one is kept."""
    from courtside.confirm_sim import replay, score_err
    from courtside.score_game import load_games, label_event
    from courtside.score_text import load_roster
    from courtside.game import Game
    roster = load_roster()
    g = load_games()[0]
    i = next(k for k, ln in enumerate(g["lines"]) if ln["label"]["kind"] == "shot" and ln["label"].get("made"))
    lab = g["lines"][i]["label"]
    other = next(p.name for p in roster.players if p.name != lab["player"])
    def seg(player, conf):
        return {"line": i, "event": {"kind": "shot", "player": player, "team": roster.by_name[player.lower()].team,
                                     "points": lab["points"], "made": True, "assist": lab.get("assist"), "confidence": conf}}
    r = {"segments_rows": [seg(other, 0.5)], "minutes": 1.0}
    h0, a0 = replay(r, g, roster, None)
    assert a0 == 0 and len(h0.log) == 1
    hd, ad = replay(r, g, roster, 0.9, "drop")
    assert ad == 1 and hd.log == []
    hf, _ = replay(r, g, roster, 0.9, "fix")
    assert len(hf.log) == 1 and hf.log[0].player == lab["player"]
    # a right event below the cut-off is asked about and kept; a second copy of it counts as a duplicate
    r2 = {"segments_rows": [seg(lab["player"], 0.5), seg(lab["player"], 0.5)], "minutes": 1.0}
    hk, ak = replay(r2, g, roster, 0.9, "fix")
    assert ak == 2 and len(hk.log) == 1
    t = Game(roster); t.apply(label_event(lab, roster))
    assert score_err(t, hk) == 0


def test_miss_kinds_classify():
    """miss_kinds: a call with no segment is 'no piece', one whose segment logged nothing is 'heard as nothing'."""
    from courtside.miss_kinds import classify
    from courtside.score_game import load_games
    g = load_games()[0]
    calls = [i for i, ln in enumerate(g["lines"]) if ln["label"]["kind"] != "none"]
    r = {"segments_rows": [{"line": calls[0], "event": {"kind": "none"}}]}
    out = classify(r, g)
    assert len(out) == len(calls)
    assert out[0][1] == "heard as nothing" and all(c == "no piece" for _, c in out[1:])


def test_say_again_items():
    """say_again.items: a call line with only a no-event piece is re-asked; a line that also got its right event is not."""
    from courtside.say_again import items
    from courtside.score_game import load_games
    g = load_games()[0]
    i = next(k for k, ln in enumerate(g["lines"]) if ln["label"]["kind"] == "reb")
    lab = g["lines"][i]["label"]
    right = {"line": i, "event": {"kind": "reb", "player": lab["player"], "confidence": 0.95}}
    nothing = {"line": i, "event": {"kind": "none"}}
    assert items({"segments_rows": [nothing]}, g) == {i: "heard as nothing"}
    assert items({"segments_rows": [nothing, right]}, g) == {}
