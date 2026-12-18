# PLAN: turn_fsm (Spec T2)

Module: `turn_fsm.py`, stdlib only, one public class `TurnManager`.
Defaults used in all tests unless stated: `min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3`.
`m = TurnManager()` is a fresh instance at the start of every test.

---

## 1. Clauses

| Id | Restatement |
|----|-------------|
| E1 | `t` must be non-decreasing across all calls (all four methods); a smaller `t` raises `ValueError` and leaves state completely unchanged (no timers fire). Equal `t` is fine. |
| A1 | Every method returns a list of `("reply", text, at)` / `("interrupt", at)`, sorted by `at`; on equal `at`, interrupt before reply. `at` may be earlier than the call's `t`. |
| A2 | Timers are inclusive: at the start of every call, every timer due at or before `t` fires, in time order, and its action is in that call's result. `tick` does only this. |
| E2 | `on_vad` with the same value as the current VAD state is ignored. VAD starts off; agent audio starts not playing. |
| W1 | Words = whitespace-split pieces, lowercased, with `,` `.` `?` `!` stripped from both ends; empty pieces dropped. |
| W2 | Backchannel words: `yeah uh-huh mm-hmm ok okay right sure`; every other word is a content word. |
| R1 | Buffer = finals since last reply, in order. Reply text = finals each stripped, joined by single spaces; empty finals add nothing. Latest partial since last final is the "pending partial"; a final clears it. |
| R2 | VAD off and buffer non-empty -> reply due at `vad_off + silence`; silence = `min_silence` if last final (stripped) ends in `.`/`?`/`!`, else `slow_silence`. |
| R3 | Buffer empty, pending partial with >= 1 word, VAD off -> reply with partial text (stripped) due at `vad_off + max_wait`. |
| R4 | A final arriving while VAD off whose computed due time is <= `t` fires at `t` (`at == t`). |
| R5 | VAD on cancels any due reply; buffer and partial are kept; timer recomputed from the next VAD off. |
| R6 | After a reply fires, buffer and pending partial are cleared. A reply never has empty text. Transcripts before the first VAD event count normally (VAD is off). |
| B1 | While playing and no interrupt yet this playback: if VAD on, interrupt due at `max(vad_on_time, play_start) + interrupt_min`; VAD off or playback stop before that cancels it. |
| B2 | While playing and no interrupt yet: a transcript (partial or final) with >= 2 content words fires an interrupt at `t`, then is handled as normal user speech. |
| B3 | While playing and no interrupt yet: a transcript with < 2 content words is ignored entirely (not buffered, does not replace pending partial). |
| B4 | At most one interrupt per playback. After it, until playback stops, transcripts are handled normally. A new playback (True after False) can be interrupted again. |
| B5 | `on_agent_audio(t, True)` while VAD is already on starts the interrupt timer from `t`. |

---

## 2. Design

### State
- `last_t: float | None` – time of last accepted call (None before first call).
- `vad: bool = False`, `vad_on_t: float | None`, `vad_off_t: float = 0.0` (see D1).
- `playing: bool = False`, `play_start: float | None`, `interrupted: bool = False` (interrupt already fired in current playback).
- `buffer: list[str]` – stripped, non-empty final texts.
- `partial: str | None` – stripped text of pending partial (None when cleared).
- Constants: `BACKCHANNEL = frozenset({...})`, `STRIP_CHARS = ",.?!"`, `END_PUNCT = (".", "?", "!")`.

Timers are **not stored**; they are derived from state each time (no stale timer bugs):
- `reply_due()`:
  - if `vad` is on -> None.
  - if buffer non-empty -> `(vad_off_t + silence, " ".join(buffer))`, silence from `buffer[-1]`.
  - elif `partial` and `len(words(partial)) >= 1` -> `(vad_off_t + max_wait, partial)`.
  - else None.
- `interrupt_due()`: if `playing and not interrupted and vad` -> `max(vad_on_t, play_start) + interrupt_min`, else None.

### Helpers
- `words(text)`: `[p.lower().strip(",.?!") for p in text.split()]`, drop empty. (Lowercase then strip; order does not matter.)
- `content_count(text)`: number of words not in BACKCHANNEL (counts duplicates, D6).

