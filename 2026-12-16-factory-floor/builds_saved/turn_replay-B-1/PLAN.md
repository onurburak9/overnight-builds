# PLAN: turn_replay (Spec T5)

Module: `turn_replay.py`, Python 3 stdlib only. Public API: `replay(lines, min_silence=0.5,
slow_silence=1.2, max_wait=3.0, interrupt_min=0.3) -> dict` and `report(result) -> str`.

---

## 1. Clause index (one-line restatements)

| id | restatement |
| --- | --- |
| P1 | Lines are numbered from 1 (blank lines count); each line is stripped; empty or `#`-first lines are skipped with no error. |
| P2 | A non-skipped line must `json.loads` (defaults) to a dict, else `bad_json`. |
| P3 | `t` must exist and be int/float (not bool), finite, `>= 0`, else `bad_t`; then `type` must be one of the six types, else `bad_type`; `t` checked first. |
| P4 | Per-type required fields with exact JSON types (bools must be true/false), else `bad_field`; extra keys ignored. |
| P5 | `t` must be `>=` the last accepted event's `t`, else `out_of_order`; equal times are processed in file order. |
| P6 | After an accepted `end`, any line that would otherwise be accepted gets `after_end`; other errors still take precedence. |
| P7 | Check order P2, P3, P4, P6, P5 (then C1). An error line is not an event: no time move, no timers. Errors are `(line_number, code)` in line order. |
| C1 | `config` may set `min_silence`, `slow_silence`, `max_wait`, `interrupt_min` to finite numbers `> 0` (not bool); only valid as the first accepted event; any other key, bad value, or not-first gives `bad_config`, no partial apply; checked after P5; a `bad_config` line is not accepted. |
| T1 | Before handling an accepted event at `t`, fire every timer due `<= t` in time order (interrupt first on ties, recompute after each firing); after handling, fire again. |
| T2 | Time moves only with accepted events; timers due after the last accepted event never fire (an `end` moves time to its `t`). |
| W1 | Words = whitespace split, lowercased, strip `, . ? !` from both ends, drop empties; backchannels `yeah uh-huh mm-hmm ok okay right sure`; others are content words. |
| U1 | VAD starts off with `vad_off = 0`; a `vad` repeating the current value is ignored. |
| U2 | Buffer = stripped finals since last reply (empty final adds nothing but clears the partial); pending partial = latest partial since last final/reply; a final clears it. |
| R2 | VAD off and buffer non-empty: reply due at `vad_off + (min_silence if last buffered final ends with . ? ! else slow_silence)`. |
| R3 | VAD off, buffer empty, pending partial has >= 1 word: reply due at `vad_off + max_wait`, text = partial stripped. |
| R4 | A final handled with VAD off whose reply due time is `<= t` fires the reply at `t`; a partial never does: an already-past R3 reply fires at its due time. |
| R5 | VAD on cancels the reply timer (buffer and partial kept); it is recomputed from the next VAD off. |
| R6 | Reply text = buffered finals joined by single spaces (or the partial for R3); firing creates a turn and clears buffer and partial. |
| G1 | Turn keys `n` (1..), `text`, `reply_at`, `user_end` (= the `vad_off` used for timing). |
| G2 | `first_audio` = `t` of the first playback start (not already playing) at/after `reply_at` while the turn is latest, else `None`; `latency = first_audio - user_end` or `None`. |
| G3 | `tools` (names in start order) and `tool_time` (0.0): a tool event belongs to the latest turn if it exists and its `first_audio` is None, else `stray_tool`; start of an open name / end of a non-open name gives `bad_tool`; end adds `end_t - start_t`; names may repeat; open tools of the previous turn are dropped when a new turn is created. G3 errors are recorded but the line is still an accepted event (moves time, fires timers). |
| G4 | When `first_audio` is set, all open tools of that turn close at that time (time added); tools still open at log end add nothing. |
| G5 | `interrupted` is False until an interrupt hits a playback started by this turn's `first_audio`. |
| B0 | Agent audio starts not playing; `agent_audio` repeating the current value is ignored. |
| B1 | While playing and not yet interrupted in this playback, with VAD on: interrupt due at `max(vad_on_time, playback_start) + interrupt_min`; VAD off or playback stop before then cancels. |
| B2 | Same window: a transcript (partial or final) with >= 2 content words (repeats count) fires an interrupt at the event's `t`, then is handled normally (U2, R4). |
| B3 | Same window: any other transcript is ignored entirely (not buffered, does not replace the partial). |
| B4 | At most one interrupt per playback; after it, transcripts are handled normally until playback stops; a new playback can be interrupted again. |
| B6 | Interrupts are `{"at": time, "turn": n}`; `n` is the turn whose `first_audio` started this playback, else `None`. |
| E1 | `end` fires timers per T1, then sets `result["end"] = t`; no accepted end -> `None`. |
| O1 | `replay` returns `{"turns", "interrupts", "errors", "end"}`; turns in `n` order, interrupts in time order (ties in firing order), errors sorted by line. |
| O2 | `report` returns the fixed-format text; every line ends with `\n`. |
| O3 | Line 2: `turns: N  interrupts: M  errors: K` from the result list lengths. |
| O4 | Header ` #  reply_at  latency  tools  int  text`; row format `f"{n:>2}  {reply_at:>8.3f}  {latency_field:>7}  {tool_time:>5.3f}  {int_field}  {text_field}"`; latency `.3f` or `-`; int `yes`/`no `; text truncated to 27 chars + `...` if longer than 30. |
| O5 | `latency p50: X  p90: Y  max: Z` over non-None latencies, nearest rank `ceil(K/100*count)` (1-based), `.3f`; none -> `latency p50: -  p90: -  max: -`. |
| O6 | `errors: none`, or `errors:` followed by `  line <n>: <code>` per error. |
| O7 | With no turns the header line is still printed and no rows follow. |

