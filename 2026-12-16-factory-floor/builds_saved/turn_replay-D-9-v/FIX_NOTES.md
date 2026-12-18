# FIX_NOTES: turn_replay.py

## Finding 1: a partial after a finished final made the user wait `max_wait` -> FIXED
Quoted spec: "reply after a short silence if their last final transcript looks finished ...,
a longer one if not, and if we only have a partial transcript, wait up to `max_wait`."
The code used the *newest* transcript, so a partial after a final made it wait `max_wait`. That is
not "only a partial". `_deadline` now decides by the segment's last final (`min_silence` if it
ends in . ? !, otherwise `slow_silence`). It uses `max_wait` only when the segment has no final.
The rule that the decision is never earlier than the final that made it possible is kept.
Review input now gives reply_at 1.5 (was 4.0).

## Finding 2: real words said over the agent were missed when the transcript arrived after the agent stopped -> FIXED
Quoted spec: "If the user talks over the agent for long enough, or says something real (not just
"yeah" / "ok"), count an interrupt."
The user spoke over the agent, and the words are what count, not when STT delivered them. `on_stt`
no longer requires agent audio to be playing when the transcript arrives. A transcript for a
segment that overlapped agent audio is enough. Unchanged: the interrupt `at` is still the
transcript's time, and `turn` is still the latest decided turn. Review input now gives
interrupts == [{"at": 3.4, "turn": 1}], turn 1 interrupted, and "stop please" as turn 2.

## Open questions (spec silent)
None of these were changed: backchannel word list, dropping speech over the agent, late
transcripts, empty segments, decisions after `end`, config mid-silence, interrupt-turn
attribution, error-code precedence, tool attribution, percentile method, and the others.

## Checks run
- pytest: the 6 original tests plus 2 new regression tests, one per finding. All 8 pass.
- Fuzz: 3000 random messy logs through replay + report. No exceptions.
