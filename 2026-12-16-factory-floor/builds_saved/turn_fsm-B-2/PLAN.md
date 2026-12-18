# PLAN: turn_fsm (spec T2)

Deliverable for the builder: `turn_fsm.py` (stdlib only) with class `TurnManager`, plus
`test_turn_fsm.py` (pytest). Default params used below: `min_silence=0.5, slow_silence=1.2,
max_wait=3.0, interrupt_min=0.3`.

---

## 1. Clauses

| Id | Restatement |
|----|-------------|
| E1 | `t` must never decrease across all calls; a smaller `t` raises `ValueError` and leaves all state untouched; equal `t` is fine. |
| A1 | Every method returns a list of `("reply", text, at)` / `("interrupt", at)`, sorted by `at`, interrupt before reply on equal `at`. |
| A2 | At the start of every call, all timers due at or before `t` fire in time order (with their own due time as `at`); `tick` does only this. |
| E2 | `on_vad` repeating the current VAD value is ignored; VAD starts off, agent audio starts not playing. |
| W1 | Words = whitespace split, lowercased, `, . ? !` stripped from both ends, empty pieces dropped. |
| W2 | Backchannel words are `yeah uh-huh mm-hmm ok okay right sure`; every other word is a content word. |
| R1 | Buffer = finals since last reply; reply text = stripped finals joined by one space, empty finals contribute nothing; latest partial since last final is the pending partial; a final clears it. |
| R2 | VAD off + non-empty buffer -> reply due at `vad_off + silence`; silence is `min_silence` if last final (stripped) ends in `.`/`?`/`!`, else `slow_silence`. |
| R3 | VAD off + empty buffer + pending partial with >= 1 word -> reply with the stripped partial due at `vad_off + max_wait`. |
| R4 | A final arriving while VAD is off whose computed due time is <= `t` fires immediately with `at == t`. |
| R5 | VAD on cancels any due reply; buffer and partial are kept; the timer restarts from the next VAD off. |
| R6 | After a reply fires, buffer and pending partial are cleared; never reply with empty text; transcripts before any VAD event count normally (VAD off). |
| B1 | While playing and not yet interrupted this playback, VAD on -> interrupt due at `max(vad_on_t, play_start) + interrupt_min`; VAD off or playback stop before then cancels it. |
| B2 | While playing and not yet interrupted, a transcript (partial or final) with >= 2 content words fires an interrupt at `t` (unless one already fired earlier), then is handled as normal speech. |
| B3 | While playing and not yet interrupted, a transcript with < 2 content words is ignored entirely (no buffer add, no partial replace). |
| B4 | At most one interrupt per playback; after it, transcripts are handled normally until playback stops; a new playback (True after False) can be interrupted again. |
| B5 | `on_agent_audio(t, True)` while VAD is already on starts the interrupt timer from `t`. |

---

## 2. Design

### State (all private attributes)

- params: `min_silence, slow_silence, max_wait, interrupt_min` (stored as given, not validated).
- `last_t: float | None` - time of the last accepted call (None before first call).
- `vad: bool = False`, `vad_on_t: float | None`, `vad_off_t: float | None`.
- `playing: bool = False`, `play_start: float | None`, `interrupted: bool = False`
  (interrupt already fired during the current playback).
- `buffer: list[str]` - stripped, non-empty final texts since last reply.
- `partial: str | None` - pending partial (raw text; stripped when used).

No stored timers. Both due times are **derived from state** by two pure helpers, so cancellation
(R5, B1) is automatic:

- `_reply_due()`:
  - if `vad` is on -> None
  - `base = vad_off_t` (see D1 for "never went off")
  - if buffer non-empty -> `base + (min_silence if buffer[-1].endswith(('.', '?', '!')) else slow_silence)`, text = `" ".join(buffer)`
  - elif partial is not None and `words(partial)` non-empty -> `base + max_wait`, text = `partial.strip()`
  - else None
- `_interrupt_due()`: if `playing and not interrupted and vad` -> `max(vad_on_t, play_start) + interrupt_min`, else None.

Module-level helpers: `BACKCHANNEL = frozenset({...})`, `_words(text)` (W1),
`_content_count(text)` = number of words not in BACKCHANNEL (counted with multiplicity).

