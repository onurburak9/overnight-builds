import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from handoff.sweep import main  # noqa: E402


def test_gap_holds_across_rates(tmp_path):
    s = main(n=300, out=tmp_path / "s.json")
    assert s["cells"] == 81 and s["gap_min"] > 0.1 and s["hardened_breaks_max"] == 0