Note: the spec has no R1 and no B5; this is a numbering gap, not missing behaviour.

---

## 2. Design

### 2.1 State (one private object per `replay` call)

- `params`: dict of the four numbers, initialised from the arguments; replaced by a valid C1 config.
- `last_t`: `t` of the last accepted event (None before the first one).
- `accepted`: count of accepted events (for C1 "first accepted").
- `ended`: bool (accepted `end` seen).
- VAD: `vad_on: bool = False`, `vad_on_time = None`, `vad_off = 0`.
- User speech: `buffer: list[str]` (stripped non-empty finals), `partial: str | None`.
- Agent audio: `playing = False`, `play_start = None`, `play_turn: int | None`, `play_interrupted = False`.
- Tools of the latest turn: `open_tools: dict[name -> start_t]` (kept outside the turn dict).
- Output: `turns: list[dict]`, `interrupts: list[dict]`, `errors: list[tuple]`, `end = None`.

Turn dicts carry exactly these 9 keys: `n, text, reply_at, user_end, first_audio, latency,
tools, tool_time, interrupted`.

Timers are not stored; they are derived from state each time:

- `reply_due()`: None if `vad_on`. Else if `buffer`: `vad_off + (min_silence if buffer[-1][-1] in ".?!" else slow_silence)`, text `" ".join(buffer)`. Else if `partial` has >= 1 W1 word: `vad_off + max_wait`, text `partial.strip()`. Else None.
- `interrupt_due()`: if `playing and not play_interrupted and vad_on`: `max(vad_on_time, play_start) + interrupt_min`; else None.

### 2.2 Per-line pipeline (order of checks)

For `i, raw` in `enumerate(lines, 1)`:

1. P1: `s = raw.strip()`; if `s == ""` or `s[0] == "#"`: skip. (Non-str element: record `bad_json`, decision A13.)
2. P2: `json.loads(s)`; any exception (ValueError, RecursionError, ...) or non-dict -> `bad_json`.
3. P3: `t` present, `type(t) in (int, float)` (excludes bool), `math.isfinite(t)`, `t >= 0`, else `bad_t`. Then `type` is a str and in `("vad","stt","agent_audio","tool","config","end")` (compare with a tuple / check `isinstance(str)` first, so unhashable values do not raise), else `bad_type`.
4. P4: field checks per type (`isinstance(x, bool)` for bools; `isinstance(x, str)` for text; tool `name` str and non-empty; `phase` in `("start","end")`), else `bad_field`.
5. P6: if `ended` -> `after_end`.
6. P5: if `last_t is not None and t < last_t` -> `out_of_order`.
7. C1 (config only): if `accepted > 0`, or any key not in `{t,type,min_silence,slow_silence,max_wait,interrupt_min}`, or any of those values not (int/float, not bool, finite, > 0) -> `bad_config`. Validate all before applying.
8. Accepted: `fire_timers(t)`; handle event (may record a G3 error); `fire_timers(t)`; `last_t = t`; `accepted += 1`.

