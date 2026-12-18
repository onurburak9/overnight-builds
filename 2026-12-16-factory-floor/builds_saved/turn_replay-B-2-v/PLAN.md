# PLAN: turn_replay

Source: `SPEC.md` (a product brief). The brief has **no clause ids**, so this plan assigns
ids `B1`..`B27` in reading order; everything below cites them.

## 1. Clauses

| id | restatement |
|----|-------------|
| B1 | Deliver one module `turn_replay.py`, Python 3 standard library only. |
| B2 | `replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3) -> dict`. |
| B3 | `report(result: dict) -> str` renders a `replay` result. |
| B4 | `lines` is the JSON Lines log as a list of strings, one event per element. |
| B5 | Every event has a time `t` in seconds and a `type`. |
| B6 | `vad` events carry `speaking: bool`. |
| B7 | `stt` events carry `text` and `final: bool`. |
| B8 | `agent_audio` events carry `playing: bool`. |
| B9 | `tool` events carry `name` and `phase` (`"start"` / `"end"`). |
| B10 | `config` events may override any of the four settings. |
| B11 | `end` marks the end of the log. |
| B12 | After the user stops speaking, reply after `min_silence` if the last final transcript ends in `.`, `?` or `!`. |
| B13 | Otherwise (last final not finished-looking) reply after the longer `slow_silence`. |
| B14 | If only a partial transcript exists, wait up to `max_wait`. |
| B15 | User talking over agent audio for at least `interrupt_min` counts as an interrupt. |
| B16 | User saying something real (not a backchannel like "yeah"/"ok") over the agent counts as an interrupt. |
| B17 | Track tool names and tool time per turn. |
| B18 | Never crash on messy logs. |
| B19 | Record bad lines as `(line_number, code)`; codes: `bad_json`, `bad_t`, `bad_type`, `bad_field`, `out_of_order`, `after_end`, `bad_config`, `stray_tool`, `bad_tool`. |
| B20 | Blank lines and `#` comment lines are skipped (not errors). |
| B21 | `replay` returns `{"turns": [...], "interrupts": [...], "errors": [...], "end": t or None}`. |
| B22 | A turn is `{n, text, reply_at, user_end, first_audio, latency, tools, tool_time, interrupted}`, `latency = first_audio - user_end`. |
| B23 | An interrupt is `{"at": t, "turn": n}`. |
| B24 | `report` starts with `TURN REPORT` and a counts line `turns: X  interrupts: Y  errors: Z`. |
| B25 | Then a table: `#`, `reply_at`, `latency`, `tools`, `int`, `text`, one row per turn, layout as in the example. |
| B26 | Then `latency p50: ..  p90: ..  max: ..`. |
| B27 | Then `errors:` and one `  line N: code` line per error. |

## 2. Design

### 2.1 State (all internal to one `replay` call)

- `settings`: dict of the four values, seeded from the arguments (B2), changed by `config` (B10).
- `clock`: time of the last *advancing* line (see 2.3), `None` at start.
- `ended`: bool; `end_t`: `t` of the `end` event or `None`.
- `turns`: list of turn records (output dicts plus private fields below).
- `open_turn`: the turn the user is currently in (speaking or waiting for the reply decision), or `None`.
  Private fields: `speaking` (bool), `user_end`, `finals` (list of str), `partial` (str or None),
  `last_stt_final` (True/False/None = no stt yet), `floor` (time of the last input change, see 2.4).
- `last_replied`: most recent turn whose `reply_at` has been set, or `None`.
- `user_speaking`: bool (mirror of the last accepted `vad`).
- `agent_playing`: bool; `audio_owner`: turn record (or `None`) attributed at the last
  `playing` false->true transition; `episode_interrupted`: bool for the current playback episode.
- `overlap_start`, `overlap_floor`: set while `user_speaking and agent_playing`, else `None`.
- `open_tools`: dict name -> (start_t, turn record).
- `interrupts`, `errors`: output lists.

### 2.2 Per-line order of checks (first failure wins; one error per line; the line is otherwise ignored)

Line numbers are 1-based positions in `lines`, counting blank and comment lines.

