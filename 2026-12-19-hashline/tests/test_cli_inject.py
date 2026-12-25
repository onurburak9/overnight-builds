"""hl_cli.py's .hl_inject test hook: another writer's change lands just before the Nth edit call."""
import json
import os
import re
import subprocess
import sys

CLI = os.path.join(os.path.dirname(__file__), "..", "hl_cli.py")


def run(root, *args, inject=True):
    env = {**os.environ, "HASHLINE_ROOT": str(root)}
    env.pop("HASHLINE_MODE", None)
    env.pop("HL_INJECT_FILE", None)
    if inject:
        env["HL_INJECT_FILE"] = str(root / ".hl_inject")
    return subprocess.run([sys.executable, "-I", CLI, *args], cwd=root, capture_output=True,
                          text=True, env=env).stdout


def setup(tmp_path, mode):
    (tmp_path / "f.txt").write_text("a\nb\nc\n")
    (tmp_path / ".hl_mode").write_text(mode)
    (tmp_path / ".hl_inject").write_text(json.dumps(
        [{"before_edit": 1, "path": "f.txt", "old": "a\n", "new": "a\nX\n"}]))
    tag = re.search(r"#([0-9a-f]{4})\]", run(tmp_path, "read", "f.txt")).group(1)
    (tmp_path / "p.txt").write_text(f"[f.txt#{tag}]\nPUT 3:\n+C\n")
    return tmp_path


def test_strict_refuses_after_inject(tmp_path):
    root = setup(tmp_path, "strict")
    out = run(root, "edit", "p.txt")
    assert out.startswith("ERROR stale_tag")
    assert (root / "f.txt").read_text() == "a\nX\nb\nc\n"


def test_rebase_carries_edit_through_inject(tmp_path):
    root = setup(tmp_path, "rebase")
    out = run(root, "edit", "p.txt")
    assert "rebased" in out
    assert (root / "f.txt").read_text() == "a\nX\nb\nC\n"


def test_inject_fires_once(tmp_path):
    root = setup(tmp_path, "rebase")
    run(root, "edit", "p.txt")
    tag = re.search(r"#([0-9a-f]{4})\]", run(root, "read", "f.txt")).group(1)
    (root / "p2.txt").write_text(f"[f.txt#{tag}]\nPUT 1:\n+A\n")
    run(root, "edit", "p2.txt")
    assert (root / "f.txt").read_text() == "A\nX\nb\nC\n"


def test_inject_off_without_env(tmp_path):
    root = setup(tmp_path, "strict")
    out = run(root, "edit", "p.txt", inject=False)
    assert out.startswith("edited")
    assert (root / "f.txt").read_text() == "a\nb\nC\n"
    assert not (root / ".hl_edits").exists()


def test_inject_refuses_path_outside_root(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    victim = tmp_path / "victim.txt"
    victim.write_text("SAFE\n")
    setup(root, "rebase")
    (root / ".hl_inject").write_text(json.dumps(
        [{"before_edit": 1, "path": "../victim.txt", "old": "SAFE", "new": "CLOBBERED"}]))
    run(root, "edit", "p.txt")
    assert victim.read_text() == "SAFE\n"
    assert "outside the root" in (root / ".hl_log").read_text()


def test_inject_refuses_non_unique_anchor(tmp_path):
    root = setup(tmp_path, "rebase")
    (root / ".hl_inject").write_text(json.dumps(
        [{"before_edit": 1, "path": "f.txt", "old": "\n", "new": "\nZ\n"}]))
    out = run(root, "edit", "p.txt")
    assert out.startswith("edited")
    assert (root / "f.txt").read_text() == "a\nb\nC\n"
    assert "found 3 times" in (root / ".hl_log").read_text()


def test_after_ok_edits_fires_once_after_successes(tmp_path):
    (tmp_path / "f.txt").write_text("a\nb\nc\n")
    (tmp_path / ".hl_mode").write_text("strict")
    (tmp_path / ".hl_inject").write_text(json.dumps(
        [{"after_ok_edits": 1, "path": "f.txt", "old": "c\n", "new": "c # mate\n"}]))
    def edit(body):
        tag = re.search(r"#([0-9a-f]{4})\]", run(tmp_path, "read", "f.txt")).group(1)
        (tmp_path / "p.txt").write_text(f"[f.txt#{tag}]\n{body}")
        return run(tmp_path, "edit", "p.txt")
    assert edit("PUT 1:\n+A\n").startswith("edited")          # ok edit 1; nothing fired yet
    assert (tmp_path / "f.txt").read_text() == "A\nb\nc\n"
    assert edit("PUT 2:\n+B\n").startswith("ERROR")           # fired just before: tag stale
    assert edit("PUT 2:\n+B\n").startswith("edited")          # does not fire again
    assert (tmp_path / "f.txt").read_text() == "A\nB\nc # mate\n"