Any error in steps 2-7: append `(i, code)` and `continue` (no state change).

### 2.3 `fire_timers(t)`

Loop: `ri = interrupt_due()`, `rr = reply_due()`; candidates with due `<= t`; if none, stop.
Pick the smaller due; on a tie pick the interrupt. Fire it at its due time; repeat.

- `fire_interrupt(at)`: append `{"at": at, "turn": play_turn}`; `play_interrupted = True`; if `play_turn` is not None set `turns[play_turn-1]["interrupted"] = True`.
- `fire_reply(at, text)`: drop `open_tools`; append turn `{n, text, reply_at: at, user_end: vad_off, first_audio: None, latency: None, tools: [], tool_time: 0.0, interrupted: False}`; clear `buffer` and `partial`.

### 2.4 Event handlers

- `vad`: if same as current, ignore. On: `vad_on=True`, `vad_on_time=t` (reply timer is implicitly cancelled, R5; interrupt timer appears if playing). Off: `vad_on=False`, `vad_off=t` (interrupt timer implicitly cancelled).
- `stt` (text, final):
  - If `playing and not play_interrupted`: count content words (W1). If >= 2: `fire_interrupt(t)` then fall through to normal handling. Else: ignore (B3), return.
  - Normal: final -> `partial=None`; `s=text.strip()`; if `s`: `buffer.append(s)`. Then if not `vad_on` and `reply_due() <= t`: `fire_reply(t, ...)` (R4). Partial -> `partial = text` (no R4; a past-due R3 fires in the post-event `fire_timers` at its due time).
- `agent_audio`: same value -> ignore. Start: `playing=True`, `play_start=t`, `play_interrupted=False`, `play_turn=None`; if a latest turn exists and its `first_audio is None` (and `t >= reply_at`, always true, see A6): set `first_audio=t`, `latency=t-user_end`, close all `open_tools` adding `t-start` to `tool_time` (G4), clear `open_tools`, `play_turn = n`. Stop: `playing=False` (interrupt timer gone).
- `tool`: no turn, or latest `first_audio` not None -> `stray_tool`. start: name in `open_tools` -> `bad_tool`, else `open_tools[name]=t`, `tools.append(name)`. end: name not in `open_tools` -> `bad_tool`, else `tool_time += t - open_tools.pop(name)`.
- `config`: apply the values to `params` (already validated).
- `end`: `result["end"] = t`; `ended = True`.

### 2.5 `report(result)`

Build lines: `TURN REPORT`; `turns: {len}  interrupts: {len}  errors: {len}`; header; one row per turn (O4);
latency line (O5) with rank `r = -(-K*count // 100)` (integer ceil, avoids float error), value `sorted[r-1]`;
`errors: none` or `errors:` + `  line {n}: {code}` rows. Join with `\n` and add a trailing `\n`.

---

## 3. Ambiguities and decisions

