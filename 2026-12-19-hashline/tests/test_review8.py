"""Regression tests for the 3:17 AM fresh review (review.md, Review 8)."""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import pytest
import hashline as hl
import hashline_mcp as M
import stream_rules as S


def _collision():
    """Two files whose 4-hex tags are equal: base, and base with one line inserted at the top."""
    base = "a = 1\nb = 2\nx = 1\n"
    t = hl.file_tag(base)
    for i in range(400000):
        other = f"# note {i}\n" + base
        if hl.file_tag(other) == t:
            return base, other
    pytest.skip("no collision found")


def test_h1_path_alias_is_one_file(tmp_path):
    (tmp_path / "a.txt").write_text("one\ntwo\nthree\n")
    srv = M.Server(str(tmp_path), "strict")
    view = srv.call("hl_read", {"path": "a.txt"})["content"][0]["text"]
    tag = view.split("#")[1].split("]")[0]
    r = srv.call("hl_edit", {"patch": f"[a.txt#{tag}]\nPUT 1:\n+ONE\n[./a.txt#{tag}]\nPUT 3:\n+THREE\n"})
    assert r.get("isError") and "more than one section" in r["content"][0]["text"]
    assert (tmp_path / "a.txt").read_text() == "one\ntwo\nthree\n"


def test_h1_rebase_across_alias(tmp_path):
    (tmp_path / "a.txt").write_text("one\ntwo\nthree\n")
    srv = M.Server(str(tmp_path), "rebase")
    view = srv.call("hl_read", {"path": "a.txt"})["content"][0]["text"]
    tag = view.split("#")[1].split("]")[0]
    (tmp_path / "a.txt").write_text("zero\none\ntwo\nthree\n")  # teammate inserts at top
    r = srv.call("hl_edit", {"patch": f"[./a.txt#{tag}]\nPUT 3:\n+THREE\n"})
    assert not r.get("isError"), r
    assert (tmp_path / "a.txt").read_text() == "zero\none\ntwo\nTHREE\n"


@pytest.mark.parametrize("mode", ["strict", "rebase"])
def test_m2_tag_collision_caught_when_snapshot_known(mode):
    base, other = _collision()
    st = hl.Store(mode)
    st.read("f.py", base)
    files = {"f.py": other}  # the file changed under us, but the tag is the same
    tag = hl.file_tag(base)
    patch = f"[f.py#{tag}]\nPUT 3:\n+x = 2\n"
    if mode == "strict":
        with pytest.raises(hl.StaleTag, match="same tag"):
            st.edit(patch, files.get, files.__setitem__)
    else:
        st.edit(patch, files.get, files.__setitem__)
        assert files["f.py"].splitlines()[3] == "x = 2"  # moved onto the real target
        assert files["f.py"].splitlines()[2] == "b = 2"


def test_m1_null_params_do_not_kill_server(tmp_path):
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": None},
            {"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": [1]},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list"}]
    p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "hashline_mcp.py")],
                       input="".join(json.dumps(m) + "\n" for m in msgs), capture_output=True,
                       text=True, cwd=tmp_path, timeout=20, env=dict(os.environ, HASHLINE_ROOT=str(tmp_path)))
    assert p.returncode == 0, p.stderr
    out = [json.loads(l) for l in p.stdout.splitlines()]
    assert [o["id"] for o in out] == [1, 2, 3] and "result" in out[2]


def _hook(event, rules_path):
    p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "stream_rules.py"), rules_path],
                       input=event if isinstance(event, str) else json.dumps(event),
                       capture_output=True, text=True, timeout=20)
    return p.returncode, p.stderr


def test_m4_broken_rules_file_blocks_loudly(tmp_path):
    bad = tmp_path / "rules.json"
    bad.write_text('[{"name": "x", "pattern": "(", "rule": "r"}]')
    rc, err = _hook({"tool_name": "Write", "tool_input": {"content": "a"}}, str(bad))
    assert rc == 2 and "rules file is unusable" in err
    rc, err = _hook({"tool_name": "Write", "tool_input": {"content": "a"}}, str(tmp_path / "missing.json"))
    assert rc == 2


def test_m4_odd_inputs_do_not_crash():
    rules = os.path.join(HERE, "rules.example.json")
    for ev in ([1, 2], {"tool_name": "Write", "tool_input": {"content": None}},
               {"tool_name": "MultiEdit", "tool_input": {"edits": "x"}},
               {"tool_name": "MultiEdit", "tool_input": {"edits": [None, 3]}}):
        rc, err = _hook(ev, rules)
        assert rc == 0, (ev, err)


def test_m5_multi_file_patch_checked_per_file():
    rules = [{"name": "no-print", "pattern": r"print\(", "rule": "use logger", "paths": r"\.py$"}]
    ev = {"tool_name": "mcp__hashline__hl_edit",
          "tool_input": {"patch": "[a.py#abcd]\nPUT 1:\n+print(1)\n[b.md#abcd]\nPUT 1:\n+hello\n"}}
    assert [r["name"] for r in S.check(ev, rules)] == ["no-print"]
    ev2 = {"tool_name": "mcp__hashline__hl_edit",
           "tool_input": {"patch": "[a.py#abcd]\nPUT 1:\n+x = 1\n[b.md#abcd]\nPUT 1:\n+print(1)\n"}}
    assert S.check(ev2, rules) == []


