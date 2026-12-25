import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).parent.parent))
from handoff_with_audio import WAYS, one

@pytest.mark.parametrize("way, speaks, moved", [(WAYS[0], None, True), (WAYS[0], 0.1, False), (WAYS[0], 1.0, False), (WAYS[1], 0.1, True), (WAYS[1], 1.0, True), (WAYS[2], 1.0, True)])
def test_thanks_during_the_announcement(way, speaks, moved):
    r = one((way, 1.0, speaks, False))
    assert r["handed_over"] is moved
    if not moved: assert r["output"] == ["the agent handoff was interrupted and did not happen"]

@pytest.mark.parametrize("shape, moved", [("announce", False), ("silent", True), ("say in tool", True), ("say, awaited", True)])
def test_only_an_announcement_in_the_same_reply_is_at_risk(shape, moved):
    import handoff_variants
    assert handoff_variants.one((shape, 1.0, 2.5, False))["handed_over"] is moved