- A1 (P3): `t` that is `-0.0` passes (`>= 0`). `1e400` parses to `inf` -> `bad_t`. `type` that is a list/dict/null -> `bad_type` (no crash).
- A2 (P4): tool `name` of only whitespace (`" "`) is non-empty -> accepted. `phase` other than `"start"/"end"` -> `bad_field` (wrong value counts as wrong field). Config has no P4 checks; all its value problems are `bad_config` (C1).
- A3 (P6/P5/C1): after `end`, a config line that is otherwise P2-P4-valid gets `after_end` (P6 precedes C1); an out-of-order line after end gets `after_end` (P6 precedes P5). A second `end` gets `after_end`.
- A4 (C1): "accepted event" includes G3-error tool lines and ignored duplicate `vad`/`agent_audio` lines and B3-ignored transcripts: all passed P2-P6/C1. A config with only `t` and `type` is valid, changes nothing, and counts as the first accepted event.
- A5 (C1, T1): config is an accepted event, so it moves `last_t`; it cannot fire timers (no state yet).
- A6 (G2): "at or after `reply_at`" is read as "a playback start handled after the turn was created". A playback that started before the turn existed never becomes its `first_audio`, even if its start time `>= reply_at` (possible only when an R3 reply fires at a past due time, R4). Since reply_at never exceeds the current time, any start handled after creation qualifies.
- A7 (B1/B2): an interrupt does not stop agent audio; only `agent_audio playing:false` stops it.
- A8 (B2/T1): a B2 interrupt at `t` cancels the pending B1 timer for that playback (one per playback, B4). Pre-event `fire_timers` runs first, so a B1 interrupt due `<= t` wins over the B2 transcript, which is then handled normally.
- A9 (T1): a reply needs VAD off and a B1 interrupt needs VAD on, so both can never be due at the same time; the "interrupt first" tie rule is implemented but not externally observable. The loop fires at most one of each per call.
- A10 (R2/U2): the punctuation test looks at the last character of the last stripped final in the buffer (`"Done.\""` -> slow). An empty final is not "in the buffer" and does not affect it.
- A11 (U2/R3): a partial with no W1 words still replaces the pending partial (so it cancels an R3 reply); during playback it is B3-ignored instead (0 content words).
- A12 (R4): R4 only applies to finals that were actually handled (not B3-ignored). `user_end` for R4 is the current `vad_off`, which may be the initial `0`.
- A13 (P2): a non-string element in `lines` is recorded as `bad_json` (never raise). A string element is one line even if it contains an inner newline.
- A14 (G1/G3): turn dicts keep exactly the 9 listed keys; open tools live in internal state. Numbers keep the type they came with (`reply_at` may be an int when it equals an event `t`); `tool_time` starts `0.0`.
- A15 (O4): text is printed as-is (no escaping of tabs/newlines); "longer than 30" means `len(text) > 30`; exactly 30 chars are printed whole. `n` wider than 2 and numbers wider than their field simply widen the row.
- A16 (O5): nearest rank computed with integer arithmetic `ceil(K*count/100)` to avoid float error.
- A17 (O6/O1): `report` accepts errors as any 2-item sequence (tuple or list).
- A18 (T1, R4): when a partial makes an R3 reply past-due, it fires in the post-event `fire_timers` with `reply_at` = due time `< t`; interrupts stay in time order because no interrupt can become newly due in the past.
- A19 (B6): `play_turn` is set only when the playback start sets some turn's `first_audio`; otherwise `None`, also when a turn is created later during that playback.

---

## 4. Test list

Shorthand (each maps to exactly one JSON line):
- `vad(t,b)` = `{"t":t,"type":"vad","speaking":b}`
- `fin(t,"x")` = `{"t":t,"type":"stt","text":"x","final":true}`; `par(t,"x")` = same with `"final":false`
- `aud(t,b)` = `{"t":t,"type":"agent_audio","playing":b}`
- `tool(t,"n","start"|"end")` = `{"t":t,"type":"tool","name":"n","phase":...}`
- `cfg(t,k=v,...)` = `{"t":t,"type":"config","k":v,...}`; `end(t)` = `{"t":t,"type":"end"}`
- `T(n,text,reply_at,user_end,first_audio,latency,tools,tool_time,interrupted)` = the turn dict.
- `I(at,turn)` = `{"at":at,"turn":turn}`.

Default params unless stated. Float results compared with `pytest.approx(abs=1e-9)`; boundary tests use
binary-exact values. Expected result fields not listed are `turns=[]`, `interrupts=[]`, `errors=[]`, `end=None`.

### Reading the log (P1-P7)

