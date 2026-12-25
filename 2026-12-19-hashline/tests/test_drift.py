import os, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import drift_trial as D


def test_build_and_clash_rules():
    a = ["l0", "l1", "l2", "l3"]
    hunks = [("replace", 1, 2, ["l1"], ["L1"])]
    assert D.build(a, {}, set(), {}, hunks) == ["l0", "L1", "l2", "l3"]
    assert D.clash(hunks, {}, {1}, {}) == "hard"          # deleted the edited line
    assert D.clash(hunks, {}, set(), {2: "x"}) is None     # changed the next line
    assert D.clash(hunks, {1: ["n"]}, set(), {}) is None   # inserted right before the range
    ins_h = [("insert", 2, 2, [], ["N"])]
    assert D.clash(ins_h, {2: ["t"]}, set(), {}) == "order"
    assert D.build(a, {2: ["t"]}, set(), {}, ins_h) == ["l0", "l1", "t", "N", "l2", "l3"]
    assert D.build(a, {2: ["t"]}, set(), {}, ins_h, task_first=True) == ["l0", "l1", "N", "t", "l2", "l3"]


def test_main_suite_numbers_are_reproducible():
    r = D.run(4, seed=20)
    assert r["cases"] > 0 and set(r["summary"]) == set(D.ARMS)
    assert r == D.run(4, seed=20)
    assert r["summary"]["sr_stale"] == r["summary"]["hl_strict"]  # both refuse any change


def test_identity_check_and_split_truths():
    # swapped pair counts as a twin-line edit only when one of the lines occurs twice in the file
    assert D._swapped_copy("a\nT\nE\nz", "a\nE\nT\nz", "a\nT\nT\nz")
    assert not D._swapped_copy("a\nT\nE\nz", "a\nE\nT\nz", "a\nT\nq\nz")
    assert D._swapped_copy("a\nT\nE\nz", "a\nE\nT\nz")  # no file given: old behaviour
    far = "a\nT\nq\nz\n1\n2\n3\n4\nT"
    assert not D._swapped_copy("a\nT\nE\nz", "a\nE\nT\nz", far)  # duplicate too far away
    a = ["l0", "l1"]
    ins_h = [("insert", 1, 1, [], ["N"])]
    ins = {1: ["t1", "t2"]}
    assert D._split_truths(a, ins, set(), {}, ins_h, "") == ["l0\nt1\nN\nt2\nl1"]
    assert sorted(D._order_sets(ins_h, ins)) == [frozenset(), frozenset({1})]


def test_v2_drift_can_append_at_eof_and_default_is_unchanged():
    import random
    a = [f"x{i}" for i in range(3)]
    hunks = [("replace", 1, 2, ["x1"], ["X1"])]
    seen = set()
    for s in range(300):
        ins, dele, mod = D.drift(a, hunks, random.Random(s), v2=True)
        seen |= set(ins)
        assert 3 not in dele and 3 not in mod
    assert 3 in seen


def test_default_mode_matches_saved_seed20_results():
    import json
    saved = json.load(open(os.path.join(HERE, "results", "drift.json")))
    assert D.run(40, seed=20) == saved


def test_eof_trial_rebase_keeps_both():
    r = D.run_eof()
    assert r["summary"]["hl_rebase"] == {"correct": r["cases"]}