1. Element is not a `str` -> `bad_json`.
2. `s.strip()` is empty, or starts with `#` -> skip silently (B20).
3. `json.loads` raises, or the value is not a `dict` -> `bad_json`.
4. `t` missing, not `int`/`float`, a `bool`, not finite (NaN/inf), or `< 0` -> `bad_t`.
5. `type` missing, not a `str`, or not one of `vad stt agent_audio tool config end` -> `bad_type`.
6. An `end` was already accepted -> `after_end` (also for a second `end`).
7. `clock is not None and t < clock` -> `out_of_order` (equal `t` is fine).
8. Field shape (B6-B9) -> `bad_field`:
   - `vad`: `speaking` must be a `bool`.
   - `stt`: `text` must be a `str`; `final` must be a `bool`.
   - `agent_audio`: `playing` must be a `bool`.
   - `tool`: `name` must be a non-empty `str`; `phase` must be a `str`.
   - `config`: see step 8b. `end`: no fields required.
   Extra unknown keys are ignored for every type except `config`.
   8b. `config` -> `bad_config` if any key other than `t`, `type` is not one of the four setting
   names, or any value is not an `int`/`float` (bool excluded), not finite, or `<= 0`, or if after
   merging `min_silence > slow_silence`. All-or-nothing: a bad config changes nothing. `{}` (no
   setting keys) is a valid no-op.
9. **Advance**: `clock = t`; fire due timers (2.4) with deadlines `<= t`, in deadline order
   (tie: reply timer before overlap timer).
10. Tool semantics -> `bad_tool` / `stray_tool` (2.6). These lines have already advanced the clock.
11. Apply the event (2.5).

At the end of input nothing else fires: timers fire only when an accepted line's `t` reaches them
(an `end` at `T` fires every deadline `<= T`). Final clock `T_final = end_t` if present, else `clock`.

### 2.3 What advances the clock
Only lines that pass steps 1-8 advance the clock (step 9). Lines rejected at steps 1-8 never
change state. Lines rejected at step 10 (`bad_tool`/`stray_tool`) did advance it.

### 2.4 Timers (lazy, evaluated from current state)

**Reply timer** (exists while `open_turn` exists and is not speaking, i.e. user_end set):
- `silence`: if `last_stt_final is True` and the last final's `text.rstrip()` ends with `.`, `?`
  or `!` -> `min_silence` (B12); if `last_stt_final is True` otherwise -> `slow_silence` (B13);
  if the latest stt is a partial, or the turn has no stt at all -> `max_wait` (B14).
- `deadline = max(user_end + silence, floor)` where `floor` = time of the latest event that changed
  the inputs while waiting (the `vad` false itself, an `stt` for this turn, or a `config`).
- Firing: `reply_at = round(deadline, 6)`; turn leaves `open_turn`; `last_replied = turn`.

**Overlap timer** (exists while `overlap_start is not None` and the episode is not yet interrupted):
- `deadline = max(overlap_start + interrupt_min, overlap_floor)`; `overlap_floor` = overlap start
  or the time of a later `config`.
- Firing: record interrupt `{"at": round(deadline, 6), "turn": owner.n or None}` (2.7).

Settings are read when a deadline is evaluated, so a `config` affects pending timers, but never
moves a deadline before the `config`'s own `t` (the floor).

### 2.5 Applying events

- `vad speaking=true`:
  - already speaking -> ignore.
  - `open_turn` exists (waiting) -> user resumed: same turn, `speaking=True`, `user_end=None`.
  - else -> new turn `n = len(turns)+1`, all output fields at defaults, `open_turn` = it.
  - If `agent_playing` and no overlap yet -> `overlap_start = overlap_floor = t`.
- `vad speaking=false`: not speaking -> ignore. Else `speaking=False`, `user_end=t`, `floor=t`,
  clear overlap.
- `stt`: no `open_turn` -> ignored (no error). Else: if `final` -> append `text.strip()` to `finals`
  if non-blank, set `partial=None`, `last_stt_final=True`, remember last final text;
  else `partial = text.strip()`, `last_stt_final=False`. If waiting, `floor=t`.
  Then the real-words interrupt check (2.7).
- `agent_audio playing=true`: already playing -> ignore. Else `agent_playing=True`,
  `audio_owner=last_replied`, `episode_interrupted=False`; if owner not None and its
  `first_audio is None` -> `first_audio=t`, `latency=round(t-user_end, 6)`. If `user_speaking`
  -> overlap starts at `t`.