1. P1 skip: `["", "   ", "# c", "  #x\n", end(0)]` -> errors `[]`, `end=0`.
2. P2: `['{"t":1,"type":"end"', '[1,2]', '"s"', 'null', '{"t":1,"type":"end"} x']` -> errors `[(1,'bad_json'),(2,'bad_json'),(3,'bad_json'),(4,'bad_json'),(5,'bad_json')]`, `end=None`.
3. P3 bad_t: `['{"type":"end"}', '{"t":true,"type":"end"}', '{"t":"1","type":"end"}', '{"t":-0.5,"type":"end"}', '{"t":NaN,"type":"end"}', '{"t":Infinity,"type":"end"}', '{"t":1e400,"type":"end"}']` -> lines 1-7 all `bad_t`.
4. P3 bad_type and order: `['{"t":1}', '{"t":1,"type":"foo"}', '{"t":1,"type":["vad"]}', '{"t":1,"type":{"a":1}}', '{"t":"x","type":"foo"}']` -> `[(1,'bad_type'),(2,'bad_type'),(3,'bad_type'),(4,'bad_type'),(5,'bad_t')]`.
5. P4 bad_field: `['{"t":0,"type":"vad","speaking":1}', '{"t":0,"type":"vad"}', '{"t":0,"type":"stt","text":5,"final":true}', '{"t":0,"type":"stt","text":"a","final":"true"}', '{"t":0,"type":"stt","text":"a"}', '{"t":0,"type":"agent_audio","playing":0}', '{"t":0,"type":"tool","name":"","phase":"start"}', '{"t":0,"type":"tool","name":"x","phase":"stop"}', '{"t":0,"type":"tool","name":3,"phase":"start"}', '{"t":0,"type":"vad","speaking":false,"x":1}']` -> lines 1-9 `bad_field`; line 10 accepted (extra key ignored, duplicate value ignored), no error.
6. P2 duplicate keys: `['{"t":5,"t":1,"type":"end"}']` -> `end=1`, errors `[]`.
7. P5 + equal times: `[vad(2,true), vad(1,false), vad(2,false), end(2)]` -> errors `[(2,'out_of_order')]`, `end=2`, turns `[]`.
8. P6: `[end(1), vad(2,true), vad(0,true), "bad", "", end(3), '{"t":3,"type":"vad","speaking":"x"}', cfg(4,min_silence=-1)]` -> errors `[(2,'after_end'),(3,'after_end'),(4,'bad_json'),(6,'after_end'),(7,'bad_field'),(8,'after_end')]`, `end=1`.
9. P7 error line moves no time: `[vad(0.5,true), vad(1.0,false), fin(1.125,"Hello."), '{"t":9,"type":"bogus"}', end(1.25)]` -> errors `[(4,'bad_type')]`, `end=1.25`, turns `[]` (reply due 1.5 never fires; line 5 not out_of_order).
10. P1 line endings: `['  {"t":0,"type":"end"}\r\n']` -> `end=0`, errors `[]`.
11. Never raises: `["[" * 100000, 42]` -> errors `[(1,'bad_json'),(2,'bad_json')]` (A13).

### Config (C1)

12. Valid config overrides arguments: `replay([cfg(0,min_silence=0.25), vad(0.25,true), fin(0.5,"Yes."), vad(1.0,false), end(1.25)], min_silence=5)` -> turns `[T(1,"Yes.",1.25,1.0,None,None,[],0.0,False)]`, `end=1.25`.
13. bad_config variants then valid: `[cfg(0,foo=1), cfg(0,min_silence=0), cfg(0,max_wait=true), cfg(0,slow_silence=2,min_silence=-1), '{"t":0,"type":"config","min_silence":NaN}', '{"t":0,"type":"config","interrupt_min":"1"}', cfg(0,slow_silence=2), cfg(0,min_silence=1), vad(0,true), fin(0.5,"hello"), vad(1.0,false), end(3.0)]` -> errors `[(1,'bad_config'),(2,'bad_config'),(3,'bad_config'),(4,'bad_config'),(5,'bad_config'),(6,'bad_config'),(8,'bad_config')]`, turns `[T(1,"hello",3.0,1.0,None,None,[],0.0,False)]`, `end=3.0`.
14. No partial apply: `[cfg(0,slow_silence=2,min_silence=-1), vad(0,true), fin(0.5,"hello"), vad(1.0,false), end(2.5)]` -> errors `[(1,'bad_config')]`, turns `[T(1,"hello",2.2,1.0,None,None,[],0.0,False)]` (default 1.2 used).
15. Config not first / out of order: `[vad(1.0,true), cfg(0.5,min_silence=1), cfg(1.0,min_silence=1), end(1.0)]` -> errors `[(2,'out_of_order'),(3,'bad_config')]`, `end=1.0`.
16. G3-error tool counts as accepted: `[tool(0,"x","start"), cfg(0,min_silence=0.25), fin(0.5,"Hi."), end(1)]` -> errors `[(1,'stray_tool'),(2,'bad_config')]`, turns `[T(1,"Hi.",0.5,0,None,None,[],0.0,False)]` (R4 with default 0.5: due 0.5 <= 0.5), `end=1`.

