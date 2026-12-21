# Review of turn_fsm.py against SPEC.md

Most severe first. "Ran" = checked by a short script against the module.

## 1. No reply for transcripts before any VAD event (R6, R2, R4) — HIGH, confirmed

Spec R6: "Transcripts before the first VAD event count normally (VAD is off)."
The code keeps `_vad_off_t = None` until a real VAD-off and `_reply_due()` returns
None while it is None, so no reply timer ever exists.

```python
m = TurnManager()
m.on_transcript(1, "Hello.", True)   # -> []
m.tick(10)                           # -> []   (ran)
```
The same holds for a partial (R3): `on_transcript(1, "so um", False); tick(10)` never replies.
The spec does not say what `vad_off` is before the first VAD event; the natural readings
(VAD "went off" at start, i.e. time 0 / the first call's t, or at the transcript's t) all give
a reply, e.g. `("reply", "Hello.", 1)` via R4 or `("reply", "Hello.", 1.5)`. Any of them differs
from "never". The code comment points to BUILD_NOTES.md for this choice, but the spec says these
transcripts count normally.

## 2. "Last final" with an empty final (R2) — MEDIUM, ambiguity, confirmed

R2 picks the silence from "the last final's text (stripped)". The code uses the last
*non-empty* final in the buffer, because empty finals are not stored.

```python
m.on_vad(0, True); m.on_vad(0.2, False)
m.on_transcript(0.3, "Hello.", True)
m.on_transcript(0.4, "", True)
m.tick(0.7)   # code: [("reply", "Hello.", 0.7)]  (ran)
```
Read literally, the last final is `""`, which does not end with `.?!`, so `slow_silence`
applies and the reply is due at 1.4, not 0.7. R1's "empty finals add nothing" covers the
reply text, not necessarily the silence choice.

## 3. Floating-point sums break inclusive timers (A2, R2, B1) — MEDIUM, confirmed

Due times are computed as `start + interval` in floats, so a timer that is mathematically due
at `t` can come out a hair later and not fire at `tick(t)`.

```python
m = TurnManager(interrupt_min=0.1)
m.on_agent_audio(0.2, True); m.on_vad(0.2, True)
m.tick(0.3)    # -> []                                   (ran)
m.tick(0.31)   # -> [("interrupt", 0.30000000000000004)]
```
Spec says timers due "at or before t" fire; a test written with exact decimals would expect
`("interrupt", 0.3)` from `tick(0.3)`. Same risk for `vad_off + min_silence` etc.
(Arguably a spec-level issue, but a hidden test could hit it.)

## 4. Partial arriving after its max_wait deadline fires at t (R3/R4) — LOW, interpretation

R4 only says a *final* whose due time is past fires at `t`. The code applies the same rule to
partials (and to anything the event makes due):

```python
m.on_vad(0, True); m.on_vad(1, False)
m.on_transcript(5, "so um", False)   # -> [("reply", "so um", 5)]  (ran)
```
This is the only sensible reading (a reply cannot be due before the text existed), so likely
fine, but the spec does not state it for partials.

## 5. Time check does not reject NaN (E1) — LOW, confirmed

`t < self._last_t` is False for NaN, so `tick(nan)` is accepted and sets `_last_t = nan`;
afterwards no smaller `t` is ever rejected:

```python
m.tick(5); m.tick(float("nan")); m.tick(1)   # no ValueError (ran)
```
Spec: a call with smaller `t` than the previous call raises ValueError.

## 6. A failing call still consumes due timers (E1 spirit / A2) — LOW, confirmed

`_begin` fires due timers and updates `_last_t` before the event is validated. If the event
then raises (e.g. non-str text), those actions are lost and state has changed:

```python
m.on_vad(0, True); m.on_vad(1, False); m.on_transcript(1.1, "Hi.", True)
m.on_transcript(2, 123, True)   # AttributeError; reply due at 1.5 was fired internally
m.tick(3)                       # -> []   — reply "Hi." never returned (ran)
```
Only out-of-contract inputs trigger this; the spec's "changes nothing" is stated only for the
backwards-time ValueError, which the code does handle correctly.

## Clauses checked with no difference found

- E1 backwards `t` raises before any state change; equal `t` allowed.
- A1 sort by `at`, interrupt first on ties (stable sort keeps event order for equal replies).
- A2 timers fire before the event, in time order; `tick` only fires timers.
- E2 repeated VAD/agent-audio values ignored; initial states off.
- W1/W2 word splitting, stripping `, . ? !`, lowercase, backchannel set; content words counted
  with multiplicity (`"no no"` = 2 — spec does not say distinct, so acceptable).
- R1 buffer joins stripped non-empty finals; final clears pending partial; partial excluded
  from reply text when buffer non-empty.
- R5 VAD on cancels reply, keeps buffer/partial; R6 clears both after a reply.
- B1 interrupt at `max(vad_on, play_start) + interrupt_min`, cancelled by VAD off / playback
  stop strictly before it (inclusive tie fires first). B5 covered by the same max().
- B2 2+ content words fire interrupt at `t`, then transcript handled normally (interrupt
  sorted before any reply at the same `t`). B3 fewer words ignored (no buffer, no partial
  change, final does not clear partial). B4 one interrupt per playback; reset only on
  True-after-False.
