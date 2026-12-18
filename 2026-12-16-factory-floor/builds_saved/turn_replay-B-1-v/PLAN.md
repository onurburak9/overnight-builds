# PLAN: turn_replay

Source: `SPEC.md` (a product brief). The brief carries **no clause ids**, so this plan assigns
ids `C1`..`C24` in reading order; all later sections cite them. Downstream agents should use
these ids.

---

## 1. Clauses

| id | restatement |
|----|-------------|
| C1 | Module `turn_replay.py`, Python 3, standard library only. |
| C2 | `replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3) -> dict`. |
| C3 | `report(result: dict) -> str`. |
| C4 | `lines` is the JSON Lines log as a list of strings. |
| C5 | Every event has a time `t` (seconds) and a `type`. |
| C6 | `vad` event carries `speaking: bool`. |
| C7 | `stt` event carries `text` and `final: bool`. |
| C8 | `agent_audio` event carries `playing: bool`. |
| C9 | `tool` event carries `name` and `phase` (`"start"` / `"end"`). |
| C10 | `config` event may override any of the four settings. |
| C11 | `end` event marks the end of the log. |
| C12 | After the user stops speaking, reply after `min_silence` if the last final transcript ends in `.`, `?` or `!`. |
| C13 | Otherwise (final transcript not finished-looking) reply after the longer `slow_silence`. |
| C14 | If only a partial transcript is available, wait up to `max_wait`. |
| C15 | User talking over the agent for at least `interrupt_min` counts an interrupt. |
| C16 | User saying something real over the agent (not a backchannel like "yeah"/"ok") counts an interrupt. |
| C17 | Track tool time per turn. |
| C18 | Never crash on messy logs. |
| C19 | Bad lines recorded as `(line_number, code)`; codes: `bad_json`, `bad_t`, `bad_type`, `bad_field`, `out_of_order`, `after_end`, `bad_config`, `stray_tool`, `bad_tool`. |
| C20 | Skip blank lines and `#` comment lines. |
| C21 | `replay` returns `{"turns": [...], "interrupts": [...], "errors": [...], "end": t or None}`. |
| C22 | Turn dict keys: `n`, `text`, `reply_at`, `user_end`, `first_audio`, `latency` (= `first_audio - user_end`), `tools`, `tool_time`, `interrupted`. |
| C23 | Interrupt dict: `{"at": t, "turn": n}`. |
| C24 | `report` output must match the shown layout exactly. |

---

## 2. Design

### 2.1 Data structures

- `Settings`: plain dict `{min_silence, slow_silence, max_wait, interrupt_min}`, seeded from
  the arguments, replaced atomically by a valid `config` event.
- `Turn` (internal, converted to the C22 dict at the end):
  `n, finals: list[str], partial: str|None, last_stt_final: bool, user_end, silence_start,
  final_known_at, reply_at, first_audio, tools: list[str], tool_time, interrupted,
  barge: Barge|None`.
- `Barge` (one per user turn whose speech began during agent playback):
  `onset, target (turn n or None), interrupt_done: bool`.
- Machine state: `user_speaking: bool`, `agent_playing: bool`, `playing_target: int|None`,
  `open_turn: Turn|None` (a turn that has not yet reached `reply_at`), `turns: list[Turn]`,
  `open_tools: dict[name -> (start_t, turn_n, line_no)]`, `last_t: float|None`,
  `end_t: float|None`, `errors: list[(int,str)]`, `interrupts: list[dict]`.

### 2.2 Per-line pipeline (order of checks; first failure wins, one code per line)

Line numbers are 1-based indexes into `lines`, counting blank and comment lines.

1. Normalise input: `None` -> `[]`; a `str` -> `str.splitlines()`; any other iterable -> list.
   A non-`str` element -> `bad_json`.
