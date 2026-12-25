import json, os, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import stream_rules as S

RULES = json.load(open(os.path.join(HERE, "rules.example.json")))


def run(event):
    p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "stream_rules.py"),
                        os.path.join(HERE, "rules.example.json")],
                       input=json.dumps(event), capture_output=True, text=True, timeout=20)
    return p.returncode, p.stderr


def test_write_with_sleep_blocked():
    rc, err = run({"tool_name": "Write", "tool_input": {"file_path": "agent.py", "content": "import time\ntime.sleep(1)\n"}})
    assert rc == 2 and "asyncio.sleep" in err


def test_clean_edit_passes():
    rc, err = run({"tool_name": "Edit", "tool_input": {"file_path": "agent.py", "old_string": "a", "new_string": "logger.info('x')"}})
    assert rc == 0 and err == ""


def test_path_filter():
    ev = {"tool_name": "Write", "tool_input": {"file_path": "README.md", "content": "print(x)\n"}}
    assert S.check(ev, RULES) == []


def test_hashline_patch_body_checked_not_header():
    ev = {"tool_name": "mcp__hashline__hl_edit",
          "tool_input": {"patch": "[agent.py#1a2b]\nPUT 3:\n+    print('debug')\n"}}
    assert [r["name"] for r in S.check(ev, RULES)] == ["no-print-in-agents"]


def test_multiedit_and_two_rules():
    ev = {"tool_name": "MultiEdit", "tool_input": {"file_path": "a.py", "edits": [
        {"old_string": "x", "new_string": "print(1)"}, {"old_string": "y", "new_string": "time.sleep(2)"}]}}
    assert len(S.check(ev, RULES)) == 2


def test_unreadable_input_never_blocks():
    p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "stream_rules.py"),
                        os.path.join(HERE, "rules.example.json")], input="not json",
                       capture_output=True, text=True, timeout=20)
    assert p.returncode == 0


def test_secret_rule_any_file():
    ev = {"tool_name": "Write", "tool_input": {"file_path": ".env.example", "content": "LIVEKIT_API_SECRET = 'abc'\n"}}
    assert [r["name"] for r in S.check(ev, RULES)] == ["no-hardcoded-keys"]