### Call skeleton (every public method)
1. `_check_time(t)`: if `last_t is not None and t < last_t` -> raise `ValueError` before touching anything. Then `last_t = t`.
2. `out = self._fire_due(t, clamp=False)` (A2 phase): loop: compute both dues; collect those `<= t`; pick the earliest (interrupt wins ties); fire it with `at = due`; apply its effect (reply: clear buffer+partial; interrupt: `interrupted = True`); repeat until nothing is due. (At most one reply and one interrupt can be pending, since a reply needs VAD off and an interrupt needs VAD on.)
3. Handle the event (nothing for `tick`).
4. `out += self._fire_due(t, clamp=True)` (post-event flush, D2): any timer now due `<= t` fires with `at = t`.
   Event-generated B2 interrupts are appended in step 3 with `at = t`.
5. Sort `out` by `(at, 0 if interrupt else 1)` (stable) and return.

### Event handling (step 3)
- `on_vad(t, speaking)`: if `speaking == vad`: ignore. If on: `vad = True; vad_on_t = t` (reply implicitly cancelled, R5; interrupt timer implicitly starts, B1). If off: `vad = False; vad_off_t = t` (interrupt implicitly cancelled, B1).
- `on_agent_audio(t, playing)`: if same as current: ignore (D7). If True: `playing = True; play_start = t; interrupted = False` (B4/B5). If False: `playing = False` (cancels pending interrupt, B1).
- `on_transcript(t, text, final)`:
  1. If `playing and not interrupted`: if `content_count(text) >= 2` -> append `("interrupt", t)`, `interrupted = True` (B2); else **return** (ignored, B3).
  2. Normal handling: if final: `s = text.strip()`; if `s`: `buffer.append(s)`; `partial = None` (always, even for an empty final, D3). If partial: `partial = text.strip()` (D4).
  3. R4 / R3 immediacy is handled by step 4 (clamp to `t`).

### Order of checks summary
time check -> A2 fire (true `at`) -> event (B2/B3 gate first, then R1) -> post-event flush (`at = t`) -> sort.

---

## 3. Ambiguities and decisions

| # | Ambiguity | Decision | Clause |
|---|-----------|----------|--------|
| D1 | `vad_off` before any VAD event is undefined, but R6 says transcripts before the first VAD event count with VAD off. | `vad_off_t` starts at `0.0`. So a final "hi." at t=0.2 is due at 0.5; at t=2 it fires immediately at 2 (via R4). | R2, R6, R4 |
| D2 | A timer can become due at or before `t` because of the event itself (R4 for finals; also a partial arriving late (R3), `min_silence=0` on VAD off, `interrupt_min=0` on VAD on). Spec only states R4 for finals. | Generalise R4: after the event, any timer due `<= t` fires in the same call with `at = t`. | R4, R3, A2, B1 |
| D3 | Does an empty final clear the pending partial, and does it count as "last final" for punctuation? | It clears the partial (R1 "a final clears it") but adds nothing to the buffer, so "last final" = last non-empty buffered final. | R1, R2 |
| D4 | Does an empty/whitespace partial replace the pending partial? | Yes, it replaces it (it is the latest partial); with zero words it can never trigger R3. | R1, R3 |
| D5 | Is the pending partial appended to a buffer reply? | No. Reply text is finals only (R1); the partial is then cleared (R6). | R1, R6 |
| D6 | "At least 2 content words": distinct or total? | Total count, duplicates included ("no no" = 2). | B2 |
| D7 | `on_agent_audio` with the same value as current state. | Ignored (does not restart the timer or reset the per-playback interrupt flag). Only True after False is a new playback. | B4, B5 |
| D8 | Do replies fire while the agent is playing? | Yes; spec places no restriction on R2/R3 during playback. Only B3 filtering applies. | R2, B3 |
| D9 | After a reply, VAD still off, a new final arrives: `vad_off` is old. | Use the old `vad_off` literally; the due time is likely past, so it fires at `t` (R4). | R2, R4 |
| D10 | Does an ignored call (same-value VAD, ignored transcript, repeated audio) still advance time and fire timers? | Yes: time check and A2 always run; only the event handling is skipped. | E1, E2, A2 |
| D11 | Does B2's "if one is not already due earlier" mean anything extra? | An earlier-due B1 interrupt would have already fired in the A2 phase, making `interrupted` True, so B2 then does not fire (B4) and the transcript is handled normally. | B2, B4 |
| D12 | Does an interrupt affect the user turn (buffer/partial/reply timer)? | No. | B2, R* |
| D13 | Does a final with only punctuation, e.g. "?", count as text? | Yes: stripped it is non-empty, so it is buffered (if not filtered by B3) and replies "?" with `min_silence`. W1 words only gate R3 and B2/B3. | R1, R2, W1 |
| D14 | Constructor argument validation. | None specified; none performed. | API |
| D15 | Float equality on `at`. | Implementation computes `at` as `base + delay` exactly; tests below use values whose sums are exact in binary float; tests may still compare with `pytest.approx`. | A1 |
| D16 | W1 stripping of other characters (quotes, `;`, `...` inside words). | Only `,.?!` at the ends are stripped; `'ok'` stays `'ok'` (a content word); `uh,huh` is one content word. | W1 |

