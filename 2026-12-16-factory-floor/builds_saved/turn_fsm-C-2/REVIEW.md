# Review: turn_fsm.py against SPEC.md (T2)

Reviewer read only SPEC.md and turn_fsm.py. No code was changed. Each finding was checked
by calling the module directly with `python3 -I -c` (outputs quoted). Findings are listed
most severe first. Clauses where I found no difference are listed at the end.

## 1. R6/R2: `vad_off` before any VAD event is hard-coded to 0.0 (ambiguous in the spec; likely to matter)

The spec says transcripts before the first VAD event "count normally (VAD is off)" but does not
say what `vad_off` is then. The code uses `self._vad_off_t = 0.0`. So the result depends on how
far the clock is from 0:

- `TurnManager().on_transcript(100, 'hello', True)` gives `[('reply', 'hello', 100)]`. The reply
  fires as soon as the final arrives, with no silence wait at all, because `0 + 1.2 <= 100`.
- `TurnManager().on_transcript(-5, 'hello.', True)` gives `[]`, then `tick(0.5)` gives
  `[('reply', 'hello.', 0.5)]`. That is a 5.5 s wait, not 0.5 s.

With a wall-clock style `t` (for example `time.monotonic()`), every transcript before the first
VAD event therefore replies at once. Another reading is that `vad_off` is the time of the first
call, or of the transcript itself. If the tests use that reading, these cases fail. This needs a
decision in the spec. If 0.0 is intended, the spec should say so.

## 2. R2: "the last final's text" when the last final was empty

The code takes the punctuation from the last *non-empty* final in the buffer, because empty
finals are never appended. The spec says `silence` depends on "the last final's text
(stripped)". An empty final is still a final, and its stripped text does not end in `. ? !`, so
it would give `slow_silence`.

Input: `on_vad(0,True)`, `on_transcript(0.5,'Hello.',True)`, `on_transcript(0.6,'  ',True)`,
`on_vad(1.0,False)`, `tick(1.5)`.
Code: `[('reply', 'Hello.', 1.5)]` (min_silence).
Other reading: no reply at 1.5. The reply comes at `tick(2.2)` (slow_silence).
R1's "empty finals add nothing" supports the code's reading, so this is ambiguous, not a clear bug.

## 3. R3/R4 (and A1): a partial whose due time is already past is reported at `t`, not at its due time

R4 says only that a *final* whose due time has already passed fires at `t`. For a partial (R3),
the spec gives no such rule. A1 says `at` "can be earlier than the call's `t`", so `at = vad_off +
max_wait` is a possible reading. The code clamps every timer that the current event creates to
`t` (`_end` with `clamp=True`).

Input: `TurnManager().on_transcript(5, 'hi there', False)`.
Code: `[('reply', 'hi there', 5)]`.
Other reading: `[('reply', 'hi there', 3.0)]`.

Under either reading, a partial that arrives after `vad_off + max_wait` of silence fires a reply
at once, on the partial's text. That follows from the spec, but it may not be intended.

## 4. A2/B1/R2: due times are float sums, so exact-boundary ticks can miss or report odd `at`

Due times are computed as `start + interrupt_min` and `vad_off + silence` in binary floating
point, with no tolerance:

- `on_agent_audio(0,True)`, `on_vad(0.6,True)`, `tick(0.9)` gives
  `[('interrupt', 0.8999999999999999)]`. A test expecting `at == 0.9` fails.
- `TurnManager(min_silence=0.2)`: `on_transcript(0,'Hi.',True)`, `on_vad(0.05,True)`,
  `on_vad(0.1,False)`, `tick(0.3)` gives `[]`, although the reply is "due at 0.3" and timers are
  inclusive (A2). The reply only comes at `tick(0.31)`, with `at=0.30000000000000004`.

This is arguably inherent to float time, but tests written with exact decimal times may fail.

## 5. E1: NaN time is accepted and stops the monotonic check from working

`tick(float('nan'))` is accepted and stores NaN as the last time. The next call, `tick(1)`, is
accepted because `1 < nan` is False. Only after that does the check work again. The spec does not
mention NaN, so this has low severity.

## 6. Minor or interpretive points (no divergence found, but worth a test)

- **B2 when VAD is off.** A transcript with 2 or more content words interrupts even when VAD is
  off. That matches the spec text ("A transcript ... fires an interrupt at `t`").
- **B3 for an ignored final.** It does not clear the pending partial: after
  `on_transcript(0,'hello there',False)`, `on_agent_audio(1,True)` and
  `on_transcript(1.1,'okay',True)`, the partial is still `'hello there'`. That is consistent with
  "ignored".
- **R2 while the agent is playing.** A reply can come due and fire while agent audio is playing.
  The spec does not forbid this.
- **Non-bool arguments.** `speaking` and `playing` are passed through `bool()`, so the string
  `'no'` counts as True. The spec does not cover this.

## Clauses checked with no divergence found

- **E1:** a smaller `t` raises before any state change. State was unchanged after the
  ValueError (checked).
- **E2:** a repeated VAD or audio value is ignored, but due timers still fire. Both start
  off.
- **A1:** results are sorted by `at`, and an interrupt comes before a reply at the same `at`.
- **A2:** timers due at or before `t` fire, in order, before the event. An interrupt due
  exactly when VAD goes off still fires (`on_vad(1,True)` then `on_vad(1.3,False)` gives
  `[('interrupt', 1.3)]`).
- **W1, W2:** word splitting, lowercasing, stripping of `, . ? !` and the backchannel set
  all match.
- **R1:** finals are stripped and joined with single spaces. Empty finals are skipped, and a
  final clears the partial.
- **R5:** VAD on cancels the reply but keeps the buffer.
- **R6:** the buffer and partial are cleared after a reply, and a reply never has empty
  text.
- **B1, B4, B5:** the interrupt is due at `max(vad_on, play_start) + interrupt_min`. VAD off
  or playback stopping cancels it. There is one interrupt per playback, and it resets on a new
  playback.
- **B2:** the interrupt fires at `t`, then the transcript is handled normally. A worked example
  gave `[('interrupt', 0.2)]` and later `('reply', 'stop please', 1.7)`.
