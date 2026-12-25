import json, os, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(HERE, "hashline_mcp.py")


def run(msgs, cwd, mode="rebase"):
    env = dict(os.environ, HASHLINE_MODE=mode, HASHLINE_ROOT=str(cwd))
    inp = "".join(json.dumps(m) + "\n" for m in msgs)
    p = subprocess.run([sys.executable, "-I", SERVER], input=inp, capture_output=True, text=True,
                       env=env, cwd=cwd, timeout=20)
    assert p.returncode == 0, p.stderr
    return [json.loads(l) for l in p.stdout.splitlines()]


def call(i, name, **args):
    return {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args}}


def test_handshake_and_list(tmp_path):
    out = run([{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
               {"jsonrpc": "2.0", "method": "notifications/initialized"},
               {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}], tmp_path)
    assert len(out) == 2
    assert out[0]["result"]["serverInfo"]["name"] == "hashline"
    names = [t["name"] for t in out[1]["result"]["tools"]]
    assert names == ["hl_read", "hl_edit"]
    assert "PUT N.=M:" in out[1]["result"]["tools"][1]["description"]


def test_read_then_edit_in_one_session(tmp_path):
    (tmp_path / "f.py").write_text("a = 1\nb = 2\n")
    import importlib.util
    spec = importlib.util.spec_from_file_location("hashline", os.path.join(HERE, "hashline.py"))
    hl = importlib.util.module_from_spec(spec); spec.loader.exec_module(hl)
    tag = hl.file_tag("a = 1\nb = 2\n")
    out = run([call(1, "hl_read", path="f.py"),
               call(2, "hl_edit", patch=f"[f.py#{tag}]\nPUT 2:\n+b = 3")], tmp_path)
    assert out[0]["result"]["content"][0]["text"].startswith(f"[f.py#{tag}]\n1:a = 1")
    assert out[1]["result"]["content"][0]["text"].startswith("edited f.py")
    assert (tmp_path / "f.py").read_text() == "a = 1\nb = 3\n"


def test_stale_edit_is_tool_error(tmp_path):
    (tmp_path / "f.py").write_text("x\n")
    out = run([call(1, "hl_edit", patch="[f.py#0000]\nPUT 1:\n+y")], tmp_path, mode="strict")
    r = out[0]["result"]
    assert r["isError"] and r["content"][0]["text"].startswith("stale_tag")
    assert (tmp_path / "f.py").read_text() == "x\n"


def test_path_escape_refused(tmp_path):
    out = run([call(1, "hl_read", path="../outside.txt")], tmp_path)
    assert out[0]["result"]["isError"] and "outside" in out[0]["result"]["content"][0]["text"]


def test_bad_json_and_unknown_method(tmp_path):
    env = dict(os.environ, HASHLINE_ROOT=str(tmp_path))
    p = subprocess.run([sys.executable, "-I", SERVER], input="{nope\n" + json.dumps(
        {"jsonrpc": "2.0", "id": 5, "method": "bogus"}) + "\n", capture_output=True, text=True,
        env=env, cwd=tmp_path, timeout=20)
    rows = [json.loads(l) for l in p.stdout.splitlines()]
    assert rows[0]["error"]["code"] == -32700 and rows[1]["error"]["code"] == -32601


def test_malformed_calls_do_not_kill_server(tmp_path):
    (tmp_path / "f.py").write_text("x\n")
    (tmp_path / "bin.dat").write_bytes(b"\xff\xfe\x00bad")
    msgs = [call(1, "hl_read", path="f.py", start="x"),
            call(2, "hl_read", path="f.py", end="1"),
            call(3, "hl_read", path="bin.dat"),
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "hl_read", "arguments": ["f.py"]}},
            [1, 2, 3],
            call(6, "hl_edit", patch=5),
            call(7, "hl_read", path="f.py")]
    out = run(msgs, tmp_path)
    assert len(out) == 7
    assert all(o["result"]["isError"] for o in out[:4]) and out[4]["error"]["code"] == -32600
    assert out[5]["result"]["isError"] and not out[6]["result"].get("isError")


