# Review of turn_fsm.py against SPEC.md (T2)

Clause-by-clause read of the spec against the code, most severe first. Each item has a concrete
input. "Confirmed" means I ran it against the module; "ambiguous" means the spec allows more than
one reading and the code picks one.

## 1. `vad_off` before any VAD event is hard-coded to 0.0 (R3/R6; ambiguous, likely wrong): confirmed

`_vad_off_t = 0.0` at construction. R6 says transcripts before the first VAD event "count
normally (VAD is off)" but never says what `vad_off` is then. With absolute or large timestamps,
the code treats the user as silent since t=0, so a reply is due immediately:

```python
m = TurnManager()
m.on_transcript(100, "what is", False)   # -> [("reply", "what is", 100)]
```

A partial fires a reply at once, with no `max_wait` grace. With negative times it goes the other
way: `on_transcript(-10, "hi.", True)` makes nothing fire until t=0.5, 10.5 s later. Other readings
the spec allows: the time of the first call, or the transcript's own time. Either would give
`("reply", "what is", 103.0)` here.

## 2. Inclusive timers miss because of float addition (A2, B1, R2/R3): confirmed

Due times are computed as `start + interval` in floats and compared with `<= t`, so a call at the
nominal due time can miss:

```python
m = TurnManager()
m.on_agent_audio(0, True)
m.on_vad(1.1, True)
m.tick(1.4)    # -> []   (1.1 + 0.3 == 1.4000000000000001)
```

Per spec (B1 + A2 inclusive) the interrupt is due at 1.4 and should fire with `at == 1.4`. The same
risk applies to every reply timer. Also, any `at` that is reported is the raw float sum (for
example 1.4000000000000001), so tests that compare `at` with `==` can fail.

## 3. A partial whose R3 due time has already passed fires at `t` in the same call (R3/R4; ambiguous): confirmed

R4 clamps to `at == t` only for a *final*. The post-handler `_fire_due(t, clamp=True)` also clamps
partials and any other newly due timer:

```python
m = TurnManager()
m.on_vad(0, True); m.on_vad(1, False)
m.on_transcript(10, "hello there", False)   # -> [("reply", "hello there", 10)]
```

The spec does not say whether that reply fires now at `t`, or only on the next call. It could not
use `at = 4.0`, because the partial did not exist at time 4. The code's choice is reasonable, but
it goes beyond what R4 states.

## 4. Which final counts as "the last final" for silence (R2; ambiguous): confirmed

The code looks at the last *non-empty* final in the buffer. An empty final is not stored, so it
does not change the silence. The spec says "the last final's text (stripped)", which could mean
the last final received, even an empty one. Stripped, an empty final does not end in punctuation,
so it would select `slow_silence`.

```python
m = TurnManager()
m.on_vad(0, True); m.on_vad(1, False)
m.on_transcript(1.1, "hello.", True)
m.on_transcript(1.2, "  ", True)
m.tick(1.5)    # code: [("reply", "hello.", 1.5)]; literal reading: nothing until 2.2
```

## 5. Bad input after timers fired loses actions and still advances time (E1 "changes nothing"): confirmed

`_check_time` sets `_last_t`, and the pre-phase fires timers and clears the buffer *before* the
handler runs. If the handler then raises, the fired actions are lost:

```python
m = TurnManager()
m.on_vad(0, True); m.on_vad(1, False); m.on_transcript(1.1, "hi.", True)
m.on_transcript(5, None, True)   # AttributeError; reply "hi." lost, buffer [], _last_t == 5
```

The spec only defines the ValueError case, which is handled correctly (the check runs before any
change), so this one is low severity.

## 6. NaN time disables E1 (E1): confirmed

`t < self._last_t` is False for NaN, so NaN is accepted and stored, and after that no
time-goes-backwards call is rejected:

```python
m = TurnManager()
m.on_vad(float("nan"), True)
m.on_vad(-5, False)    # -> [] (no ValueError)
```

This is low severity, because the spec does not mention NaN.

## 7. Repeated `on_agent_audio(t, True)` while already playing is ignored (B4/B5; ambiguous)

E2 defines the "same value" rule only for VAD. For agent audio, the code ignores a repeated
`True`: it does not restart `start` and does not re-arm the interrupt. Take
`on_agent_audio(0, True)`, then on_vad(0.1, True), then `on_agent_audio(5, True)`. The code
treats the call at 5 as a no-op, because the interrupt already fired at 0.4. A reader could take
B4 or B5 to mean that this is a new playback. The spec's "after `False`" points toward the code's
reading.

## 8. "At least 2 content words" counts duplicates (B2; ambiguous): confirmed

```python
m = TurnManager()
m.on_agent_audio(0, True)
m.on_transcript(0.1, "no no", False)   # -> [("interrupt", 0.1)]
```

The spec says "words", not "distinct words", so the code's reading is the literal one. I note it
only because it is ambiguous.

## 9. Replies are not suppressed while the agent is playing (spec silent)

A buffered reply can fire while agent audio is playing, for example after an interrupt-causing
final during playback, because no clause gates R2 on playback. This matches the spec as written.

## Clauses checked with no discrepancy found

- E1: the ValueError path runs before any state change. Equal `t` is allowed.
- A1: actions are sorted by `at`, with interrupt before reply on ties.
- A2: timers fire before the event, in time order, with interrupt first on ties. `tick` does only
  this.
- E2: a repeated VAD value is ignored. Both VAD and agent audio start off.
- W1/W2: words are split, lowercased and stripped of `,.?!`. The backchannel set matches.
- R1: finals are stripped and joined by single spaces, and empty finals add nothing. Any
  (non-ignored) final clears the partial.
- R5: VAD on cancels the reply but keeps the buffer and partial.
- R6: the buffer and partial are cleared on reply. A reply never fires with empty text.
- B1: the interrupt is due at `max(vad_on, play_start) + interrupt_min` and is cancelled by VAD
  off or playback stop.
- B2: the interrupt fires at `t`, and the transcript is then handled normally.
- B3: a transcript with fewer than 2 content words is not buffered and does not touch the
  partial.
- B4: there is one interrupt per playback, reset on a False->True transition.
- B5: if VAD is already on, the interrupt timer starts at the playback start.
