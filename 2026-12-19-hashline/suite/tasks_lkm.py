"""LiveKit multi-site round r5 (Dec 20, 1:17 run): 3 tasks with 2-3 edit sites each, far apart, on
LiveKit Agents' livekit-agents/livekit/agents/voice/agent_activity.py (6,518 lines, Apache-2.0,
commit 35ad2fe of github.com/livekit/agents). Multi-site tasks feed the chain trial (several edits
from one read). Same rules as tasks.py."""
from __future__ import annotations

from tasks import Task, once, nth_replace

F = "agent_activity.py"
CMT = "        # this resolves to the fixed value from either agent or session instead of the dynamic one\n"


def _m1(t):  # same comment twice, both replaced, one line each
    new = "        # deprecated: read endpointing_opts instead\n"
    t = nth_replace(t, CMT, new, 1, expect=2)
    return once(t, CMT, new)


def _m2(t):  # two inserts ~100 lines apart near the end of the file
    t = once(t, "    def _start_false_interruption_timer(self, timeout: float) -> None:\n",
             "    def _start_false_interruption_timer(self, timeout: float) -> None:\n"
             "        logger.debug(\"false interruption timer started\", extra={\"timeout\": timeout})\n")
    return once(t, '        """Disable VAD interruption after the backchannel boundary expires."""\n',
                '        """Disable VAD interruption after the backchannel boundary expires."""\n'
                '        logger.debug("disabling vad interruption soon")\n')


def _m3(t):  # three sites spread over the file: early message, a 2-line insert, a late comment
    t = once(t, 'deprecated, use endpointing instead"\n', 'deprecated since 1.3, use endpointing instead"\n')
    t = once(t, "    def _cancel_false_interruption_timer(self) -> None:\n",
             "    # false interruption: the user spoke but said nothing; resume the agent's speech\n"
             "    # after the timeout if no transcript arrives.\n"
             "    def _cancel_false_interruption_timer(self) -> None:\n")
    return once(t, "        # text simulations run without audio: no STT/TTS/VAD\n",
                "        # text-only sessions (simulations, chat) run without audio: no STT/TTS/VAD\n")


TASKS_LKM = [
    Task("lkm1", "lkm", F, "In both `min_endpointing_delay` and `max_endpointing_delay`, replace the comment line `# this resolves to the fixed value from either agent or session instead of the dynamic one` with `# deprecated: read endpointing_opts instead` (same indentation). Change nothing else.", _m1),
    Task("lkm2", "lkm", F, "Add a debug log line as the first line of two methods' bodies: in `_start_false_interruption_timer`, before `self._cancel_false_interruption_timer()`, add `logger.debug(\"false interruption timer started\", extra={\"timeout\": timeout})`; in `_disable_vad_interruption_soon`, right after its docstring, add `logger.debug(\"disabling vad interruption soon\")`.", _m2),
    Task("lkm3", "lkm", F, "Make three changes: (1) in the deprecation warning about `min_endpointing_delay and max_endpointing_delay`, change `are deprecated, use endpointing instead` to `are deprecated since 1.3, use endpointing instead`; (2) directly above `def _cancel_false_interruption_timer(self) -> None:` add two comment lines at method indentation: `# false interruption: the user spoke but said nothing; resume the agent's speech` and `# after the timeout if no transcript arrives.`; (3) in `_text_only`, change the comment `# text simulations run without audio: no STT/TTS/VAD` to `# text-only sessions (simulations, chat) run without audio: no STT/TTS/VAD`.", _m3),
]
BY_ID_LKM = {t.id: t for t in TASKS_LKM}