2. `s = line.strip()`; if `s == ""` or `s.startswith("#")` -> skip silently (C20). (Also after `end`.)
3. If a valid `end` was already accepted -> `after_end` (C19, C11). Checked before parsing.
4. `json.loads(s)` fails, or result is not a dict -> `bad_json`.
5. `t` missing, not `int`/`float`, a `bool`, not finite, or `< 0` -> `bad_t`.
6. `type` missing, not a str, or not one of `vad, stt, agent_audio, tool, config, end` -> `bad_type`.
7. Field validation (C6–C10):
   - `vad`: `speaking` must be a `bool` -> else `bad_field`.
   - `stt`: `text` must be `str` and `final` must be `bool` -> else `bad_field`.
   - `agent_audio`: `playing` must be `bool` -> else `bad_field`.
   - `tool`: `name` non-empty `str`, `phase` in `{"start","end"}` -> else `bad_field`.
   - `config`: every key other than `t`,`type` must be one of the four settings; every value an
     `int`/`float`, not `bool`, finite, `> 0`; after merging with current settings
     `min_silence <= slow_silence` must hold -> else `bad_config` (whole event rejected).
   - `end`: no fields.
   - Extra unknown keys on non-config events are ignored.
8. `t < last_t` -> `out_of_order` (equal `t` is fine, processed in file order).
9. Semantic tool checks (see 2.5) -> `stray_tool` / `bad_tool`.
10. Accept: set `last_t = t`, then process (2.3).

A rejected line changes no state (does not advance `last_t`).

### 2.3 Event processing (accepted event at time `t`)

Before applying the event: **fire due timers** — every pending timer with deadline `<= t`, in
deadline order (ties: reply timer before interrupt timer), each firing *at its deadline*.

Then apply the event, then **re-evaluate timers**: recompute deadlines with the current
settings; any deadline now `<= t` fires immediately *at time `t`*.

Timers:
- **Reply timer** (exists when `open_turn` is set, user not speaking, `silence_start` set):
  - "final mode" iff the joined final text is non-empty and the latest stt event of the turn
    was final. Then `thr = min_silence` if the joined final text (rstripped) ends with `.`,`?`
    or `!` (C12) else `slow_silence` (C13); deadline = `max(silence_start + thr,
    final_known_at)` where `final_known_at` is when the deciding final arrived.
  - otherwise ("partial mode": newest stt is a partial, or no usable stt at all) deadline =
    `silence_start + max_wait` (C14).
  - Firing: `reply_at = time`, `user_end = silence_start`, turn closes (`open_turn = None`).
- **Interrupt timer** (exists when `open_turn.barge` is set, `not interrupt_done`, user speaking,
  agent playing): deadline = `barge.onset + interrupt_min`. Firing: record interrupt (2.4).

Event effects:
- `vad speaking=true` while not speaking: `user_speaking = True`. If no `open_turn`, open a new
  turn `n = len(turns)+1`. If `open_turn` was silent, it resumes (cancel reply timer,
  `silence_start = None`). If `agent_playing`, start a `Barge(onset=t, target=playing_target)`
  on the open turn. Repeated `true` while speaking: no-op.
- `vad speaking=false` while speaking: `user_speaking = False`; `silence_start = t` on the open
  turn; any barge's interrupt timer is cancelled. Repeated `false`: no-op.
- `stt`: if no `open_turn` -> ignored (no error). Final: append `text.strip()` to `finals` if
  non-empty, clear `partial`, `last_stt_final = True`, `final_known_at = t`. If the turn has a
  barge without an interrupt yet and the final is real speech (2.4) -> interrupt at `t`.
  Partial: `partial = text.strip()`, `last_stt_final = False`.
- `agent_audio playing=true` while not playing: `agent_playing = True`; `playing_target` =
  latest turn with `reply_at` set (or `None`); if that turn has `first_audio is None` and
  `t >= reply_at`, set `first_audio = t`. Repeated `true`: no-op.
- `agent_audio playing=false` while playing: `agent_playing = False`. Repeated `false`: no-op.
- `tool`: see 2.5.
- `config`: replace settings.
- `end`: `end_t = t`.