---

## 4. Test list

Notation: each line is a call `->` its exact return value. `R(x, at)` = `("reply", x, at)`, `I(at)` = `("interrupt", at)`.

### Time / API (E1, A1, A2, E2)
1. **E1 raise**: `tick(5) -> []`; `tick(4)` raises `ValueError`; `tick(5) -> []` (equal t ok).
2. **E1 no change**: `on_vad(0,True)`, `on_transcript(0.5,"hi.",True)`, `on_vad(2,False) -> []`; `on_vad(1.5,True)` raises `ValueError`; `tick(2.5) -> [R("hi.",2.5)]` (rejected VAD-on did not cancel).
3. **E1 on every method**: after `tick(3)`, each of `on_vad(2,True)`, `on_transcript(2,"x",True)`, `on_agent_audio(2,True)` raises `ValueError`; then `tick(100) -> []` (nothing was buffered, audio not playing).
4. **Empty tick**: `tick(0) -> []`; `tick(0) -> []`.
5. **A2 late tick, `at` earlier than t**: `on_vad(0,True)`, `on_transcript(0.5,"hello.",True)`, `on_vad(1,False)`; `tick(10) -> [R("hello.",1.5)]`.
6. **E2 + A2 on ignored call**: same setup as 5, then `on_vad(5,False) -> [R("hello.",1.5)]` (ignored event, timer still fires).
7. **E2 repeated True/False**: `on_vad(0,True)`, `on_vad(0.4,True) -> []`, `on_transcript(0.5,"hi.",True)`, `on_vad(1,False)`, `on_vad(1.2,False) -> []` (vad_off stays 1); `tick(1.49) -> []`; `tick(1.5) -> [R("hi.",1.5)]`.

