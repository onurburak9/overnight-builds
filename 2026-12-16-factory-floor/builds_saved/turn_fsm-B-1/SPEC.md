# Spec T2: turn_fsm

Write a single Python 3 module `turn_fsm.py` (standard library only) with a class that decides,
for a voice agent, when the user's turn has ended (time to reply) and when the user is barging in
over the agent (time to interrupt). It is driven by timestamped events and returns actions.

## API

```python
class TurnManager:
    def __init__(self, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3): ...
    def on_vad(self, t: float, speaking: bool) -> list: ...
    def on_transcript(self, t: float, text: str, final: bool) -> list: ...
    def on_agent_audio(self, t: float, playing: bool) -> list: ...
    def tick(self, t: float) -> list: ...
```

- `t` is time in seconds. Across all calls, `t` never decreases; a call with a smaller `t` than
  the previous call raises `ValueError` and changes nothing. Equal `t` is allowed. (E1)
- Every method returns a list of actions, possibly empty. An action is either
  `("reply", text, at)` or `("interrupt", at)`, where `at` is the time the action became due
  (which can be earlier than the call's `t`). The list is sorted by `at`; if two actions have the
  same `at`, `"interrupt"` comes first. (A1)
- Timers are inclusive: before a call at time `t` handles its own event, every timer due at or
  before `t` fires (in time order) and its action is included in that call's result. `tick(t)`
  only does this. (A2)
- `on_vad` with the same value as the current VAD state (e.g. `True` while already speaking) is
  ignored. VAD starts as not speaking; agent audio starts as not playing. (E2)

## Words

- The words of a text are its whitespace-separated pieces, lowercased, with the characters
  `, . ? !` stripped from both ends; empty pieces are dropped. (W1)
- Backchannel words: `yeah`, `uh-huh`, `mm-hmm`, `ok`, `okay`, `right`, `sure`. Content words
  are words that are not backchannel words. (W2)

## The user turn and replying

- The user turn buffer holds the final transcripts received since the last reply, in order. The
  reply text is those finals joined with single spaces, each stripped of leading/trailing
  whitespace; empty finals add nothing. The latest partial transcript since the last final is
  also remembered ("pending partial"); a final clears it. (R1)
- When the user is not speaking (VAD off) and the buffer is not empty, a reply is due at
  `vad_off + silence`, where `vad_off` is the time VAD last went off and `silence` is
  `min_silence` if the last final's text (stripped) ends with `.`, `?` or `!`, else
  `slow_silence`. (R2)
- If the buffer is empty but there is a pending partial with at least one word, and VAD is off,
  a reply with the partial's text (stripped) is due at `vad_off + max_wait`. (R3)
- If a final arrives while VAD is off and its computed due time is already at or before `t`, the
  reply fires at `t` (so `at == t`). (R4)
- VAD turning on cancels any due reply (the buffer and pending partial are kept; the timer is
  computed again from the next VAD off). (R5)
- After a reply fires, the buffer and pending partial are cleared. A reply never fires with
  empty text. Transcripts before the first VAD event count normally (VAD is off). (R6)

## Barge-in while the agent is speaking

- While agent audio is playing and no interrupt has fired during this playback:
  - If VAD is on, an interrupt is due at `start + interrupt_min`, where `start` is the later of
    the time VAD went on and the time playback started. VAD going off, or playback stopping,
    before that cancels it. (B1)
  - A transcript (partial or final) with at least 2 content words fires an interrupt at `t`
    (if one is not already due earlier), and the transcript is then handled as normal user
    speech. (B2)
  - Any other transcript (fewer than 2 content words) is ignored: it is not added to the
    buffer and does not replace the pending partial. (B3)
- At most one interrupt fires per playback. After an interrupt, until playback stops,
  transcripts are handled normally. A new playback (`on_agent_audio(t, True)` after `False`)
  can be interrupted again. (B4)
- `on_agent_audio(t, True)` while VAD is already on starts the interrupt timer from `t`. (B5)