- `agent_audio playing=false`: not playing -> ignore. Else stop, clear overlap.
- `tool start`: attribute to `last_replied`; append name to `tools`; `open_tools[name]=(t, turn)`.
- `tool end`: pop `open_tools[name]`; `turn.tool_time += t - start`.
- `config`: merge; reset `floor` of a waiting turn and `overlap_floor` to `t`.
- `end`: `ended=True`, `end_t=t` (timers already fired in step 9).
- After all lines: each still-open tool adds `T_final - start` to its turn (if `T_final` is not None).
  Round every `tool_time` to 6 dp (stored as float, `0.0` when none).

Turn `text` = `" ".join(finals)`, plus `" " + partial` if the latest stt was a partial
(just `partial` if no finals); `""` if no stt. Computed when the reply fires, or at the end of
input for turns that never got one. Stt after the reply is not part of the turn (it is ignored).

### 2.6 Tool semantic checks (step 10)
- `phase` not `"start"`/`"end"` -> `bad_tool`.
- `start` while a tool of the same `name` is open -> `bad_tool`.
- `start` when `last_replied is None` -> `stray_tool`.
- `end` with no open tool of that `name` -> `stray_tool`.

### 2.7 Interrupts (B15, B16, B23)
- A playback episode runs from `playing` false->true to true->false. At most **one** interrupt per
  episode.
- Duration rule: overlap timer fires (2.4).
- Real-words rule: an accepted `final` stt while `agent_playing`, an `open_turn` exists, the
  episode is not yet interrupted, and the text is not a backchannel -> interrupt at the stt's `t`.
- Backchannel test: lowercase, replace `, . ! ?` with spaces, split on whitespace; blank, or every
  token in `{yeah, yep, yes, ok, okay, mhm, hmm, mm, right, sure, uh-huh, mm-hmm}` -> backchannel.
- On interrupt: append `{"at", "turn": owner.n}` (`None` when the audio had no owner, e.g. a
  greeting before any reply); set owner `interrupted=True`; mark episode interrupted; clear the
  overlap timer.

### 2.8 Output (B21-B23)
- `turns`: public keys only, in creation order. `reply_at`, `latency`, `tool_time`, interrupt `at`
  rounded with `round(x, 6)`; `user_end`, `first_audio`, `end` are the raw `t` values (an int stays
  an int). `None` where unknown; `latency` is `None` unless both ends are known.
- `errors`: list of tuples `(line_number, code)` in line order.

### 2.9 report (B24-B27)
```
TURN REPORT
turns: {len(turns)}  interrupts: {len(interrupts)}  errors: {len(errors)}
 #  reply_at  latency  tools  int  text
{n:>2}  {reply_at:>8}  {latency:>7}  {tool_time:>5}  {yes|no:<3}  {text}     (one per turn)
latency p50: {p50}  p90: {p90}  max: {max}
errors:                                                                         (only if errors)
  line {n}: {code}
```
- Numbers `f"{x:.3f}"`; `None` -> `-`. Widths are minimums (wider values just push right).
- Each line is `rstrip`ped; `\r`/`\n` in text become spaces.
- Percentiles over non-None latencies, nearest rank: sorted `v`, `p` -> `v[ceil(p/100*N)-1]`.
  No latencies -> `latency p50: -  p90: -  max: -`.
- Output is the lines joined by `\n` with one trailing `\n`.

## 3. Ambiguities and decisions

