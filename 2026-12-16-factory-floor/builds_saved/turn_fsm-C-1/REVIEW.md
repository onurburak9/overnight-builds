# Review of turn_fsm.py against SPEC.md (T2)

Each clause was checked against the code. Findings are listed most severe first, and each one comes with a concrete input. "Confirmed" means the input was run against the module.
Every clause not listed (A1 ordering, A2 inclusive firing before the event, E2, W1, W2, R1, R5,
B1-B5) matched in reading and in probes.

## 1. R2/R3/B1 — float due times can miss "inclusive" firing (confirmed, medium)
Due times are computed as `vad_off + silence` (or `start + interrupt_min`) in binary floating point.
So a timer that is exactly due by the spec's arithmetic can land just after `t`, and A2's "due at or before t" then fails.
```
m = TurnManager(min_silence=0.2)
m.on_transcript(0, "hi.", True); m.on_vad(0.1, True); m.on_vad(0.1, False)
m.tick(0.3)   # spec: [("reply","hi.",0.3)]   code: []
m.tick(0.31)  # code: [("reply","hi.",0.30000000000000004)]
```
The reply fires late, and its `at` is not the expected 0.3, so tests that compare for equality fail.
Interrupts are affected the same way when `start + interrupt_min` rounds up.

## 2. R2 — "last final's text" when the last final was empty (ambiguous, confirmed difference)
The code keeps only non-empty finals, so the silence is chosen from the last *non-empty* final. On a
literal reading, the last final received is the empty one, which does not end in `.?!`, so the
silence should be `slow_silence`.
```
m = TurnManager()
m.on_vad(0, True); m.on_transcript(1, "hello there.", True); m.on_transcript(1, "", True)
m.on_vad(2, False)
m.tick(2.5)   # code: reply at 2.5 (min_silence)   literal spec: nothing until 3.2
```
The spec's "empty finals add nothing" supports the code's reading. Flag it for the spec author.

## 3. R2/R3/R6 — vad_off before any VAD event is assumed to be 0.0 (ambiguous)
The spec says transcripts before the first VAD event count with VAD off, but it never defines `vad_off`
for that case. The code uses 0.0, and this has two visible effects:
- With a large clock, a transcript received before any VAD event replies at once:
  `on_transcript(1000, "hello", True)` returns `[("reply","hello",1000)]` (due 1.2 ≤ 1000, so R4 clamps it).
- With negative times, the reply is delayed until after 0:
  `on_transcript(-10, "hi.", True); tick(-9)` gives `[]`, and the reply only fires at `tick(0.5)` (confirmed).
Another reasonable choice is the time of the first call or of the transcript itself. The spec needs to say which.

## 4. R4 applied to partials too (ambiguous, minor)
R4 only talks about a final. The code also clamps an R3 partial reply to `at == t` when it is already
overdue. Example: `on_transcript(5, "so what", False)` with no VAD gives due 3.0 ≤ 5, so the code
returns `[("reply","so what",5)]`. This is consistent with A2 and R4 in spirit. An alternative reading is
`at = 3.0`, but A2 cannot apply because the timer did not exist before the call.

## 5. E1 — NaN time is accepted and disables the monotonic check (low)
`tick(1); tick(float("nan"))` does not raise. `_last_t` becomes NaN, after which `tick(0)` is
also accepted (confirmed). The spec only requires that a smaller `t` raises, so this is outside it, but it
does break the E1 guarantee for every later call.

## 6. E1 "changes nothing" / partial updates on bad input (low, outside spec)
`_begin` records `t` and fires timers before the event's own argument is validated. For example,
`on_transcript(0.2, 5, True)` raises AttributeError after `_last_t` has become 0.2 and after any due
timers were consumed, and their actions are lost. Bad types are out of spec, but the method is not atomic.

## 7. Agent-audio same-value calls are ignored (consistent, noted)
`on_agent_audio(t, True)` while already playing neither restarts B1's `start` nor resets the
one-interrupt limit. B4 only defines a new playback as True after False, so this matches the spec.
The spec has no E2-style statement for agent audio, though.

## No other differences found
The following were checked and behave as the spec says:
- A1 sort with interrupt first on ties, including a B2 interrupt and a reply both at `t`.
- B2 interrupt then normal handling (`stop now` during playback: interrupt at 1.1, and later the partial reply).
- B3 ignoring a final with fewer than 2 content words, which also does not clear the pending partial.
- B1 cancel on VAD off or playback stop, with a timer that is due exactly at the event time firing first.
- B5, R5 and R6 clearing.