def test_l3_other_server_name_and_l4_context_lines():
    rules = [{"name": "no-print", "pattern": r"print\(", "rule": "use logger"}]
    ev = {"tool_name": "mcp__myhl__hl_edit", "tool_input": {"patch": "[a.py#abcd]\nPUT 1:\n+print(1)\n"}}
    assert S.check(ev, rules)
    ev = {"tool_name": "Edit", "tool_input": {"file_path": "a.py", "old_string": "print(1)\nx = 1",
                                               "new_string": "print(1)\nx = 2"}}
    assert S.check(ev, rules) == []  # print( was already there


def _edit(text, patch_body, mode="strict"):
    tag = hl.file_tag(text)
    sec = hl.parse_patch(f"[f#{tag}]\n" + patch_body)[0]
    return hl.apply_ops(text, sec, mode, text)[0]


def test_m6_mixed_endings_kept_per_line():
    t = "a\r\nb\nc\n"
    assert _edit(t, "PUT 1:\n+A\n") == "A\r\nb\nc\n"
    # new rows take the main ending (here LF: 2 of 3 lines)
    assert _edit(t, "PUT >2:\n+new\n") == "a\r\nb\nnew\nc\n"
    assert _edit(t, "CUT 2\n") == "a\r\nc\n"
    assert _edit(t, "PUT >$:\n+z\n") == "a\r\nb\nc\nz\n"


def test_m6_no_trailing_newline_kept():
    t = "a\r\nb\nc"
    out = _edit(t, "PUT 3:\n+C\n+D\n")
    assert out == "a\r\nb\nC\nD"


def test_m6_uniform_files_unchanged_path():
    for t in ("a\r\nb\r\nc\r\n", "a\nb\nc\n", "a\nb"):
        assert not hl._mixed(t)
    assert _edit("a\r\nb\r\n", "PUT 1:\n+A\n") == "A\r\nb\r\n"


def test_l8_snapshots_bounded_per_file():
    st = hl.Store("rebase")
    for i in range(100):
        st.read("a.py", f"v{i}\n")
        st.read("b.py", f"w{i}\n")
    assert sum(1 for k in st.snaps if k[0] == "a.py") == hl.Store.MAX_SNAPS_PER_FILE
    assert ("a.py", hl.file_tag("v99\n")) in st.snaps and ("a.py", hl.file_tag("v0\n")) not in st.snaps


def test_l1_atomic_write_keeps_mode_and_leaves_no_temp(tmp_path):
    f = tmp_path / "run.sh"
    f.write_text("echo a\r\necho b\n")
    os.chmod(f, 0o755)
    srv = M.Server(str(tmp_path), "strict")
    view = srv.call("hl_read", {"path": "run.sh"})["content"][0]["text"]
    tag = view.split("#")[1].split("]")[0]
    r = srv.call("hl_edit", {"patch": f"[run.sh#{tag}]\nPUT 2:\n+echo B\n"})
    assert not r.get("isError"), r
    assert f.read_bytes() == b"echo a\r\necho B\n"  # mixed endings kept through the server
    assert os.stat(f).st_mode & 0o777 == 0o755
    assert sorted(p.name for p in tmp_path.iterdir()) == ["run.sh"]


def test_review8b_rebase_tag_survives_many_edits():
    st = hl.Store("rebase")
    text = "".join(f"l{i}\n" for i in range(1, 51))
    files = {"f": text}
    st.read("f", text)
    tag = hl.file_tag(text)
    for i in range(1, 41):  # more edits than MAX_SNAPS_PER_FILE, all against the one read
        st.edit(f"[f#{tag}]\nPUT {i}:\n+L{i}\n", files.get, files.__setitem__)
    assert files["f"].splitlines()[:40] == [f"L{i}" for i in range(1, 41)]


def test_review8b_rule_type_errors_and_duplicate_lines(tmp_path):
    for bad in ('[{"name":"p","pattern":"print","rule":"r","paths":5}]',
                '[{"name":"p","pattern":"print","rule":"r","tools":"Edit"}]'):
        f = tmp_path / "r.json"
        f.write_text(bad)
        rc, err = _hook({"tool_name": "Write", "tool_input": {"content": "a"}}, str(f))
        assert rc == 2 and "tell the user" in err
    rules = [{"name": "no-print", "pattern": r"print\(", "rule": "use logger"}]
    ev = {"tool_name": "Edit", "tool_input": {"file_path": "a.py", "old_string": "    print(x)\ny",
                                               "new_string": "    print(x)\n    print(x)\ny"}}
    assert S.check(ev, rules)


def test_review8b_hard_link_and_read_only(tmp_path):
    a = tmp_path / "a.txt"
    a.write_text("x\n")
    os.link(a, tmp_path / "b.txt")
    srv = M.Server(str(tmp_path), "strict")
    tag = srv.call("hl_read", {"path": "a.txt"})["content"][0]["text"].split("#")[1].split("]")[0]
    assert not srv.call("hl_edit", {"patch": f"[a.txt#{tag}]\nPUT 1:\n+y\n"}).get("isError")
    assert (tmp_path / "b.txt").read_text() == "y\n"  # link kept
    if os.geteuid() != 0:
        os.chmod(a, 0o444)
        tag = hl.file_tag("y\n")
        r = srv.call("hl_edit", {"patch": f"[a.txt#{tag}]\nPUT 1:\n+z\n"})
        assert r.get("isError") and a.read_text() == "y\n"