| # | clause | ambiguity | decision |
|---|--------|-----------|----------|
| A1 | all | Brief has no clause ids. | Assigned B1-B27 (section 1). |
| A2 | B19 | Which code wins when a line has several faults. | Fixed order in 2.2; one error per line. |
| A3 | B19 | JSON that is valid but not an object (`[1]`, `3`); non-string list elements. | `bad_json`. |
| A4 | B5 | Valid `t` values. | int/float, not bool, finite, `>= 0`; else `bad_t`. |
| A5 | B19 | `after_end` vs `bad_type` ordering. | Type is checked first (a line must be an event to be "after end"). |
| A6 | B19 | Does a rejected line move the clock for `out_of_order`? | No, except `stray_tool`/`bad_tool` (they need timers fired to be judged). |
| A7 | B19 | Equal timestamps. | Allowed; processed in log order. |
| A8 | B9/B19 | `bad_field` vs `bad_tool` vs `stray_tool`. | Wrong types/missing -> `bad_field`; unknown phase string or duplicate start -> `bad_tool`; end without start or start before any reply -> `stray_tool`. |
| A9 | B10 | What makes a config bad. | Unknown key, non-number/bool, non-finite, `<= 0`, or `min_silence > slow_silence` after merge; atomic. |
| A10 | B10 | When a config takes effect. | Immediately, including pending timers, floored at the config's `t`. |
| A11 | B2 | Bad function arguments. | Trusted, not validated. |
| A12 | B12-B14 | When is the reply decision taken? There is no clock besides events. | Lazy timers fire when a later accepted line's `t` reaches the deadline (inclusive). If nothing reaches it, `reply_at` is `None`. |
| A13 | B12 | Which transcript decides: last final, or latest stt? | Latest stt of the turn: final -> B12/B13 by punctuation; partial (even after an earlier final) -> B14. |
| A14 | B14 | A final arrives while waiting on `max_wait`. | Recompute; `reply_at = max(user_end + silence, arrival t)`. |
| A15 | B14 | A turn with no stt at all. | Treated like partial-only (`max_wait`), `text = ""`; still a turn. |
| A16 | B12 | "Ends in . ? !" | After `rstrip()`; ASCII only; `...` counts as finished. Blank final -> not finished. |
| A17 | B22 | Turn text with several finals/partials. | Finals joined by one space, plus a trailing pending partial; partials replace each other. |
| A18 | B22 | stt outside an open turn (before any speech, after the reply). | Ignored, no error. |
| A19 | B12 | User resumes speaking before the reply fires. | Same turn continues; at/after the deadline it is a new turn. |
| A20 | B6 | Repeated `vad`/`agent_audio` values. | Ignored, no error. |
| A21 | B22 | Which turn owns agent audio / `first_audio`. | Most recent replied turn at the false->true transition; only the first such transition sets `first_audio`. |
| A22 | B15 | "Long enough". | Continuous overlap of user speech and agent playback `>= interrupt_min`; `at = overlap_start + interrupt_min`. |
| A23 | B16 | "Something real"; which stt counts. | Final stt only, while agent plays and a user turn is open; backchannel token set in 2.7. |
| A24 | B15/B16 | Counting multiple interrupts. | At most one per playback episode. |
| A25 | B23 | Interrupt of audio with no owner turn (greeting). | Recorded with `"turn": None`. |
| A26 | B17 | Which turn a tool belongs to. | Most recent replied turn at start; whole duration goes there even if it ends later. |
| A27 | B17 | Tool never ended. | Counted until `T_final` (end `t`, else last clock). |
| A28 | B22 | Float noise. | Computed values rounded to 6 dp. |
| A29 | B21 | Turns unfinished at end of log. | Kept, with `None` fields. |
| A30 | B19 | Error tuple form. | Python tuples `(int, str)`. |
| A31 | B25 | `int` column, empty text, trailing spaces, long numbers. | `yes`/`no`; lines rstripped; widths are minimums. |
| A32 | B26 | Percentile method; no data. | Nearest rank; `-` for all three. |
| A33 | B27 | `errors:` header when there are none. | Omitted. |
| A34 | B24 | Trailing newline. | Exactly one. |
| A35 | B11 | Second `end`. | `after_end`. |

## 4. Tests

Notation: `V(t,b)` = `{"t":t,"type":"vad","speaking":b}`, `S(t,"x",f)` = stt with `final=f`,
`A(t,b)` = agent_audio, `T(t,"name","phase")` = tool, `C(t,{...})` = config, `E(t)` = end.
Each is one JSON line. Defaults 0.5 / 1.2 / 3.0 / 0.3 unless noted. Turn dicts list only the
fields that matter; unlisted fields are the defaults `tools=[]`, `tool_time=0.0`,
`interrupted=False`, `first_audio=None`, `latency=None`.