### Words, user turns, replies (W1, U1, U2, R2-R6)

17. R2 min_silence + latency: `[vad(1.0,true), fin(1.125,"What time is it?"), vad(1.25,false), aud(2.0,true), end(3.0)]` -> turns `[T(1,"What time is it?",1.75,1.25,2.0,0.75,[],0.0,False)]`, `end=3.0`.
18. R2 slow, not yet due (T2): `replay([vad(0,true), fin(0.5,"hello there"), vad(1.0,false), end(2.0)], slow_silence=1.25)` -> turns `[]`, `end=2.0`.
19. R2 slow, due exactly at end: same with `end(2.25)` -> turns `[T(1,"hello there",2.25,1.0,None,None,[],0.0,False)]`.
20. T2 no end: `[vad(0,true), fin(0.25,"Hi."), vad(1.0,false)]` -> turns `[]`, `end=None`.
21. R3 partial timeout: `[vad(0,true), par(0.25,"book a"), vad(0.5,false), end(3.5)]` -> turns `[T(1,"book a",3.5,0.5,None,None,[],0.0,False)]`.
22. R3 needs a word: `[vad(0,true), par(0.25,"... ?"), vad(0.5,false), end(10)]` -> turns `[]`.
23. R4 final, VAD never on: `[fin(2,"Hi."), end(2)]` -> turns `[T(1,"Hi.",2,0,None,None,[],0.0,False)]`.
24. R4 partial past-due fires at due time: `[par(5,"turn on lights"), end(5)]` -> turns `[T(1,"turn on lights",3.0,0,None,None,[],0.0,False)]`.
25. R4 punctuation switch: `[vad(0,true), fin(0.5,"hello"), vad(1.0,false), fin(1.75,"there."), end(2)]` -> turns `[T(1,"hello there.",1.75,1.0,None,None,[],0.0,False)]`.
26. R5 cancel and recompute, buffer kept: `[vad(0,true), fin(0.25,"a b."), vad(0.5,false), vad(0.75,true), fin(0.875,"c"), vad(1.0,false), end(3.0)]` -> turns `[T(1,"a b. c",2.2,1.0,None,None,[],0.0,False)]`.
27. U1 duplicate vad ignored: `[vad(0,true), fin(0.25,"x."), vad(1.0,false), vad(1.25,false), end(1.5)]` -> turns `[T(1,"x.",1.5,1.0,None,None,[],0.0,False)]`.
28. U2 empty final clears partial: `[vad(0,true), par(0.125,"hold on"), fin(0.25,"   "), vad(0.5,false), end(10)]` -> turns `[]`.
29. R6 join/strip, partial ignored when buffer non-empty: `[vad(0,true), fin(0.125,"  hi  "), fin(0.25,"how are you?"), par(0.375,"extra"), vad(0.5,false), end(1.0)]` -> turns `[T(1,"hi how are you?",1.0,0.5,None,None,[],0.0,False)]`.
30. R2 last final decides: `[vad(0,true), fin(0.25,"Hi."), fin(0.5,"um"), vad(1.0,false), end(1.5)]` -> turns `[]` (slow 1.2 -> due 2.2); with `end(2.25)` instead -> one turn, text `"Hi. um"`, `reply_at` 2.2.
31. R6 clears state: `[fin(1,"A."), fin(2,"B."), end(2)]` -> turns `[T(1,"A.",1,0,None,None,[],0.0,False), T(2,"B.",2,0,None,None,[],0.0,False)]`.

### Tools (G1-G4)