def test_rebase_chain_keeps_old_tag_and_numbers(tmp_path):
    src = "".join(f"l{i}\n" for i in range(1, 7))
    (tmp_path / "f.py").write_text(src)
    import importlib.util
    spec = importlib.util.spec_from_file_location("hashline", os.path.join(HERE, "hashline.py"))
    hl = importlib.util.module_from_spec(spec); spec.loader.exec_module(hl)
    tag = hl.file_tag(src)
    out = run([call(1, "hl_read", path="f.py"),
               call(2, "hl_edit", patch=f"[f.py#{tag}]\nPUT <2:\n+new a\n+new b"),
               call(3, "hl_edit", patch=f"[f.py#{tag}]\nPUT 5:\n+FIVE")], tmp_path, mode="rebase")
    assert not out[2]["result"].get("isError"), out[2]
    assert (tmp_path / "f.py").read_text() == "l1\nnew a\nnew b\nl2\nl3\nl4\nFIVE\nl6\n"


def test_crlf_file_round_trip(tmp_path):
    (tmp_path / "w.txt").write_bytes(b"a\r\nb\r\n")
    import importlib.util
    spec = importlib.util.spec_from_file_location("hashline", os.path.join(HERE, "hashline.py"))
    hl = importlib.util.module_from_spec(spec); spec.loader.exec_module(hl)
    tag = hl.file_tag("a\r\nb\r\n")
    out = run([call(1, "hl_read", path="w.txt"),
               call(2, "hl_edit", patch=f"[w.txt#{tag}]\nPUT 2:\n+B")], tmp_path)
    assert out[0]["result"]["content"][0]["text"].startswith(f"[w.txt#{tag}]")
    assert (tmp_path / "w.txt").read_bytes() == b"a\r\nB\r\n"


def test_livekit_file_window_read_and_multi_op_edit_over_stdio(tmp_path):
    """End to end on a real 6,518-line LiveKit Agents file: window read, one patch with 3 ops
    far apart under one header, served tool description carries the one-header rule."""
    import shutil
    src = os.path.join(HERE, "suite", "files", "agent_activity.py")
    shutil.copy(src, tmp_path / "agent_activity.py")
    import importlib.util
    spec = importlib.util.spec_from_file_location("hashline", os.path.join(HERE, "hashline.py"))
    hl = importlib.util.module_from_spec(spec); spec.loader.exec_module(hl)
    text = open(src).read()
    tag = hl.file_tag(text)
    lines = text.splitlines()
    i882, i6221, i6417 = 882, 6221, 6417
    assert "deprecated, use endpointing instead" in lines[i882 - 1]
    assert lines[i6221 - 1] == "    def _cancel_false_interruption_timer(self) -> None:"
    patch = (f"[agent_activity.py#{tag}]\n"
             f"PUT {i882}:\n+" + lines[i882 - 1].replace("deprecated, use", "deprecated since 1.3, use") + "\n"
             f"PUT <{i6221}:\n+    # false interruption: the user spoke but said nothing; resume the agent's speech\n"
             "+    # after the timeout if no transcript arrives.\n"
             f"PUT {i6417}:\n+        # text-only sessions (simulations, chat) run without audio: no STT/TTS/VAD\n")
    out = run([{"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
               call(2, "hl_read", path="agent_activity.py", start=880, end=884),
               call(3, "hl_edit", patch=patch)], tmp_path, mode="strict")
    assert "One header per file" in out[0]["result"]["tools"][1]["description"]
    assert out[1]["result"]["content"][0]["text"].startswith(f"[agent_activity.py#{tag}]\n880:")
    assert out[2]["result"]["content"][0]["text"].startswith("edited agent_activity.py")
    import sys as _s
    _s.path.insert(0, os.path.join(HERE, "suite"))
    from tasks_lkm import BY_ID_LKM
    assert (tmp_path / "agent_activity.py").read_text() == BY_ID_LKM["lkm3"].expected()