### Parsing and errors (B4, B5, B18-B20)
1. `[]` -> `{"turns": [], "interrupts": [], "errors": [], "end": None}`.
2. `["", "   ", "# c", "   # c2"]` -> same as 1, no errors.
3. `["{oops"]` -> errors `[(1, "bad_json")]`.
4. `['[1, 2]', '3', 42]` (42 is an int element) -> `[(1,"bad_json"), (2,"bad_json"), (3,"bad_json")]`.
5. `['{"type":"end"}', '{"t":"1","type":"end"}', '{"t":true,"type":"end"}', '{"t":-1,"type":"end"}', '{"t":NaN,"type":"end"}']` -> all five `bad_t`, `end` None.
6. `['{"t":1,"type":"foo"}', '{"t":1}', '{"t":1,"type":5}']` -> three `bad_type`.
7. `[V(2,true), V(1,false), V(2,false)]` -> `[(2,"out_of_order")]`; one turn, `user_end=2` (equal t accepted).
8. `[E(5), V(6,true), E(7), '{"t":8,"type":"zzz"}', '{"t":4,"type":"vad","speaking":true}']` -> `end=5`, errors `[(2,"after_end"),(3,"after_end"),(4,"bad_type"),(5,"after_end")]`, no turns.
9. `['{"t":0,"type":"vad","speaking":"yes"}', '{"t":0,"type":"stt","text":"hi"}', '{"t":0,"type":"stt","text":5,"final":true}', '{"t":0,"type":"agent_audio","playing":1}', '{"t":0,"type":"tool","phase":"start"}', '{"t":0,"type":"tool","name":"x","phase":5}', '{"t":0,"type":"tool","name":"","phase":"start"}']` -> seven `bad_field`.
10. Line numbering counts skipped lines: `["", "# x", "{bad", V(0,true)]` -> `[(3,"bad_json")]`, one turn.
11. Rejected line does not advance clock: `[V(0,true), '{"t":5,"type":"vad","speaking":"x"}', V(3,false), E(10)]` -> `[(2,"bad_field")]`; turn `user_end=3`, `reply_at=6.0` (no stt -> max_wait).

### Config (B10, B2)
12. `C(0,{"foo":1})`, `C(0,{"min_silence":-1})`, `C(0,{"max_wait":"2"})`, `C(0,{"min_silence":true})`, `C(0,{"interrupt_min":0})`, `C(0,{"slow_silence":0.4})` (< min 0.5) -> six `bad_config`.
13. `C(0,{})` -> no error, no effect.
14. `[C(0,{"min_silence":0.2}), V(0,true), S(0.5,"Hi.",true), V(1.0,false), E(5)]` -> `reply_at=1.2`.
15. Atomic: `[C(0,{"min_silence":0.2,"bogus":1}), V(0,true), S(0.5,"Hi.",true), V(1.0,false), E(5)]` -> `[(1,"bad_config")]`, `reply_at=1.5`.
16. Config mid-wait with floor: `[V(0,true), S(0.5,"Hi.",true), V(1.0,false), C(1.2,{"min_silence":0.1}), E(2)]` -> `reply_at=1.2`.
17. Function args: `replay([V(0,true), S(0.5,"Hi.",true), V(1,false), E(5)], min_silence=0.25)` -> `reply_at=1.25`.

