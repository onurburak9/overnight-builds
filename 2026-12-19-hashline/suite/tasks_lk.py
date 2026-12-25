"""LiveKit round r4 (Dec 20, 1:17 run): 6 voice-agent edits on a real LiveKit Agents source file,
livekit-agents/livekit/agents/voice/audio_recognition.py (2,672 lines, Apache-2.0, commit 35ad2fe
of github.com/livekit/agents, Dec 18 2026). Same rules as tasks.py: agents see the instruction and
the numbered file only."""
from __future__ import annotations

from tasks import Task, once, nth_replace

F = "audio_recognition.py"


def _l1(t):  # VAD silence margin, one line
    return once(t, "        required = (MIN_SILENCE_DURATION_MS + 50) / 1000\n",
                "        required = (MIN_SILENCE_DURATION_MS + 100) / 1000\n")


def _l2(t):  # 3rd of 3 identical lines, inside _clear_user_turn
    old = "        self._turn_tracker = _UserTurnTracker()\n"
    return nth_replace(t, old, old + "        self._overlap_open = False\n", 3, expect=3)


def _l3(t):  # first line of _on_end_of_speech body; `if self._speaking:` occurs 3 times
    old = ("    ) -> None:\n        if self._speaking:\n            self._endpointing.on_end_of_speech(\n")
    new = ("    ) -> None:\n        logger.debug(\"end of speech\", extra={\"ended_at\": ended_at})\n"
           "        if self._speaking:\n            self._endpointing.on_end_of_speech(\n")
    return once(t, old, new)


def _l4(t):  # far down: new keyword parameter in _end_eou_wait_span
    old = "        turn_snapshot: _TurnSnapshot | None = None,\n    ) -> None:\n"
    return once(t, old, "        turn_snapshot: _TurnSnapshot | None = None,\n        reason: str | None = None,\n    ) -> None:\n")


def _l5(t):  # two adjacent lines of one error message
    t = once(t, 'is too low for the TurnDetector. "\n', 'is too low for the streaming TurnDetector. "\n')
    return once(t, "f\"Raise the VAD's min_silence_duration", "f\"Set the VAD's min_silence_duration")


def _l6(t):  # delete one comment line
    return once(t, "            # a manual commit owns its snapshot, so only detected turns are dropped here\n", "")


TASKS_LK = [
    Task("lk1", "lk", F, "In `_check_vad_silence_requirement`, change the safety margin added to `MIN_SILENCE_DURATION_MS` from 50 to 100 (so the line reads `required = (MIN_SILENCE_DURATION_MS + 100) / 1000`).", _l1),
    Task("lk2", "lk", F, "In `_clear_user_turn` only, add the line `self._overlap_open = False` directly after `self._turn_tracker = _UserTurnTracker()`, at the same indentation. The same `_turn_tracker` line elsewhere in the file stays as it is, with nothing added.", _l2),
    Task("lk3", "lk", F, "In `_on_end_of_speech`, add `logger.debug(\"end of speech\", extra={\"ended_at\": ended_at})` as the first line of the method body, before `if self._speaking:`.", _l3),
    Task("lk4", "lk", F, "Add a new keyword-only parameter `reason: str | None = None,` to `_end_eou_wait_span`, as the last parameter, on its own line after `turn_snapshot: _TurnSnapshot | None = None,`. Change nothing else.", _l4),
    Task("lk5", "lk", F, "In the ValueError raised by `_check_vad_silence_requirement`, change `too low for the TurnDetector` to `too low for the streaming TurnDetector`, and change `Raise the VAD's` to `Set the VAD's`. Keep the rest of both lines.", _l5),
    Task("lk6", "lk", F, "In `_clear_user_turn`, delete the comment line `# a manual commit owns its snapshot, so only detected turns are dropped here`. Keep the code under it.", _l6),
]
BY_ID_LK = {t.id: t for t in TASKS_LK}