### Order of operations in every public method

1. **Time check (E1).** If `last_t is not None and t < last_t`: raise `ValueError` before any
   mutation. Otherwise, if this is the first call, set `vad_off_t = t` (D1). Set `last_t = t`.
2. **Fire timers (A2).** Loop: compute `_reply_due()` and `_interrupt_due()`; take those `<= t`;
   if none, stop; else fire the earliest (interrupt first on a tie): 
   - reply: append `("reply", text, due)`, clear buffer and partial;
   - interrupt: append `("interrupt", due)`, set `interrupted = True`.
   Repeat (firing changes state, so recompute). In practice at most one of each can be due
   (reply needs VAD off, B1 needs VAD on).
3. **Handle the event** (nothing for `tick`):
   - `on_vad(t, s)`: if `s == vad` ignore (E2). Else set `vad = s`; record `vad_on_t = t` or
     `vad_off_t = t`.
   - `on_agent_audio(t, p)`: if `p == playing` ignore (D6). If True: `playing = True`,
     `play_start = t`, `interrupted = False`. If False: `playing = False`.
   - `on_transcript(t, text, final)`:
     a. If `playing and not interrupted`: if `_content_count(text) >= 2` -> append
        `("interrupt", t)`, `interrupted = True`, continue to (b); else return (B3) - text ignored.
     b. Normal handling (R1): if final -> `s = text.strip()`; if `s` append to buffer; set
        `partial = None` (always, even for empty final). If partial -> `partial = text`.
4. **Immediate reply (R4 / D3).** If the event was a transcript that was not ignored, compute
   `_reply_due()`; if it is `<= t`, fire the reply with `at = t` and clear buffer/partial.
   (Only transcripts can create a due time that is already in the past; VAD off always gives
   `t + silence >= t`. If params are 0, a VAD-off event can make due == t: also fire then, with
   `at = t`; implement step 4 as "after any event, fire any reply due <= t at t" - same result.)
   Likewise after any event, if `_interrupt_due() <= t` (only possible with `interrupt_min <= 0`),
   fire it at `t`.
5. **Return** `sorted(actions, key=lambda a: (a[-1], 0 if a[0] == "interrupt" else 1))`
   (Python sort is stable, so two replies at the same `at` keep generation order).