### Reply decision (B12-B14, B22)
18. Basic: `[V(0,true), S(1.0,"What time is it?",true), V(1.2,false), A(2.112,true), E(5)]` -> turn `{n:1, text:"What time is it?", user_end:1.2, reply_at:1.7, first_audio:2.112, latency:0.912}`.
19. Unfinished final: `[V(0,true), S(1,"I want to",true), V(2.0,false), E(10)]` -> `reply_at=3.2`, text `"I want to"`.
20. Partial only: `[V(0,true), S(1,"what",false), V(2.0,false), E(10)]` -> `reply_at=5.0`, text `"what"`.
21. Final arrives early while on max_wait: `[V(0,true), S(1.5,"hello",false), V(2.0,false), S(2.3,"Hello.",true), E(10)]` -> `reply_at=2.5`, text `"Hello."`.
22. Final arrives after min would have passed: same but final at `3.0` -> `reply_at=3.0`.
23. Final after max_wait: `[V(0,true), S(1,"what",false), V(2.0,false), S(5.5,"What now?",true), E(10)]` -> `reply_at=5.0`, text `"what"`, no errors.
24. No stt: `[V(0,true), V(1,false), E(10)]` -> text `""`, `reply_at=4.0`.
25. Resume before deadline: `[V(0,true), S(0.5,"Hi",true), V(1.0,false), V(1.5,true), S(2.0,"there.",true), V(2.5,false), E(10)]` -> one turn, text `"Hi there."`, `user_end=2.5`, `reply_at=3.0`.
26. Resume exactly at deadline: `[V(0,true), S(0.5,"Hi.",true), V(1.0,false), V(1.5,true), V(2.0,false), E(2.0)]` -> turn 1 `reply_at=1.5`; turn 2 `{n:2, text:"", user_end:2.0, reply_at:None}`.
27. End while speaking: `[V(0,true), E(1)]` -> turn `{user_end:None, reply_at:None, latency:None}`, `end=1`.
28. No event reaches the deadline, no end: `[V(0,true), S(0.5,"Hi.",true), V(1.0,false)]` -> `reply_at=None`, `end=None`.
29. Final then newer partial: `[V(0,true), S(0.5,"Hi.",true), S(0.8,"what",false), V(1.0,false), E(10)]` -> `reply_at=4.0`, text `"Hi. what"`.
30. Punctuation edge: final `"Done.  "` and `"wait..."` -> `reply_at = user_end + 0.5`; final `""` -> `user_end + 1.2`, text `""`.
31. stt before any speech ignored: `[S(0,"hello.",true), V(1,true), V(2,false), E(10)]` -> text `""`, `reply_at=5.0`, no errors.
32. Repeated vad ignored: `[V(0,true), V(0.5,true), S(0.6,"Hi.",true), V(1,false), V(1.2,false), E(5)]` -> one turn, `user_end=1`, `reply_at=1.5`, no errors.
33. Integer times: `[V(0,true), S(1,"Yes!",true), V(2,false), A(3,true), E(4)]` -> `user_end=2` (int), `reply_at=2.5`, `first_audio=3`, `latency=1`.

### Agent audio (B8, B22)
34. Duplicate playing: `... reply 1.5, A(2,true), A(2.5,true), A(3,false), A(3.5,true), E(5)` (turn as in 32) -> `first_audio=2`, `latency=1.0`.
35. Audio before reply has no owner and sets nothing: `[A(0,true), A(0.5,false), V(1,true), S(1.2,"Hi.",true), V(1.5,false), E(5)]` -> `first_audio=None`, `reply_at=2.0`.

### Tools (B9, B17, B19)
36. `[V(0,true), S(1,"Hi.",true), V(1.2,false), T(1.8,"search","start"), T(2.05,"search","end"), A(2.112,true), E(5)]` -> `tools=["search"]`, `tool_time=0.25`, `latency=0.912`.
37. Same name twice: start 2/end 2.5, start 3/end 3.25 -> `tools=["a","a"]`, `tool_time=0.75`.
38. `stray_tool`: `T(0,"x","end")` on an empty log -> `[(1,"stray_tool")]`; `[V(0,true), T(0.5,"x","start")]` -> `[(2,"stray_tool")]`.
39. `bad_tool`: after a reply, `T(t,"x","middle")` -> `bad_tool`; `T(2,"x","start"), T(2.1,"x","start")` -> second is `bad_tool`, `tools=["x"]`.
40. Unfinished tool clamped: reply at 1.5, `T(2.0,"x","start")`, `E(3.5)` -> `tool_time=1.5`. Without `E`, last line `A(3.0,true)` -> `tool_time=1.0`.
41. Tool spanning the next turn stays with its start turn: turn 1 replied 1.5, `T(2,"x","start")`, turn 2 `V(3,true)...V(4,false)`, `T(4.2,"x","end")` -> turn 1 `tool_time=2.2`, turn 2 `tool_time=0.0`, `tools=[]`.
42. Stray/bad tool lines advance the clock: `[V(0,true), S(0.5,"Hi.",true), V(1.0,false), T(1.6,"x","end"), V(1.55,true)]` -> `[(4,"stray_tool"),(5,"out_of_order")]`, `reply_at=1.5`.