After the last line: effective end = `end_t` if present, else `last_t` (or nothing if no event
was accepted). Fire timers with deadline `<= effective end`. Then add unclosed tools as
`stray_tool` errors at their start line. Sort errors by line number.

### 2.4 Interrupts

- Real speech: normalise text — lowercase, `-` -> space, drop every char that is not
  alphanumeric, space or `'`, collapse whitespace, strip. Empty -> not real. Real iff the
  normalised text is not in `BACKCHANNEL = {"yeah", "yep", "yes", "ok", "okay", "mhm",
  "mm hmm", "uh huh", "right", "sure"}`.
- Recording: append `{"at": time, "turn": barge.target}`; set `barge.interrupt_done = True`; if
  target is not `None`, set that turn's `interrupted = True`. At most one interrupt per barge.

### 2.5 Tools

- `start`: if no turn exists at all -> `stray_tool`. If the same name is already open ->
  `bad_tool` (second start ignored). Else open it against the latest turn (`turns[-1]`) and
  append the name to that turn's `tools`.
- `end`: if the name is not open -> `stray_tool`. Else close: add `t - start_t` to the start's
  turn `tool_time`.
- Unclosed at end of input: `stray_tool` at the start's line; contributes 0 to `tool_time`;
  name stays in `tools`. Parallel tools add independently.

### 2.6 Output

- Turn dict (C22): `n` int, `text` = `" ".join(finals)` plus `" " + partial` if the newest stt
  is a partial (no leading space when finals empty), `reply_at`, `user_end`, `first_audio`,
  `latency` (`None` unless `first_audio` set), `tools` list of names, `tool_time` float,
  `interrupted` bool. All floats rounded with `round(x, 6)`; `t` values stored as float.
- `user_end` is `None` while the user never stopped; it is the start of the last silence.
- `errors`: list of `(line, code)` tuples. `end`: float or `None`.

### 2.7 report

```
TURN REPORT
turns: {T}  interrupts: {I}  errors: {E}
 #  reply_at  latency  tools  int  text
{n:>2}  {reply_at:>8}  {latency:>7}  {tool_time:>5}  {int:<3}  {text}     (one per turn)
latency p50: {p50}  p90: {p90}  max: {max}
errors:                                        (only if E > 0)
  line {line}: {code}                          (one per error)
```
Numbers formatted `"%.3f"`; `None` -> `-`; int column `yes`/`no`. Percentiles are
nearest-rank over non-`None` latencies: `L[ceil(p/100 * len(L)) - 1]` of sorted `L`; no
latencies -> `-` for all three. Every line `rstrip()`ed; lines joined with `\n` plus a final
`\n`. `report` returns the string; it does not print.

---

## 3. Ambiguities and decisions

