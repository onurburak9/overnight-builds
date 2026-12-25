"""Speed of the hashline core on real files of growing size (Dec 20, 1:17 run).

For each file: tag + full read view, a one-line edit in strict mode (tag matches), and the same
edit in rebase mode after another writer added 3 lines at the top (difflib line map over the
whole file). Prints a table and writes results/speed.json.

  python3 -I bench_speed.py FILE [FILE ...]"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hashline as hl  # noqa: E402


def best(fn, n=5):
    t = []
    for _ in range(n):
        a = time.perf_counter()
        fn()
        t.append(time.perf_counter() - a)
    return min(t) * 1000


def one(path: Path, reps: int = 1) -> dict:
    text = path.read_text() * reps
    lines = text.splitlines(keepends=True)
    n = len(lines)
    tag = hl.file_tag(text)
    target = n * 3 // 4  # an ordinary line three quarters down
    patch = f"[f#{tag}]\nPUT {target}:\n+{lines[target - 1].rstrip(chr(10))}  # edited\n"
    sec = hl.parse_patch(patch)[0]
    shifted = "# a\n# b\n# c\n" + text
    out_s, _ = hl.apply_ops(text, sec, "strict")
    out_r, info = hl.apply_ops(shifted, sec, "rebase", snapshot=text)
    assert info["rebased"] and out_r == "# a\n# b\n# c\n" + out_s
    return {"file": path.name, "copies": reps, "lines": n, "chars": len(text),
            "read_ms": round(best(lambda: hl.read_view("f", text)), 2),
            "strict_edit_ms": round(best(lambda: hl.apply_ops(text, sec, "strict")), 2),
            "rebase_edit_ms": round(best(lambda: hl.apply_ops(shifted, sec, "rebase", snapshot=text), 3), 2)}


if __name__ == "__main__":
    rows = []
    for f in sys.argv[1:]:
        for reps in (1, 4):
            rows.append(one(Path(f), reps))
            print(rows[-1], flush=True)
    (HERE / "results" / "speed.json").write_text(json.dumps({"rows": rows}, indent=1))