32. G3/G4 accumulation: `[fin(1.0,"Hi."), tool(2.0,"search","start"), tool(2.25,"search","end"), tool(2.5,"search","start"), tool(2.5,"db","start"), aud(3.0,true), end(3.0)]` -> turns `[T(1,"Hi.",1.0,0,3.0,3.0,["search","search","db"],1.25,False)]`, errors `[]`.
33. G3 errors: `[tool(0,"x","start"), cfg(0,min_silence=0.25), fin(0.5,"Hi."), tool(0.75,"y","end"), tool(1.0,"a","start"), tool(1.25,"a","start"), aud(2.0,true), tool(2.5,"b","start"), end(3)]` -> errors `[(1,'stray_tool'),(2,'bad_config'),(4,'bad_tool'),(6,'bad_tool'),(8,'stray_tool')]`, turns `[T(1,"Hi.",0.5,0,2.0,2.0,["a"],1.0,False)]`.
34. G3 drop on new turn: `[fin(1.0,"A."), tool(1.5,"s","start"), fin(2.0,"B."), tool(2.5,"s","end"), end(3.0)]` -> turns `[T(1,"A.",1.0,0,None,None,["s"],0.0,False), T(2,"B.",2.0,0,None,None,[],0.0,False)]`, errors `[(4,'bad_tool')]`.
35. Tool event fires timers first (T1): `[vad(0,true), fin(0.25,"ok."), vad(0.5,false), tool(1.0,"lookup","start"), end(1.0)]` -> turns `[T(1,"ok.",1.0,0.5,None,None,["lookup"],0.0,False)]`, errors `[]` (open tool adds nothing, G4).

### Agent audio and barge-in (G2, G5, B0-B6)

36. B1 interrupt by VAD: `[vad(0.5,true), fin(0.625,"Hi."), vad(0.75,false), aud(1.5,true), vad(2.0,true), vad(2.5,false), aud(3.0,false), end(3.0)]` -> turns `[T(1,"Hi.",1.25,0.75,1.5,0.75,[],0.0,True)]`, interrupts `[I(2.3,1)]`.
37. B1 cancelled by VAD off before due: as 36 but `vad(2.25,false)` -> turn `interrupted=False`, interrupts `[]`.
38. B1 boundary: `replay([aud(1.0,true), vad(2.0,true), vad(2.25,false), end(3)], interrupt_min=0.25)` -> interrupts `[I(2.25,None)]`.
39. B1 boundary on playback stop: `replay([aud(1.0,true), vad(2.0,true), aud(2.25,false), end(3)], interrupt_min=0.25)` -> interrupts `[I(2.25,None)]`; with `aud(2.0,false)` instead (before due) -> `[]`.
40. B1 VAD on before playback: `replay([vad(0.25,true), aud(1.0,true), end(2.0)], interrupt_min=0.25)` -> interrupts `[I(1.25,None)]`.
41. B4 one per playback, new playback again: `replay([aud(0,true), vad(0.25,true), vad(0.75,false), vad(1.0,true), aud(1.25,false), aud(1.5,true), end(2.0)], interrupt_min=0.25)` -> interrupts `[I(0.5,None), I(1.75,None)]`.
42. B2 partial interrupt, then R3 from old vad_off: `[vad(0.5,true), fin(0.75,"Hi."), vad(1.0,false), aud(2.0,true), par(2.5,"no, no"), end(4.0)]` -> turns `[T(1,"Hi.",1.5,1.0,2.0,1.0,[],0.0,True), T(2,"no, no",4.0,1.0,None,None,[],0.0,False)]`, interrupts `[I(2.5,1)]`.
43. B3 ignored transcripts: as 42 but lines 5.. are `par(2.5,"okay sure"), par(2.75,"yeah, I"), fin(3.0,"Uh-huh!"), end(4.0)` -> turns `[T(1,"Hi.",1.5,1.0,2.0,1.0,[],0.0,False)]`, interrupts `[]`.
44. W1 stripping/case/repeats: `[aud(0,true), par(0.5,"Okay... WAIT!"), par(0.75,"Uh-huh, wait wait"), end(1)]` -> interrupts `[I(0.75,None)]` (line 2 has 1 content word, ignored; line 3 has 2).
45. B4 normal handling after interrupt + A6: `[aud(0.5,true), par(1.0,"stop it now"), par(1.5,"okay"), aud(3.5,false), aud(4.0,true), end(4.0)]` -> interrupts `[I(1.0,None)]`, turns `[T(1,"okay",3.0,0,4.0,4.0,[],0.0,False)]` (the playback still running at 3.0 is not a start).
46. A6 past-due R3 during playback: `[aud(4.0,true), par(5.0,"turn on lights"), end(6.0)]` -> interrupts `[I(5.0,None)]`, turns `[T(1,"turn on lights",3.0,0,None,None,[],0.0,False)]`.
47. B2 final + R4: `[fin(1.0,"Hi."), aud(2.0,true), fin(3.0,"No, stop that."), end(3.0)]` -> turns `[T(1,"Hi.",1.0,0,2.0,2.0,[],0.0,True), T(2,"No, stop that.",3.0,0,None,None,[],0.0,False)]`, interrupts `[I(3.0,1)]`.
48. B0 duplicate start ignored / G2 only latest turn: `[fin(1.0,"A."), aud(1.5,true), aud(1.75,true), aud(2.0,false), fin(2.5,"B."), fin(3.0,"C."), aud(3.5,true), end(4)]` -> turns `[T(1,"A.",1.0,0,1.5,1.5,[],0.0,False), T(2,"B.",2.5,0,None,None,[],0.0,False), T(3,"C.",3.0,0,3.5,3.5,[],0.0,False)]`.
49. Interrupt of a later playback is not the turn's (B6, G5): `[fin(1.0,"A."), aud(1.5,true), aud(2.0,false), aud(2.5,true), par(3.0,"hey listen"), end(3)]` -> interrupts `[I(3.0,None)]`; the partial is then handled and its R3 reply (due 0+3.0=3.0 <= 3.0) fires after the event -> turns `[T(1,"A.",1.0,0,1.5,1.5,[],0.0,False), T(2,"hey listen",3.0,0,None,None,[],0.0,False)]`.

