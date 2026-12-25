import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from voicechecks import Turn, clock, mirror, words
import example_other_agent as ex

T = Turn
def test_clock():
    assert clock([T("agent", 0, 3), T("caller", 4, 5), T("agent", 6, 8)]) == []
    assert "kept talking for 3.0" in clock([T("agent", 0, 7), T("caller", 4, 5)])[0]
    assert "while the caller was speaking" in clock([T("caller", 4, 7), T("agent", 5, 8)])[0]
    assert "silence" in clock([T("caller", 0, 1), T("agent", 7, 8)])[0]
    assert clock([T("agent", 0, 1), T("caller", 9, 10)]) == []  # the caller's silence isn't the agent's fault
    assert "silence" in clock([T("agent", 0, 1), T("agent", 9, 10)], busy=[(0.5, 9)])[0]

def test_words_make_formats_equal():
    assert words("9.30") == words("nine thirty")
    assert words("March 5th, 1990") == ["march", "five", "nineteen", "ninety"]
    assert words("**K** 4 1") == words("K41")

def test_mirror():
    assert mirror(["Your code is K 4 1. Goodbye!"], ["your code is K41 goodbye"]) == []
    assert mirror(["Hi. Your code is K 4 1. Goodbye!"], ["hi"])[0].startswith("in the history, never heard")
    assert mirror(["Hi."], ["hi your code is k 4 1"])[0].startswith("heard, not in the history")

def test_other_agent():
    assert ex.check(ex.Fixed) == ([], [])
    c, m = ex.check(ex.Broken)
    assert c == [] and "seven four two nine" in m[0]