Invariant after each call: every derived due time is `> last_t`, so the next call's A2 phase
fires them with `at = due` (which may be earlier than that call's `t`).

---

## 3. Ambiguities and decisions

- **D1 (R6, R2, R3): `vad_off` before any VAD event.** VAD "starts off" but never went off at a
  known time. Decision: treat VAD as having gone off at the time of the **first accepted call of
  any method** (session start). Rationale: `t` may be a monotonic clock, not 0-based, so assuming
  0 would make the first final reply instantly. Example: first call `on_transcript(10.0, "hello.",
  True)` -> due 10.5.
- **D2 (R1): empty finals.** A final that is empty after stripping is not added to the buffer, so
  it never becomes the "last final" for R2 and never makes the buffer non-empty; but it still
  clears the pending partial (R1 "a final clears it") when it is not ignored by B3.
- **D3 (R4 vs R3): late partials.** R4 names only finals. Decision: any transcript that leaves a
  reply due at or before `t` fires at `at = t` (never with `at` earlier than the event that made
  it due). E.g. VAD off at 1.0, partial "hello" at 5.0 -> reply at 5.0.
- **D4 (R1/R2/R3): partial when buffer is non-empty.** The reply text is the finals only; a
  pending partial is not appended and is discarded when the reply fires (R6 clears it). R3 is used
  only when the buffer is empty.
- **D5 (R3): partials with no words** (e.g. `"..."`, `"  "`) still replace the pending partial
  ("latest partial") but create no R3 timer.
- **D6 (E2/B4): repeated `on_agent_audio` value** is ignored (does not restart playback, does not
  reset the interrupt flag, does not move `play_start`). E2 only names VAD; this mirrors it.
- **D7 (E2): ignored events still count as calls.** E1 check applies, A2 timers fire, `last_t`
  updates; only the event's effect is skipped.
- **D8 (A2/B1): boundaries are inclusive.** VAD off or playback stop at exactly the interrupt due
  time: the interrupt fires first (A2 runs before the event). VAD on at exactly the reply due time:
  the reply fires first.
- **D9 (W1): stripping only `, . ? !`.** Other punctuation stays (`"yeah;"` is a content word);
  `"uh-huh"` keeps its hyphen. Content words are counted with multiplicity (`"no no"` = 2).
- **D10 (R1): reply text** keeps internal whitespace of each final (`"a  b"` stays `"a  b"`); only
  leading/trailing whitespace is stripped. A non-empty final with no words (e.g. `"..."`) is still
  added (text non-empty).
- **D11 (B2): "if one is not already due earlier"** is satisfied by A2: if the B1 timer was due at
  or before `t` it already fired in step 2, so `interrupted` is set and the transcript is handled
  normally; if it is due later, B2 fires at `t` and the B1 timer is implicitly cancelled.
- **D12: replies are independent of agent audio.** The spec never suppresses replies while the
  agent plays, so R2/R3 timers run and fire regardless of `playing`.
- **D13 (B3): an ignored transcript does nothing at all**, including an empty final (does not clear
  the pending partial) and it cannot trigger R4.
- **D14: no validation** of params, text types, or NaN; ints accepted for `t`. `at` values are the
  float sums as computed (tests should compare with `pytest.approx` for `at`, though all values
  below are exact in IEEE floats - checked).
- **D15 (E1): rejected call** fires no timers and does not update `last_t` or the first-call time.

---

## 4. Test list

Notation: `m = TurnManager()` (defaults) unless stated; each line is a call and its exact return.
`R(text, at)` = `("reply", text, at)`, `I(at)` = `("interrupt", at)`.

### E1 - time ordering
1. `tick(2.0)` -> `[]`; `tick(1.0)` -> raises `ValueError`; `tick(2.0)` -> `[]` (equal allowed).
2. `on_vad(1.0, True)` -> `[]`; `on_vad(2.0, False)` -> `[]`; `on_transcript(2.1, "hi.", True)` -> `[]`;
   `on_transcript(1.5, "bye.", True)` -> `ValueError`; `tick(2.5)` -> `[R("hi.", 2.5)]` (rejected final not buffered).
3. `on_agent_audio(0.0, True)`; `on_vad(1.0, True)`; `on_vad(0.5, False)` -> `ValueError`;
   `tick(1.3)` -> `[I(1.3)]` (VAD still on, timer still from 1.0).
4. `on_vad(1.0, True)`; `on_agent_audio(0.9, True)` -> `ValueError`; `tick(5.0)` -> `[]` (playback never started).

### E2 - repeated VAD / initial state
5. `on_vad(0.0, True)`; `on_vad(1.0, False)`; `on_transcript(1.1, "hello.", True)` -> `[]`;
   `on_vad(1.2, False)` -> `[]` (ignored, vad_off stays 1.0); `tick(1.5)` -> `[R("hello.", 1.5)]`.
6. `on_agent_audio(0.0, True)`; `on_vad(1.0, True)` -> `[]`; `on_vad(1.2, True)` -> `[]` (ignored, no restart);
   `tick(1.29)` -> `[]`; `tick(1.3)` -> `[I(1.3)]`.
7. Ignored event still fires timers (D7): `on_vad(0.0, True)`; `on_transcript(0.2, "hi.", True)`; `on_vad(1.0, False)`;
   `on_vad(2.0, False)` -> `[R("hi.", 1.5)]`.

### R6/D1 - before first VAD event
8. `on_transcript(10.0, "hello.", True)` -> `[]`; `tick(10.49)` -> `[]`; `tick(10.5)` -> `[R("hello.", 10.5)]`.
9. `on_transcript(10.0, "hello", False)` -> `[]`; `tick(12.9)` -> `[]`; `tick(13.0)` -> `[R("hello", 13.0)]`.
10. `tick(5.0)` -> `[]`; `on_transcript(6.0, "hi.", True)` -> `[R("hi.", 6.0)]` (due 5.5 <= 6.0, R4).

### R1 - buffer and text
11. `on_vad(0.0, True)`; finals `"  Hello  "`@0.5, `""`@0.6, `"   "`@0.7, `"world."`@0.8 each -> `[]`;
    `on_vad(1.0, False)` -> `[]`; `tick(1.5)` -> `[R("Hello world.", 1.5)]`.
12. Empty final is not "last final" (D2): `on_vad(0.0, True)`; final `"Hi."`@0.5; final `"  "`@0.6; `on_vad(1.0, False)`;
    `tick(1.5)` -> `[R("Hi.", 1.5)]`.
13. Internal whitespace kept (D10): `on_vad(0.0, True)`; final `"a  b."`@0.5; `on_vad(1.0, False)`; `tick(1.5)` -> `[R("a  b.", 1.5)]`.
14. Empty final clears partial (D2): `on_vad(0.0, True)`; partial `"abc"`@0.5; final `""`@0.6; `on_vad(1.0, False)`;
    `tick(100.0)` -> `[]`.
15. Partial ignored when buffer non-empty (D4): `on_vad(0.0, True)`; final `"Hello."`@0.5; partial `"and"`@0.8;
    `on_vad(1.0, False)`; `tick(1.5)` -> `[R("Hello.", 1.5)]`; `tick(100.0)` -> `[]`.

### R2 - silence choice
(Tests 17-20: start with `on_vad(0.0, True)`, final at 0.5, then `on_vad(1.0, False)`.)
16. Slow: `on_vad(0.0, True)`; final `"so I was thinking"`@0.5; `on_vad(1.0, False)`; `tick(2.1)` -> `[]`;
    `tick(2.2)` -> `[R("so I was thinking", 2.2)]`.
17. `"?"` and trailing whitespace: final `"what?  "` then VAD off at 1.0 -> `tick(1.5)` -> `[R("what?", 1.5)]`.
18. `"!"`: final `"wow!"`, VAD off 1.0 -> `tick(1.5)` -> `[R("wow!", 1.5)]`.
19. Comma -> slow: final `"well,"`, VAD off 1.0 -> `tick(2.1)` -> `[]`, `tick(2.2)` -> `[R("well,", 2.2)]`.
20. Quote after period -> slow: final `'he said "no."'`, VAD off 1.0 -> `tick(1.5)` -> `[]`, `tick(2.2)` -> `[R('he said "no."', 2.2)]`.
21. Last final decides: `on_vad(0.0, True)`; finals `"Hello."`@0.3, `"and then"`@0.6; VAD off 1.0;
    `tick(1.5)` -> `[]`; `tick(2.2)` -> `[R("Hello. and then", 2.2)]`.

### R3 - partial-only reply
22. `on_vad(0.0, True)`; partial `"hello th"`@0.5; partial `" hello there "`@0.8; `on_vad(1.0, False)`;
    `tick(3.9)` -> `[]`; `tick(4.0)` -> `[R("hello there", 4.0)]`.
23. No-word partial (D5): `on_vad(0.0, True)`; partial `"hello"`@0.5; partial `"..."`@0.6; `on_vad(1.0, False)`;
    `tick(100.0)` -> `[]`.
24. Late partial fires at `t` (D3): `on_vad(0.0, True)`; `on_vad(1.0, False)`; `on_transcript(5.0, "hello", False)` -> `[R("hello", 5.0)]`.

### R4 - immediate fire
25. `on_vad(0.0, True)`; `on_vad(1.0, False)`; `on_transcript(2.0, "hello.", True)` -> `[R("hello.", 2.0)]`.
26. Boundary: same but final at 1.5 -> `[R("hello.", 1.5)]`; final at 1.4 -> `[]` then `tick(1.5)` -> `[R("hello.", 1.5)]`.
27. Slow-to-fast switch: `on_vad(0.0, True)`; `on_vad(1.0, False)`; final `"so"`@1.2 -> `[]`; final `"yes."`@1.8 -> `[R("so yes.", 1.8)]`.
28. Earlier timer fires first, then new buffer fires: `on_vad(0.0, True)`; `on_vad(1.0, False)`; final `"hi."`@1.2 -> `[]`;
    final `"there."`@2.0 -> `[R("hi.", 1.5), R("there.", 2.0)]`.
29. Late tick: `on_vad(0.0, True)`; `on_vad(1.0, False)`; final `"hi."`@1.2; `tick(5.0)` -> `[R("hi.", 1.5)]`.

### R5 - VAD on cancels
30. `on_vad(0.0, True)`; final `"hi."`@0.5; `on_vad(1.0, False)`; `on_vad(1.3, True)` -> `[]`; `on_vad(2.0, False)` -> `[]`;
    `tick(2.4)` -> `[]`; `tick(2.5)` -> `[R("hi.", 2.5)]`.
31. Inclusive (D8): `on_vad(0.0, True)`; final `"hi."`@0.5; `on_vad(1.0, False)`; `on_vad(1.5, True)` -> `[R("hi.", 1.5)]`.
32. Partial kept across VAD on: `on_vad(0.0, True)`; partial `"um so"`@0.5; `on_vad(1.0, False)`; `on_vad(2.0, True)`;
    `on_vad(2.5, False)`; `tick(5.4)` -> `[]`; `tick(5.5)` -> `[R("um so", 5.5)]`.

### R6 - clearing
33. After test 25's reply: `tick(100.0)` -> `[]`; `on_vad(101.0, True)`; final `"next."`@101.5; `on_vad(102.0, False)`;
    `tick(102.5)` -> `[R("next.", 102.5)]` (old text not repeated).

### B1 / B5 - interrupt timer
34. `on_agent_audio(0.0, True)`; `on_vad(1.0, True)` -> `[]`; `tick(1.29)` -> `[]`; `tick(1.3)` -> `[I(1.3)]`.
35. Cancel by VAD off: `on_agent_audio(0.0, True)`; `on_vad(1.0, True)`; `on_vad(1.2, False)` -> `[]`; `tick(5.0)` -> `[]`.
36. Cancel by playback stop: `on_agent_audio(0.0, True)`; `on_vad(1.0, True)`; `on_agent_audio(1.2, False)` -> `[]`; `tick(5.0)` -> `[]`.
37. Boundary inclusive (D8): `on_agent_audio(0.0, True)`; `on_vad(1.0, True)`; `on_vad(1.3, False)` -> `[I(1.3)]`;
    likewise `on_agent_audio(1.3, False)` instead -> `[I(1.3)]`.
38. B5: `on_vad(1.0, True)`; `on_agent_audio(2.0, True)` -> `[]`; `tick(2.29)` -> `[]`; `tick(2.3)` -> `[I(2.3)]`.
39. Restart after cancel: `on_agent_audio(0.0, True)`; `on_vad(1.0, True)`; `on_vad(1.2, False)`; `on_vad(2.0, True)`;
    `tick(2.29)` -> `[]`; `tick(2.3)` -> `[I(2.3)]`.
40. No playback, no interrupt: `on_vad(1.0, True)`; `tick(10.0)` -> `[]`.

### B2 / B3 / W1 / W2 - transcripts during playback
41. B2 partial, then normal handling: `on_agent_audio(0.0, True)`; `on_transcript(1.0, "wait stop", False)` -> `[I(1.0)]`;
    `tick(2.99)` -> `[]`; `tick(3.0)` -> `[R("wait stop", 3.0)]` (vad_off = 0.0 by D1).
42. B2 earlier than B1: `on_agent_audio(0.0, True)`; `on_vad(1.0, True)`; `on_transcript(1.1, "hold on", False)` -> `[I(1.1)]`;
    `tick(1.3)` -> `[]`.
43. B1 already due (D11): `on_agent_audio(0.0, True)`; `on_vad(1.0, True)`; `on_transcript(1.5, "hold on", False)` -> `[I(1.3)]`.
44. B3 final ignored: `on_agent_audio(0.0, True)`; `on_vad(1.0, True)`; `on_transcript(1.1, "yeah.", True)` -> `[]`;
    `on_vad(1.2, False)` -> `[]`; `tick(10.0)` -> `[]`.
45. B3 does not replace partial: `on_vad(0.0, True)`; partial `"can you help"`@0.5; `on_vad(0.6, False)`;
    `on_agent_audio(1.0, True)`; `on_transcript(1.5, "mm-hmm", False)` -> `[]`; `tick(3.6)` -> `[R("can you help", 3.6)]` (D12).
46. One content word ignored: `on_agent_audio(0.0, True)`; `on_transcript(0.5, "stop", True)` -> `[]`; `tick(10.0)` -> `[]`.
47. Backchannel normalisation (W1/W2): `on_agent_audio(0.0, True)`; partials `"OK... right?!"`@0.1, `"Uh-huh, SURE."`@0.2,
    `"yeah okay stop"`@0.3 -> each `[]`; `tick(10.0)` -> `[]`.
48. Other punctuation is content (D9): `on_agent_audio(0.0, True)`; `on_transcript(0.5, "yeah; right", False)` -> `[]`
    (`yeah;` = 1 content); `on_transcript(0.6, "yeah, stop it", False)` -> `[I(0.6)]`.
49. Multiplicity (D9): `on_agent_audio(0.0, True)`; `on_transcript(0.5, "no, no!", False)` -> `[I(0.5)]`.
50. Empty final ignored while playing (D13): `on_vad(0.0, True)`; partial `"tell me"`@0.5; `on_vad(0.6, False)`;
    `on_agent_audio(1.0, True)`; `on_transcript(1.5, "", True)` -> `[]`; `tick(3.6)` -> `[R("tell me", 3.6)]`.

### A1 - ordering
51. Tie: `on_agent_audio(0.0, True)`; `on_transcript(3.0, "please stop talking.", True)` ->
    `[I(3.0), R("please stop talking.", 3.0)]`.
52. Timer fires on an audio call: `on_vad(0.0, True)`; final `"hi."`@0.5; `on_vad(1.0, False)`;
    `on_agent_audio(1.8, True)` -> `[R("hi.", 1.5)]`; then
    `on_transcript(2.0, "hey listen", False)` -> `[I(2.0)]`; `tick(4.0)` -> `[R("hey listen", 4.0)]`.
53. Mixed in one call: `on_vad(0.0, True)`; final `"hi."`@0.5; `on_vad(1.0, False)`; `on_agent_audio(1.2, True)` -> `[]`;
    `on_transcript(2.0, "hey listen", False)` -> `[R("hi.", 1.5), I(2.0)]`.

### B4 - one per playback, new playback
54. After interrupt, single word handled normally: `on_agent_audio(0.0, True)`; `on_vad(0.1, True)`;
    `on_transcript(0.2, "hold on", False)` -> `[I(0.2)]`; `on_transcript(0.3, "ok.", True)` -> `[]`;
    `on_vad(0.4, False)` -> `[]`; `tick(0.9)` -> `[R("ok.", 0.9)]`.
55. One per playback: `on_agent_audio(0.0, True)`; `on_vad(0.1, True)`; `tick(0.4)` -> `[I(0.4)]`; `on_vad(0.5, False)`;
    `on_vad(0.6, True)`; `on_transcript(0.7, "stop right now", False)` -> `[]`; `tick(5.0)` -> `[]`.
56. New playback re-arms: `on_agent_audio(0.0, True)`; `on_vad(0.1, True)`; `tick(0.4)` -> `[I(0.4)]`;
    `on_agent_audio(1.0, False)`; `on_agent_audio(2.0, True)` -> `[]`; `tick(2.3)` -> `[I(2.3)]`.
57. Duplicate audio True ignored (D6): `on_agent_audio(0.0, True)`; `on_vad(1.0, True)`; `on_agent_audio(1.2, True)` -> `[]`;
    `tick(1.3)` -> `[I(1.3)]`. And after an interrupt, `on_agent_audio(x, True)` while still playing does not re-arm.
58. After playback stops, transcripts are normal even if 1 word: `on_agent_audio(0.0, True)`; `on_agent_audio(0.5, False)`;
    `on_transcript(1.0, "yeah.", True)` -> `[R("yeah.", 1.0)]` (vad_off 0.0, due 0.5 <= 1.0).

### Custom parameters
59. `TurnManager(min_silence=0.2, slow_silence=0.4, max_wait=1.0, interrupt_min=0.1)`: `on_vad(4.0, True)`;
    final `"ok"`@4.5; `on_vad(5.0, False)`; `tick(5.3)` -> `[]`; `tick(5.4)` -> `[R("ok", 5.4)]`;
    final `"done."`@5.5 -> `[R("done.", 5.5)]` (due 5.2); `on_agent_audio(6.0, True)`; `on_vad(6.5, True)`;
    `tick(6.6)` -> `[I(6.6)]`.

### Return type
60. Every method returns a `list` (also when empty); actions are tuples of the exact shapes above.