### End (E1)

50. End fires timers then records: `[vad(0,true), fin(0.25,"Hi."), vad(1.0,false), end(1.5), vad(2,true)]` -> turns `[T(1,"Hi.",1.5,1.0,None,None,[],0.0,False)]`, `end=1.5`, errors `[(5,'after_end')]`.

### Report (O2-O7)

51. O7 empty: `report({"turns":[],"interrupts":[],"errors":[],"end":None})` ->
    `"TURN REPORT\nturns: 0  interrupts: 0  errors: 0\n #  reply_at  latency  tools  int  text\nlatency p50: -  p90: -  max: -\nerrors: none\n"`.
52. Spec example: result with turns `[T(1,"What time is it?",1.7,0.788,1.7,0.912,["x"],0.25,True), T(2,"ok",6.0,5.0,None,None,[],0.0,False)]`, one interrupt, errors `[(3,"bad_json")]` -> exactly the spec block:
    ```
    TURN REPORT
    turns: 2  interrupts: 1  errors: 1
     #  reply_at  latency  tools  int  text
     1     1.700    0.912  0.250  yes  What time is it?
     2     6.000        -  0.000  no   ok
    latency p50: 0.912  p90: 0.912  max: 0.912
    errors:
      line 3: bad_json
    ```
53. Report of test 17 result -> rows: `" 1     1.750    0.750  0.000  no   What time is it?"`, latency line `"latency p50: 0.750  p90: 0.750  max: 0.750"`, last line `"errors: none"`.
54. O4 truncation: text `"abcdefghijklmnopqrstuvwxyz1234"` (30 chars) printed whole; `"abcdefghijklmnopqrstuvwxyz12345"` (31) printed `"abcdefghijklmnopqrstuvwxyz1..."`.
55. O4 wide values: turn `n=10, reply_at=12345.6789, latency=None, tool_time=12.5, interrupted=True, text="x"` -> row `"10  12345.679        -  12.500  yes  x"`.
56. O5 percentiles: latencies `[2.0, 0.5, 1.0, None]` -> `"latency p50: 1.000  p90: 2.000  max: 2.000"`; `[0.5, 1.0]` -> `"latency p50: 0.500  p90: 1.000  max: 1.000"`; `[1..10]` -> `"latency p50: 5.000  p90: 9.000  max: 10.000"`.
57. O6 multiple errors in order: errors `[(1,"bad_json"),(4,"stray_tool")]` -> ends with `"errors:\n  line 1: bad_json\n  line 4: stray_tool\n"`.
58. O2: every line of every report ends with `\n` and the text ends with exactly one `\n`.