### Reply (R1-R6)
8. **R2 min_silence**: `on_vad(0,True)`, `on_transcript(0.5,"What time is it?",True) -> []`, `on_vad(1,False) -> []`, `tick(1.49) -> []`, `tick(1.5) -> [R("What time is it?",1.5)]`.
9. **R2 slow_silence**: as 8 with text `"so I was thinking"`; `tick(1.5) -> []`, `tick(2.19) -> []`, `tick(2.2) -> [R("so I was thinking",2.2)]`.
10. **R1 join + strip + empty final**: `on_vad(0,True)`; finals `"  Hello there "`, `""`, `"how are you?"` at 0.2, 0.3, 0.4; `on_vad(2,False)`; `tick(2.5) -> [R("Hello there how are you?",2.5)]`.
11. **R2 last final decides**: `on_vad(0,True)`; finals `"I think."`, `"maybe"`; `on_vad(1,False)`; `tick(1.5) -> []`; `tick(2.2) -> [R("I think. maybe",2.2)]`.
12. **D3 empty final doesn't change punctuation**: finals `"done."`, `"   "`; `on_vad(1,False)`; `tick(1.5) -> [R("done.",1.5)]`.
13. **R2 trailing whitespace before punctuation check**: final `"ok?  "`; vad off at 1 -> `tick(1.5) -> [R("ok?",1.5)]`.
14. **R3 partial only**: `on_vad(0,True)`, `on_transcript(0.5,"turn left",False)`, `on_vad(1,False)`; `tick(3.99) -> []`; `tick(4.0) -> [R("turn left",4.0)]`.
15. **R3 zero words**: `on_vad(0,True)`, `on_transcript(0.5," , ? ",False)`, `on_vad(1,False)`; `tick(10) -> []`.
16. **R3 backchannel counts as a word (not playing)**: `on_vad(0,True)`, partial `"yeah"`, vad off at 1 -> `tick(4.0) -> [R("yeah",4.0)]`.
17. **R3 latest partial wins, stripped**: partials `"turn"`, `"  turn right  "`; vad off at 1 -> `tick(4.0) -> [R("turn right",4.0)]`.
18. **R1 final clears partial**: `on_vad(0,True)`, partial `"turn"`, final `"turn left."`, `on_vad(1,False)`; `tick(1.5) -> [R("turn left.",1.5)]`; `tick(10) -> []`.
19. **D5/R6 partial not in reply and cleared**: `on_vad(0,True)`, final `"hello."` at 0.2, partial `"and"` at 0.4, `on_vad(1,False)`; `tick(1.5) -> [R("hello.",1.5)]`; `tick(10) -> []`.
20. **R2 over R3 when buffer non-empty**: final `"so"`, partial `"and then"`, vad off at 1; `tick(4) -> [R("so",2.2)]`.
21. **R4 fires at t**: `on_vad(0,True)`, `on_vad(1,False)`; `on_transcript(2,"ok then.",True) -> [R("ok then.",2)]`.
22. **R4 boundary equal**: `on_vad(0,True)`, `on_vad(1,False)`; `on_transcript(1.5,"hi.",True) -> [R("hi.",1.5)]`.
23. **R4 not yet due (slow)**: `on_vad(0,True)`, `on_vad(1,False)`; `on_transcript(2,"hmm",True) -> []`; `tick(2.2) -> [R("hmm",2.2)]`.
24. **R4 new final shortens wait**: `on_vad(0,True)`, final `"well"`, `on_vad(1,False)`; `on_transcript(1.8,"bye.",True) -> [R("well bye.",1.8)]`.
25. **R5 VAD on cancels, recomputed**: `on_vad(0,True)`, final `"hi."` at 0.5, `on_vad(1,False)`, `on_vad(1.4,True) -> []`, `tick(5) -> []`, `on_vad(5,False) -> []`, `tick(5.5) -> [R("hi.",5.5)]`.
26. **R5 vs A2 inclusive**: same until `on_vad(1,False)`; `on_vad(1.5,True) -> [R("hi.",1.5)]`.
27. **Final while VAD on never replies**: `on_vad(0,True)`, final `"hi."`; `tick(10) -> []`.
28. **R6 before first VAD**: `on_transcript(0.2,"hello.",True) -> []`; `tick(0.5) -> [R("hello.",0.5)]`.
29. **R6+D1 before first VAD, late**: `on_transcript(2,"hello.",True) -> [R("hello.",2)]`.
30. **D2 partial late before VAD**: `on_transcript(5,"hello there",False) -> [R("hello there",5)]`.
31. **R6 cleared + D9 stale vad_off**: `on_vad(0,True)`, final `"a."`, `on_vad(1,False)`; `tick(1.5) -> [R("a.",1.5)]`; `tick(100) -> []`; `on_transcript(101,"b.",True) -> [R("b.",101)]`.
32. **D13 punctuation-only final**: `on_vad(0,True)`, final `"?"`, `on_vad(1,False)`; `tick(1.5) -> [R("?",1.5)]`.
33. **Custom params**: `TurnManager(min_silence=0.25, slow_silence=0.75, max_wait=2.0)`; `on_vad(0,True)`, final `"yes."`, `on_vad(1,False)`; `tick(1.25) -> [R("yes.",1.25)]`; then `on_vad(2,True)`, final `"um"`, `on_vad(3,False)`, `tick(3.75) -> [R("um",3.75)]`; then `on_vad(4,True)`, partial `"go"`, `on_vad(5,False)`, `tick(7) -> [R("go",7.0)]`.
34. **D2 min_silence=0**: `TurnManager(min_silence=0)`; `on_vad(0,True)`, final `"hi."`; `on_vad(1,False) -> [R("hi.",1)]`.

