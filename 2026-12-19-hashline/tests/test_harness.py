import json, os, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import harness as H


def test_reference_payloads_score_full():
    r = H.selftest()
    assert r["sr"] == 25 and r["hl"] == 25, r["fail"]


def test_suite_hash_frozen():
    assert H.suite_hash() == "0a8c5376e0a45ffd"


def test_sr_rules_match_claude_code():
    import pytest
    with pytest.raises(H.ApplyError, match="Found 2 matches"):
        H.apply_sr("x\nx\n", '[{"old_string":"x","new_string":"y"}]')
    with pytest.raises(H.ApplyError, match="not found"):
        H.apply_sr("x\n", '[{"old_string":"z","new_string":"y"}]')
    with pytest.raises(H.ApplyError, match="exactly the same"):
        H.apply_sr("x\n", '[{"old_string":"x","new_string":"x"}]')
    assert H.apply_sr("x\nx\n", '[{"old_string":"x","new_string":"y","replace_all":true}]') == "y\ny\n"
    assert H.apply_sr("ab", '```json\n[{"old_string":"a","new_string":"c"}]\n```') == "cb"


def test_wrong_but_applied_is_silent_wrong():
    t = H.BY_ID["rep1"]
    ok, err = H.score_one(t, "sr", '[{"old_string":"    return lo\\n\\n\\ndef insort_left","new_string":"    return lo  # leftmost insertion point\\n\\n\\ndef insort_left"}]')
    assert not ok and err.startswith("applied but")


def test_stale_trial_invariants():
    s = H.stale_trial()["summary"]
    # strict and Claude Code's staleness check refuse every change, needed or not
    assert s["hl_strict"]["a_far"] == {"refused_needless": 25}
    assert s["sr_stale"]["c_overlap"] == {"refused_ok": 25}
    # rebase never writes over a changed line and keeps unrelated changes
    bad = {"overwrote_change", "kept_change_wrong_lines"}
    assert not bad & (set(s["hl_rebase"]["c_overlap"]) | set(s["hl_rebase"]["d_overlap_end"]))
    assert s["hl_rebase"]["b_above"] == {"correct": 25}
    # without the tag, line numbers land on the wrong lines after an insert above
    assert s["hl_notag"]["b_above"].get("wrong_lines", 0) >= 20


def test_prompts_hide_expected(tmp_path, monkeypatch):
    p = H.prompt(H.BY_ID["edge3"], "hl")
    assert "_t_edge3" not in p and "expected" not in p.lower()
    assert p.count("[colorsys.py#") == 1
    p2 = H.prompt(H.BY_ID["edge3"], "sr")
    assert "[colorsys.py]" in p2 and "#" + H.hl.file_tag(H.BY_ID["edge3"].original()) not in p2


def test_chain_trial_strict_refuses_rebase_completes():
    s = H.chain_trial()["summary"]
    assert s["hl_strict"] == {"refused": 5}
    assert s["hl_rebase"] == {"correct": 5}
    assert s["sr"] == {"correct": 5}


def test_hard_suite_selftest_in_subprocess():
    import subprocess, json as _j
    env = dict(os.environ, HARNESS_SUITE="hard")
    out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "harness.py"), "selftest"],
                         capture_output=True, text=True, env=env, timeout=60).stdout
    assert '"sr": 8' in out and '"hl": 8' in out and "suite e375e90f19dbd4a5" in out


def test_chain_new_tag_with_old_numbers_goes_wrong_only_when_lines_move():
    rows = H.chain_trial()["rows"]
    for r in rows:
        if r["arm"] == "hl_strict_newtag":
            assert (r["outcome"] == "wrong") == r["moves_lines"], r
        if r["arm"] == "hl_strict_reread":
            assert r["outcome"] == "correct"


def test_retry_flow(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "HERE", tmp_path)
    d = tmp_path / "runs" / "t"
    d.mkdir(parents=True)
    t = H.BY_ID["rep1"]
    (d / "rep1.sr.payload.txt").write_text('[{"old_string":"    return lo\\n","new_string":"    return lo  # x\\n"}]')
    (d / "rep1.hl.payload.txt").write_text(H.ref_hl(t))
    made = H.write_retry_prompts("t")
    assert made == ["rep1.sr"]
    rp = (d / "rep1.sr.retry.prompt.md").read_text()
    assert "Found 2 matches" in rp and "## Your previous answer" in rp
    (d / "rep1.sr.retry.payload.txt").write_text(H.ref_sr(t))
    rows = {(r["task"], r["arm"]): r for r in H.score_run("t")["rows"]}
    r = rows[("rep1", "sr")]
    assert not r["first"] and r["after_retry"] and r["retried"]
    assert rows[("rep1", "hl")]["first"]


def test_lk_suite_selftest_in_subprocess():
    import subprocess
    env = dict(os.environ, HARNESS_SUITE="lk")
    out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "harness.py"), "selftest"],
                         capture_output=True, text=True, env=env, timeout=60).stdout
    assert '"sr": 6' in out and '"hl": 6' in out and "suite 83b196b055e10840" in out


def test_suite_name_keeps_main_results_files(monkeypatch):
    monkeypatch.delenv("HARNESS_SUITE", raising=False)
    assert H._suite_name("stale") == "stale.json"
    monkeypatch.setenv("HARNESS_SUITE", "lk")
    assert H._suite_name("stale") == "stale_lk.json"


def test_lkm_suite_selftest_and_chain_in_subprocess():
    import subprocess
    env = dict(os.environ, HARNESS_SUITE="lkm")
    out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "harness.py"), "selftest"],
                         capture_output=True, text=True, env=env, timeout=60).stdout
    assert '"sr": 3' in out and '"hl": 3' in out and "suite e08c35089c37af11" in out


def test_format_doc_says_one_header_per_file():
    assert "One header per file" in H.FORMAT_HL


def test_lkg_suite_selftest_and_r6_payloads():
    """LiveKit tool-call round r6: reference payloads pass, suite frozen, and the recorded agent
    payloads in runs/r6 still score 6/6 per format (repeated-line traps included)."""
    import subprocess
    env = dict(os.environ, HARNESS_SUITE="lkg")
    out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "harness.py"), "selftest"],
                         capture_output=True, text=True, env=env, timeout=60).stdout
    assert '"sr": 6' in out and '"hl": 6' in out and "suite 559867a4000d0c87" in out
    code = ("import json,sys;sys.argv=['h'];import harness as H;"
            "print(json.dumps(H.score_run('r6')['rows']))")
    rows = json.loads(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                                     env=env, timeout=60, cwd=HERE).stdout)
    assert sum(r["first"] for r in rows if r["arm"] == "sr") == 6
    assert sum(r["first"] for r in rows if r["arm"] == "hl") == 6