| # | ambiguity | decision | clause |
|---|-----------|----------|--------|
| A1 | Brief has no clause ids. | Assigned C1–C24 here. | all |
| A2 | Line numbering. | 1-based over all elements, blank/comment lines counted. | C19, C20 |
| A3 | `lines` not a list / contains non-strings. | `None`->empty, `str`->splitlines, non-str element -> `bad_json`. | C4, C18 |
| A4 | Valid `t`. | int/float, not bool, finite, `>= 0`; else `bad_t`. | C5, C19 |
| A5 | Several problems on one line. | One code per line, order of 2.2 (`after_end` > `bad_json` > `bad_t` > `bad_type` > `bad_field`/`bad_config` > `out_of_order` > tool codes). | C19 |
| A6 | Equal timestamps. | Allowed; only strictly decreasing is `out_of_order`. | C19 |
| A7 | Do rejected lines move the clock? | No. | C19 |
| A8 | Anything after `end`. | Every non-blank, non-comment line -> `after_end`, including a second `end` and invalid JSON. | C11 |
| A9 | `bad_field` vs `bad_tool` vs `stray_tool`. | Missing/mistyped/invalid `name`/`phase` -> `bad_field`; duplicate start of an open name -> `bad_tool`; end with no open start, start before any turn, or start never closed -> `stray_tool`. | C9, C19 |
| A10 | Config validation. | Unknown key, non-number, bool, non-finite, `<= 0`, or merged `min_silence > slow_silence` -> `bad_config`, whole event ignored. Empty config valid no-op. Missing `t` still `bad_t`. | C10 |
| A11 | When does config take effect? | From its time on, including on pending timers (deadlines recomputed; if already past, fire at the config's `t`). Timers due at or before the config's `t` fire first with old settings. | C10 |
| A12 | Invalid arguments to `replay`. | Not log data; may raise `ValueError` (only logs must never crash). | C2, C18 |
| A13 | What opens a turn? | `vad speaking=true` with no open turn. A pause (vad false then true) before `reply_at` continues the same turn. | C12–C14 |
| A14 | Which transcript decides? | The turn's joined finals. If the newest stt is a partial, or there is no non-empty final, use partial mode (`max_wait`). A turn with no stt at all also waits `max_wait`. | C12–C14 |
| A15 | Final arrives during the silence. | Deadline = `max(silence_start + thr, final arrival)`. | C12–C14 |
| A16 | Is `max_wait` a cap on final mode? | No; it applies only in partial mode. | C14 |
| A17 | Timer vs event at the same instant. | Timers with deadline `<= t` fire before the event. So vad true exactly at the deadline starts a new turn; overlap exactly equal to `interrupt_min` counts. | C12, C15 |
| A18 | stt with no open turn (late final after reply, stray text). | Ignored, no error. | C7 |
| A19 | `turn.text`. | Stripped finals joined with single spaces, plus a trailing newer partial; partial-only turn shows the partial; none -> `""`. | C22 |
| A20 | Punctuation test. | On the joined final text, rstripped; `...` counts as finished. | C12 |
| A21 | `user_end`. | Start of the silence that led to the reply (last vad false of the turn); `None` if user never stopped. | C22 |
| A22 | `first_audio`. | First false->true `agent_audio` at `t >= reply_at` while the turn is the latest turn with a `reply_at`. Audio already playing at `reply_at` does not count. | C22 |
| A23 | Log ends without decision. | Effective end = `end.t` or, with no `end`, the last accepted `t`; timers beyond it never fire -> `reply_at None`. Nothing is extrapolated. | C11, C21 |
| A24 | What is an interrupt? | User speech onset while agent plays (a barge). Interrupt when (a) user still speaking and agent still playing at `onset + interrupt_min`, at that time; or (b) a final stt with real speech arrives in the barge turn before its `reply_at`, at the stt's `t`. At most one per barge. Agent starting to play over an already-speaking user is not a barge. | C15, C16 |
| A25 | Backchannel list. | Fixed set in 2.4 after normalisation; whole-utterance match per final segment. | C16 |
| A26 | `"turn"` in an interrupt. | The turn whose reply was playing (`playing_target`); `None` if the agent was playing with no replied turn (e.g. greeting). That turn gets `interrupted = True`. A barge still opens its own new turn. | C23, C22 |
| A27 | `tools` field. | List of tool names in start order (duplicates kept); `tool_time` = sum of matched durations (parallel tools add). | C17, C22 |
| A28 | Which turn owns a tool? | Latest turn existing at the start event; duration credited to that turn even if it ends later. | C17 |
| A29 | Unclosed tool. | `stray_tool` at its start line, 0 time, name kept. | C17, C19 |
| A30 | Float noise. | Computed values `round(x, 6)`. | C22 |
| A31 | Report: errors section with no errors; trailing whitespace; percentiles; return vs print. | Omit `errors:` block when none; rstrip lines; final `\n`; nearest-rank; return the string. Text and tool_time columns may overflow their width. | C24 |
| A32 | Order of `errors`. | Sorted by line number. | C21 |

---

## 4. Tests

Shorthand (each is one JSON line, keys exactly as shown):
`V(t,b)` = `{"t":t,"type":"vad","speaking":b}`; `S(t,x,f)` = `{"t":t,"type":"stt","text":x,"final":f}`;
`A(t,b)` = `{"t":t,"type":"agent_audio","playing":b}`; `T(t,n,p)` = `{"t":t,"type":"tool","name":n,"phase":p}`;
`C(t,{...})` = `{"t":t,"type":"config",...}`; `E(t)` = `{"t":t,"type":"end"}`.
Default settings unless stated. "turn1 = {...}" lists the keys checked; omitted keys have the
obvious default (`tools []`, `tool_time 0.0`, `interrupted False`, `first_audio/latency None`).
`R(...)` = result of `replay([...])`.

Base sequence `B1` = `V(0,T) S(0.8,"What time is it?",T) V(1.0,F) A(1.9,T)`.

### Turn timing (C12–C14, C22)
1. `B1 + E(3)` -> one turn `{n:1, text:"What time is it?", user_end:1.0, reply_at:1.5, first_audio:1.9, latency:0.9}`, `end:3.0`, no errors/interrupts.
2. `V(0,T) S(0.8,"I want to",T) V(1.0,F) E(5)` -> `reply_at 2.2`, `latency None`.
3. `V(0,T) S(0.8,"what time",F) V(1.0,F) E(5)` -> `reply_at 4.0`, `text "what time"`.
4. `V(0,T) S(0.5,"what",F) V(1.0,F) S(1.2,"What time?",T) E(5)` -> `reply_at 1.5`, `text "What time?"`.
5. `V(0,T) S(0.5,"what",F) V(1.0,F) S(2.0,"What time?",T) E(5)` -> `reply_at 2.0` (final late, fires at its arrival).
6. `V(0,T) S(0.5,"what",F) V(1.0,F) S(4.5,"What?",T) E(6)` -> `reply_at 4.0`, `text "what"` (late final ignored), no errors.
7. `V(0,T) V(1,F) E(5)` -> `reply_at 4.0`, `text ""`, `user_end 1.0`.
8. `V(0,T) S(0.4,"Hello",T) V(0.5,F) V(1.0,T) S(1.5,"there.",T) V(1.6,F) E(5)` -> one turn, `text "Hello there."`, `user_end 1.6`, `reply_at 2.1`.
9. `V(0,T) S(0.4,"Hi.",T) V(0.5,F) V(1.0,T) V(1.5,F) E(5)` -> two turns: turn1 `reply_at 1.0`; turn2 `text "" user_end 1.5 reply_at 4.5`.
10. `V(0,T) S(0.4,"Hi",T) V(0.5,F) E(1.0)` -> `reply_at None`, `user_end 0.5`, `end 1.0`.
11. `V(0,T) S(0.4,"Hi.",T) V(0.5,F) E(1.0)` -> `reply_at 1.0`.
12. `V(0,T) S(0.4,"Hi.",T) V(0.5,F)` (no end) -> `reply_at None`, `end None`.
13. `V(0,T) S(0.4,"Hi.",T) V(0.5,F) A(2.0,T)` (no end) -> `reply_at 1.0`, `first_audio 2.0`, `latency 1.5`, `end None`.
14. `V(0,T) S(0.4,"Hi.",T) E(2)` -> `user_end None`, `reply_at None`.
15. `V(0,T) S(0.3,"Hello.",T) S(0.6,"and",F) V(0.8,F) E(5)` -> `text "Hello. and"`, `reply_at 3.8`.
16. `V(0,T) S(0.3,"",T) V(0.5,F) E(5)` -> `text ""`, `reply_at 3.5`.
17. `V(1,T) V(1,F) E(9)` -> no errors, `user_end 1.0`, `reply_at 4.0` (int `t`, equal `t`).
18. `V(0,T) V(0.2,T) S(0.3,"Hi.",T) V(0.5,F) V(0.6,F) E(5)` -> repeated vad ignored: `user_end 0.5`, `reply_at 1.0`, no errors.
19. `S(0,"hello",T) E(1)` -> `turns []`, `errors []`.
20. `V(0,T) S(0.4,"Hi.",T) V(0.5,F) V(1.6,T) A(1.9,T) V(2.5,F) E(9)` -> turn1 `reply_at 1.0, first_audio 1.9, latency 1.4`; turn2 opened before audio, no barge, `interrupts []`.
21. `V(0,T) S(0.4,"Hi.",T) V(0.5,F) V(1.2,T) S(1.3,"Bye.",T) V(1.4,F) A(2.0,T) E(9)` -> turn1 `first_audio None`; turn2 `reply_at 1.9, first_audio 2.0, latency 0.6`.

### Config (C10, C2)
22. `C(0,{"min_silence":0.2})` + `B1 + E(3)` -> `reply_at 1.2`, `latency 0.9`.
23. `V(0,T) S(0.4,"I want",T) V(0.5,F) C(1.0,{"min_silence":0.2,"slow_silence":0.6}) E(5)` -> `reply_at 1.1`.
24. Same as 23 with `{"min_silence":0.2,"slow_silence":0.4}` -> `reply_at 1.0` (fires at config time).
25. `V(0,T) S(0.4,"I want",T) V(0.5,F) C(2.0,{"slow_silence":5}) E(9)` -> `reply_at 1.7` (already fired).
26. `replay(B1 + [E(3)], min_silence=0.25)` -> `reply_at 1.25`.
27. Lines `C(0,{"min_silence":-1})`, `C(0,{"foo":1})`, `C(0,{"min_silence":"a"})`, `C(0,{"min_silence":2.0})`, `C(0,{"max_wait":true})` -> errors `[(1,"bad_config"),(2,"bad_config"),(3,"bad_config"),(4,"bad_config"),(5,"bad_config")]`, settings unchanged.
28. `{"type":"config","min_silence":0.1}` -> `[(1,"bad_t")]`. `C(0,{})` -> no error.

### Errors (C18–C20)
29. `["{not json", "[1,2]", "42", "null"]` -> `[(1,"bad_json"),(2,"bad_json"),(3,"bad_json"),(4,"bad_json")]`, no exception.
30. `["", "   ", "# comment", "  # indented", "{bad"]` -> `[(5,"bad_json")]`.
31. `{"type":"end"}`, `{"t":"1","type":"end"}`, `{"t":true,"type":"end"}`, `{"t":-1,"type":"end"}`, `{"t":NaN,"type":"end"}` -> five `bad_t` at lines 1–5; `end None`.
32. `{"t":1,"type":"foo"}`, `{"t":1}`, `{"t":1,"type":5}` -> `bad_type` at 1, 2, 3.
33. `{"t":1,"type":"vad","speaking":"yes"}`, `{"t":1,"type":"stt","text":"hi"}`, `{"t":1,"type":"stt","text":5,"final":true}`, `{"t":1,"type":"agent_audio","playing":1}`, `{"t":1,"type":"tool","name":"x","phase":"begin"}`, `{"t":1,"type":"tool","name":"","phase":"start"}` -> `bad_field` at 1–6.
34. `V(1,T) V(0.5,F) E(2)` -> `[(2,"out_of_order")]`; turn1 `user_end None`, `reply_at None`.
35. `V(0,T) {"t":5,"type":"foo"} V(1,F) E(9)` -> `[(2,"bad_type")]` only (bad line does not move the clock); `reply_at 4.0`.
36. `{"t":"x","type":"foo"}` -> `bad_t`; after `V(2,T)`, `{"t":1,"type":"vad","speaking":"x"}` -> `bad_field` (not `out_of_order`).
37. `E(1) "" "{bad" V(2,T) E(3)` -> `[(3,"after_end"),(4,"after_end"),(5,"after_end")]`, `end 1.0`.
38. `[None, 123, V(0,T)]` -> `[(1,"bad_json"),(2,"bad_json")]`, one turn; and `replay("\n".join(lines_of_test_1))` equals test 1's result; lines ending in `"\n"` parse normally.
39. `replay([])` -> `{"turns":[],"interrupts":[],"errors":[],"end":None}`.

### Tools (C17, C19)
40. `B1 + T(1.1,"clock","start") T(1.35,"clock","end") E(3)` (tool lines placed after `V(1.0,F)`, before `A`) -> turn1 `tools ["clock"]`, `tool_time 0.25`.
41. `V(0,T) T(1,"x","end") E(2)` -> `[(2,"stray_tool")]`.
42. `T(0,"x","start") T(0.5,"x","end") V(1,T) E(2)` -> `[(1,"stray_tool"),(2,"stray_tool")]`, turn1 `tools []`.
43. `V(0,T) T(0.1,"a","start") T(0.2,"a","start") T(0.5,"a","end") E(1)` -> `[(3,"bad_tool")]`, `tools ["a"]`, `tool_time 0.4`.
44. `V(0,T) T(0.1,"a","start") E(1)` -> `[(2,"stray_tool")]`, `tools ["a"]`, `tool_time 0.0`.
45. `V(0,T) T(0.1,"a","start") T(0.2,"b","start") T(0.3,"a","end") T(0.5,"b","end") E(1)` -> `tools ["a","b"]`, `tool_time 0.5`.

### Interrupts (C15, C16, C23)
46. `B1 V(2.5,T) V(3.0,F) A(3.1,F) E(10)` -> `interrupts [{"at":2.8,"turn":1}]`; turn1 `interrupted True`; turn2 `{text "", user_end 3.0, reply_at 6.0, interrupted False}`.
47. `B1 V(2.5,T) S(2.6,"yeah",T) V(2.7,F) E(10)` -> `interrupts []`; turn2 `text "yeah"`, `reply_at 3.9`.
48. `B1 V(2.5,T) V(2.7,F) S(2.75,"wait stop",T) E(10)` -> `interrupts [{"at":2.75,"turn":1}]`; turn2 `reply_at 3.9`.
49. `replay(B1 + [V(2.5,T), V(2.75,F), E(10)], interrupt_min=0.25)` -> `interrupts [{"at":2.75,"turn":1}]` (exact boundary counts).
50. `B1 V(2.5,T) A(2.6,F) V(2.9,F) E(10)` -> `interrupts []` (agent stopped first).
51. `B1 V(2.5,T) S(2.6,"Ok!",T) V(2.7,F) E(10)` -> `interrupts []`; same with `"OK, sure"` -> `[{"at":2.6,"turn":1}]`.
52. `A(0,T) V(1.0,T) V(1.5,F) A(2.0,F) E(10)` -> `interrupts [{"at":1.3,"turn":None}]`; turn1 `reply_at 4.5`, `first_audio None`.
53. `B1 V(2.5,T) S(2.6,"stop now",T) V(3.0,F) E(10)` -> exactly one interrupt `{"at":2.6,"turn":1}` (the 2.8 timer does not add a second).

### report (C24)
54. `report` of the result
    `{"turns":[{"n":1,"text":"What time is it?","reply_at":1.7,"user_end":1.2,"first_audio":2.112,"latency":0.912,"tools":["clock"],"tool_time":0.25,"interrupted":True},{"n":2,"text":"ok","reply_at":6.0,"user_end":4.8,"first_audio":None,"latency":None,"tools":[],"tool_time":0.0,"interrupted":False}],"interrupts":[{"at":2.5,"turn":1}],"errors":[(3,"bad_json")],"end":7.0}`
    == the brief's example block verbatim followed by `"\n"`.
55. `report(replay([]))` == `"TURN REPORT\nturns: 0  interrupts: 0  errors: 0\n #  reply_at  latency  tools  int  text\nlatency p50: -  p90: -  max: -\n"`.
56. Four turns with latencies 0.1, 0.2, 0.3, 0.4 -> latency line `"latency p50: 0.200  p90: 0.400  max: 0.400"`.
57. Turn `{n:1,text:"",reply_at:None,latency:None,tool_time:0.0,interrupted:False}` -> row `" 1         -        -  0.000  no"` (rstripped).
58. `report(replay(test 10 lines))` row is `" 1         -        -  0.000  no   Hi"`; no `errors:` block.