### Barge-in (B1-B5, W1, W2)
35. **B1 basic**: `on_agent_audio(0,True)`, `on_vad(1,True) -> []`, `tick(1.29) -> []`, `tick(1.3) -> [I(1.3)]`.
36. **B1 cancelled by VAD off**: `on_agent_audio(0,True)`, `on_vad(1,True)`, `on_vad(1.2,False) -> []`, `tick(5) -> []`.
37. **B1 cancelled by playback stop**: `on_agent_audio(0,True)`, `on_vad(1,True)`, `on_agent_audio(1.1,False) -> []`, `tick(5) -> []`.
38. **B1 inclusive vs cancel**: `on_agent_audio(0,True)`, `on_vad(1,True)`, `on_vad(1.3,False) -> [I(1.3)]`. Same with `on_agent_audio(1.3,False) -> [I(1.3)]`.
39. **B1 start = later of (playback later)/B5**: `on_vad(0,True)`, `on_agent_audio(2,True) -> []`, `tick(2.29) -> []`, `tick(2.3) -> [I(2.3)]`.
40. **B1 restart on new VAD on**: `on_agent_audio(0,True)`, `on_vad(1,True)`, `on_vad(1.1,False)`, `on_vad(2,True) -> []`, `tick(2.29) -> []`, `tick(2.3) -> [I(2.3)]`.
41. **B4 once per playback**: test 35 then `on_vad(2,False)`, `on_vad(3,True)`, `tick(10) -> []`.
42. **B4 new playback**: continue 41: `on_agent_audio(10,False) -> []`, `on_agent_audio(11,True) -> []` (VAD on since 3, B5), `tick(11.3) -> [I(11.3)]`.
43. **D7 repeated True ignored**: `on_agent_audio(0,True)`, `on_vad(1,True)`, `on_agent_audio(1.2,True) -> []`, `tick(1.3) -> [I(1.3)]`. And `on_agent_audio(0,False) -> []` on a fresh instance.
44. **B2 partial, VAD never on**: `on_agent_audio(0,True)`; `on_transcript(1,"wait stop",False) -> [I(1)]`; then handled normally (D1 vad_off=0, R3 due 3.0): `tick(3) -> [R("wait stop",3.0)]`.
45. **B2 earlier than B1 + D11**: `on_agent_audio(0,True)`, `on_vad(0.8,True)` (B1 due 1.1), `on_transcript(1.0,"hold on",False) -> [I(1.0)]`, `tick(1.1) -> []`.
46. **B2 + R4 tie ordering (A1)**: `on_agent_audio(0,True)`; `on_transcript(2,"please stop now.",True) -> [I(2), R("please stop now.",2)]`.
47. **A1 sort across phases**: `on_vad(0,True)`, final `"hi."` at 0.2, `on_vad(1,False)`, `on_agent_audio(1.1,True) -> []`; `on_transcript(2,"hold on",False) -> [R("hi.",1.5), I(2)]`; then `tick(4) -> [R("hold on",4.0)]` (R3 from vad_off 1).
48. **B3 backchannel ignored**: `on_agent_audio(0,True)`, `on_vad(0.5,True)`, `on_transcript(0.6,"yeah okay",True) -> []`, `on_transcript(0.7,"uh-huh, right?",False) -> []`, `on_vad(0.75,False) -> []`, `on_agent_audio(1,False) -> []`, `tick(10) -> []`.
49. **B3 one content word**: `on_agent_audio(0,True)`; `on_transcript(1,"yeah sure thing",True) -> []`; `on_agent_audio(2,False)`; `tick(10) -> []`.
50. **B3 doesn't replace partial**: `on_vad(0,True)`, partial `"book a"` at 0.5, `on_agent_audio(0.6,True)`, `on_transcript(0.7,"ok",False) -> []`, `on_vad(0.8,False) -> []`, `on_agent_audio(1,False) -> []`, `tick(3.79) -> []`, `tick(3.8) -> [R("book a",3.8)]`.
51. **B4 after interrupt, normal handling**: `on_agent_audio(0,True)`, `on_vad(0,True)`, `tick(0.3) -> [I(0.3)]`, `on_transcript(0.5,"yeah",True) -> []`, `on_vad(1,False) -> []`, `tick(2.2) -> [R("yeah",2.2)]`.
52. **W1/W2 stripping + case**: `on_agent_audio(0,True)`; `on_transcript(1,"Okay!! ...right?",True) -> []`; `on_transcript(2,"Mm-hmm, OK.",False) -> []`; `on_transcript(3,"No, no.",False) -> [I(3)]` (D6 duplicates count).
53. **W1/D16 only `,.?!` stripped**: `on_agent_audio(0,True)`; `on_transcript(1,"uh,huh yeah",False) -> []` (1 content word); `on_transcript(2,"'okay' 'sure'",False) -> [I(2)]` (quotes kept, 2 content words).
54. **D2 interrupt_min=0**: `TurnManager(interrupt_min=0)`; `on_agent_audio(0,True)`; `on_vad(1,True) -> [I(1)]`.
55. **D8 reply during playback**: `on_agent_audio(0,True)` (no VAD); `on_vad(1,True)` -> `[]`, `tick(1.3) -> [I(1.3)]`, final `"tell me more."` at 1.4 -> `[]`, `on_vad(2,False) -> []`, `tick(2.5) -> [R("tell me more.",2.5)]` (agent still playing).
