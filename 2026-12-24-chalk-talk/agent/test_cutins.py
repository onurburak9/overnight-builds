"""The counter against real audio through LiveKit's own detectors (see test_hold.py for the call)."""
import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from cutins import CUTS, GAP, TURNS, CutIns
from prometheus_client import generate_latest
from test_hold import call

def watch(*a, **k):
    got = []; w = CutIns(on_case=got.append); asyncio.run(call(*a, watch=w, **k)); return w, got

def test_a_cut_in_with_a_touch():
    w, got = watch(False, 1.6, [0.4], 5.0, delay=0.3)
    assert (w.turns, w.cuts) == (2, 1) and got[0].first_half == "five sets a screen for him" and got[0].touched and 1.3 < got[0].gap < 1.8, got
    assert 'voice_cut_ins_total{answer="' in generate_latest().decode()

def test_a_cut_in_without_a_touch():
    w, got = watch(False, 1.6, [], 5.0, delay=0.3); assert w.cuts == 1 and not got[0].touched, got

def test_the_hold_takes_it_away():
    w, got = watch(True, 1.6, [0.4], 5.0); assert (w.turns, w.cuts) == (1, 0), got

def test_one_whole_sentence_is_no_cut_in():
    w, _ = watch(False, None, [], 3.5, delay=0.3); assert (w.turns, w.cuts) == (1, 0)

def test_a_later_turn_is_no_cut_in():
    w, _ = watch(False, 2.8, [], 6.0, delay=0.3); assert (w.turns, w.cuts) == (2, 0)
