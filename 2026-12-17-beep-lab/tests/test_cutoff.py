import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import eval_cutoff

def test_wilson_bounds():
    lo, hi = eval_cutoff.wilson(0, 78)
    assert lo == 0.0 and 0.04 < hi < 0.06
    lo, hi = eval_cutoff.wilson(39, 78)
    assert lo < 0.5 < hi

def test_policies_listed_once():
    assert len(eval_cutoff.POL) == len(set(eval_cutoff.POL)) == 5