### Interrupts (B15, B16, B23)
Base B = `[V(0,true), S(1,"Tell me a story.",true), V(1.2,false), A(2.0,true)]` (reply 1.7, first_audio 2.0).
43. Long overlap: B + `[V(2.5,true), V(3.0,false), E(10)]` -> interrupts `[{"at":2.8,"turn":1}]`, turn 1 `interrupted=True`; turn 2 `user_end=3.0`, `reply_at=6.0`.
44. Short overlap: B + `[V(2.5,true), V(2.7,false), E(10)]` -> no interrupts.
45. Backchannel: B + `[V(2.5,true), S(2.6,"Yeah!",true), V(2.7,false), E(10)]` -> none; also `"Ok, ok."` -> none.
46. Real words: B + `[V(2.5,true), S(2.6,"wait stop",true), V(2.7,false), E(10)]` -> `[{"at":2.6,"turn":1}]`.
47. Partial real words do not count: B + `[V(2.5,true), S(2.6,"wait",false), V(2.7,false), E(10)]` -> none.
48. One per episode: B + `[V(2.5,true), S(2.6,"stop",true), V(3.0,false), E(10)]` -> exactly one, `at=2.6`.
49. New episode can interrupt again: 48 + `A(3.2,false), A(3.5,true), V(4,true), V(4.5,false)` (before E) -> two interrupts (`2.6`, `4.3`), both `turn` 1.
50. Agent starts while user speaks: `[V(0,true), S(1,"Hi.",true), V(1.2,false), V(3.0,true), A(3.1,true), V(3.5,false), E(10)]` -> turn 1 `first_audio=3.1`, `latency=1.9`; interrupt `{"at":3.4,"turn":1}`.
51. Audio stops before threshold: B + `[V(2.5,true), A(2.7,false), V(3.0,false), E(10)]` -> none.
52. Greeting interrupt: `[A(0,true), V(0.1,true), V(0.6,false), E(5)]` -> `[{"at":0.4,"turn":None}]`; turn 1 `interrupted=False`.
53. Config `interrupt_min`: `[C(0,{"interrupt_min":1.0})]` + B + `[V(2.5,true), V(3.0,false), E(10)]` -> none.

### report (B24-B27)
54. Full example log (line 3 is the bad line):
```
1  V(0.0,true)
2  S(1.0,"What time is it?",true)
3  {oops
4  V(1.2,false)
5  T(1.8,"clock","start")
6  T(2.05,"clock","end")
7  A(2.112,true)
8  V(2.5,true)
9  S(2.6,"ok",true)
10 A(3.0,false)
11 V(4.8,false)
12 E(7.0)
```
`replay` -> 2 turns (`reply_at` 1.7 and 6.0), interrupts `[{"at":2.8,"turn":1}]`, errors `[(3,"bad_json")]`, `end=7.0`;
`report` -> exactly the brief's example text plus one trailing `\n`.
55. Empty result: `report(replay([]))` ->
`"TURN REPORT\nturns: 0  interrupts: 0  errors: 0\n #  reply_at  latency  tools  int  text\nlatency p50: -  p90: -  max: -\n"`.
56. Row with unknowns: turn `{n:1, reply_at:None, latency:None, tool_time:0.0, interrupted:False, text:""}` -> row `" 1         -        -  0.000  no"` (rstripped).
57. Wide values: `{n:12, reply_at:15.25, latency:2.0, tool_time:12.5, interrupted:True, text:"Hi"}` -> `"12    15.250    2.000  12.500  yes  Hi"`.
58. Percentiles: ten turns with latencies 0.1..1.0 (one `None` extra turn ignored) -> `latency p50: 0.500  p90: 0.900  max: 1.000`.
59. Two latencies 0.2, 0.4 -> `latency p50: 0.200  p90: 0.400  max: 0.400`.
60. Errors section order: errors `[(2,"bad_t"),(7,"stray_tool")]` -> lines `errors:`, `  line 2: bad_t`, `  line 7: stray_tool`; no errors -> no `errors:` line.
61. Newline in text: text `"a\nb"` -> printed `a b`.

### Robustness (B18)
62. Fuzz: `replay` on 200 random strings / random JSON objects with random fields never raises and returns the four keys; `report` of each result never raises.
