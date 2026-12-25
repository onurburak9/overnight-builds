"""Real voices, so it needs the speech models: SPEECH_MODELS=... python -m pytest tests/test_transfer_task.py"""
import os
import pytest
from transfer_task import VOICES, one

pytestmark = pytest.mark.skipif(not os.path.isdir(os.environ.get("SPEECH_MODELS", "")), reason="set SPEECH_MODELS")


@pytest.mark.parametrize("way, fixed, ok", [("same reply", False, True), ("wait_for_playout", False, False), ("wait_for_playout", True, True)])
def test_the_task_needs_the_line_when_the_tool_waits_first(way, fixed, ok):
    got = one((way, fixed, False, 0.5, VOICES[0], ""))
    assert got["tool"] and bool(got["returned"]) is ok
