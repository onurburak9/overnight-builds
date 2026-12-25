import pytest
from handoff_adaptive import NO_EDGE, one
from handoff_with_audio import WAYS


@pytest.mark.parametrize("verdict, speaks, moved", [("vad", 2.0, False), ("interruption", 2.0, False), ("listening noise", 2.0, True), ("listening noise", 0.1, False), (NO_EDGE, 0.1, True)])
def test_what_the_detector_says_decides_after_the_first_second(verdict, speaks, moved):
    assert one((verdict, WAYS[0], speaks, False))["handed_over"] is moved
    assert one((verdict, WAYS[1], speaks, False))["handed_over"]
