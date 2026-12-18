# PLAN: turn_replay

Source: `SPEC.md` (a product brief). The brief has **no clause ids**, so this plan assigns ids
`B1`..`B25` in reading order; later sections cite them. Decisions are labelled `D1`..`Dn`.

Defaults used in every example unless stated: `min_silence=0.5, slow_silence=1.2, max_wait=3.0,
interrupt_min=0.3`.

---

## 1. Clauses

| id  | restatement |
|-----|-------------|
| B1  | Deliver one module `turn_replay.py`, Python 3 standard library only. |
| B2  | `replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3) -> dict`. |
| B3  | `report(result: dict) -> str`. |
| B4  | `lines` is the log as a list of strings, one JSON Lines record each. |
| B5  | Every event has a numeric time `t` (seconds) and a `type` from {vad, stt, agent_audio, tool, config, end}. |
| B6  | `vad` carries `speaking: bool` (user voice activity on/off). |
| B7  | `stt` carries `text` and `final: bool` (final vs partial transcript). |
| B8  | `agent_audio` carries `playing: bool` (agent audio on/off). |
| B9  | `tool` carries `name` and `phase` in {"start", "end"}. |
| B10 | `config` may override any of the four settings. |
| B11 | `end` marks end of the log. |
| B12 | After the user stops speaking, reply after `min_silence` if the last final transcript looks finished (ends in `.`, `?` or `!`). |
| B13 | Reply after the longer `slow_silence` if the last final does not look finished. |
| B14 | With only a partial transcript, wait up to `max_wait`. |
| B15 | Talking over the agent for long enough (`interrupt_min`) counts an interrupt. |
| B16 | Saying something real (not just "yeah"/"ok") over the agent counts an interrupt. |
| B17 | Track tool time per turn. |
| B18 | Logs are messy: never crash. |
| B19 | Record bad lines as `(line_number, code)`, codes: `bad_json, bad_t, bad_type, bad_field, out_of_order, after_end, bad_config, stray_tool, bad_tool`. |
| B20 | Skip blank lines and `#` comment lines. |
| B21 | `replay` returns `{"turns": [...], "interrupts": [...], "errors": [...], "end": t or None}`. |
| B22 | A turn has `n, text, reply_at, user_end, first_audio, latency, tools, tool_time, interrupted`. |
| B23 | `latency = first_audio - user_end`. |
| B24 | An interrupt is `{"at": t, "turn": n}`. |
| B25 | `report` output must match the sample layout exactly. |

---

## 2. Design

### 2.1 Data structures

- `Settings`: dict with the four keys; starts from the kwargs (kwargs are trusted, not validated, D27).
- `Turn` (internal, emitted as a plain dict at the end):
  `n:int, finals:list[str], last_partial:str|None, user_end:float|None, reply_at:float|None,
  first_audio:float|None, tools:list[str], tool_time:float, interrupted:bool`, plus private
  `deadline:float|None` (pending reply time) and `speaking:bool`.
- Global state: `clock` (last accepted time, starts `None`), `ended` (bool), `end_t`,
  `user_speaking` (bool), `agent_playing` (bool), `turns` list, `cur` (latest turn or None),
  `open_tools: dict[name -> (start_t, turn)]`, `episode` (current overlap episode or None:
  `{at, turn_n, min, counted, open, eligible}`), `interrupts` list, `errors` list.

### 2.2 Per-line pipeline (order of checks)

For line number `i` (1-based index into `lines`, counting every element including blanks/comments):

1. Not a `str` -> `bad_json` (D2). Strip whitespace; empty -> skip; starts with `#` -> skip (B20).
2. `json.loads` fails, or the value is not a JSON object -> `bad_json`.
3. `t` missing, not int/float, a bool, NaN/inf, or `< 0` -> `bad_t`.
4. `type` missing, not a str, or not one of the six -> `bad_type`.
5. Required fields (D5) missing or wrong type -> `bad_field`.
6. `ended` already true -> `after_end` (any type, including a second `end`).
7. `clock is not None and t < clock` -> `out_of_order` (equal t is fine).
8. **Advance the clock**: `clock = t`, then fire due deadlines (2.3) and evaluate the episode
   threshold. Steps 9+ run on an event whose time is already accepted.
9. Type handling; semantic rejections here are `bad_config`, `stray_tool`, `bad_tool`. These events
   still advanced the clock in step 8 (D8).

Only the first failing check is recorded; one error per line at most. Errors are appended in line
order, so `errors` is sorted by line number.

### 2.3 Deadline firing

Before handling an event at time `t`: if `cur` has a pending `deadline` and `deadline <= t + 1e-9`,
set `cur.reply_at = deadline`, clear `deadline`. The turn is now **decided** (closed).

### 2.4 Event handling

- `vad speaking=true`:
  - already speaking -> no-op.
  - `cur` exists with pending deadline (user paused, not yet decided) -> same turn resumes; clear deadline.
  - otherwise start a new turn `n = len(turns)+1`.
  - set `user_speaking = True`; if `agent_playing`, open an episode (2.5).
- `vad speaking=false`: if not speaking -> no-op. Else `user_speaking=False`, `cur.user_end = t`,
  `cur.deadline = t + silence(cur)` (2.6); close any open episode at `t`.
- `stt`: if no `cur`, or `cur` is decided -> ignored (D13), except the B16 check (2.5).
  Else final -> append stripped text (if non-empty) to `finals`; partial -> `last_partial = text`.
  If a final arrives while `cur.deadline` is pending, recompute (2.6). Then the B16 check.
- `agent_audio playing=true`: `agent_playing = True`; for the most recent decided turn whose
  `first_audio` is None and `reply_at <= t`, and only if no newer turn has started, set
  `first_audio = t` (D16). If user is speaking, open an episode.
  `playing=false`: `agent_playing=False`; close episode at `t`; end episode stt-eligibility.
- `tool`: see 2.7. `config`: see D10. `end`: `ended = True; end_t = t`.

### 2.5 Interrupt episodes (B15, B16)

- Opens when user speaking and agent playing are both true; `at` = time the later one became true.
  `turn_n` = `n` of the most recent **decided** turn at that moment, else `None` (D20).
  `min` = current `interrupt_min` snapshot.
- Counts (once per episode) when either:
  (a) overlap duration `close_t - at >= min - 1e-9`, checked when the episode closes
      (vad false, audio false, or horizon), or
  (b) a final `stt` with **real** text arrives while the episode is open, or after it closed by
      vad false while the agent is still playing and before the next vad true ("eligible").
- Counting appends `{"at": at, "turn": turn_n}` and sets that turn's `interrupted = True`.
- Real text (D19): lowercase, replace every char that is not a letter/digit/space/`'` with a space,
  split; real iff at least one word is outside
  `{yeah, yes, yep, ok, okay, mhm, mm, hmm, uh, huh, um, right, sure}`. Empty text is not real.

### 2.6 Silence choice (B12-B14)

`silence(turn)`: if the turn has finals, look at the last one: ends (after rstrip) in `. ? !` ->
`min_silence`, else `slow_silence`. No finals (partial or nothing) -> `max_wait`. Result capped at
`max_wait`: `deadline = user_end + min(s, max_wait)`.
Final arriving at time `tf` while deadline pending:
`deadline = min(user_end + max_wait, max(tf, user_end + min(s_new, max_wait)))`. Settings read at
the moment of (re)computation.

### 2.7 Tools (B17)

- `start`: no `cur` -> `stray_tool`. Same name already open -> `bad_tool` (original kept).
  Else `open_tools[name] = (t, cur)`; append `name` to `cur.tools`.
- `end`: name not open -> `stray_tool`. Else add `t - start` to the start turn's `tool_time`; remove.
- Different names may overlap; each counts its own duration.

### 2.8 Finish

Horizon `H = end_t` if an `end` event was accepted, else `clock` (None if no event was accepted).
Fire deadlines `<= H` only. Close open tools at `H`. Close open episode at `H` (apply (a)).
Turns still undecided keep `reply_at = None`.
Emit turns in `n` order: `text` = `" ".join(finals)` if finals else (`last_partial` stripped or `""`);
`latency = round(first_audio - user_end, 6)` when both set else None; `reply_at`, `tool_time`
rounded to 6 decimals; `user_end`, `first_audio` raw. `interrupts` in append order (non-decreasing `at`).
`errors` as list of tuples. `"end": end_t or None`.

### 2.9 report

```
TURN REPORT
turns: {T}  interrupts: {I}  errors: {E}
 #  reply_at  latency  tools  int  text
{n:>2}  {reply_at:>8}  {latency:>7}  {tool_time:>5}  {yes|no:<3}  {text}
latency p50: {p50}  p90: {p90}  max: {max}
errors:
  line {i}: {code}
```
Numbers `f"{x:.3f}"`; `None` -> `"-"`. Each row is `rstrip`ped. Percentiles: nearest rank over
non-None latencies sorted ascending, `v[ceil(p/100*N)-1]`; none -> `-` for all three. The
`errors:` block is omitted when there are no errors. Lines joined with `\n`, no trailing newline;
`report` returns the string and prints nothing.

---

## 3. Ambiguities and decisions

| id  | clause | ambiguity | decision |
|-----|--------|-----------|----------|
| D1  | all | Brief has no clause ids. | Assign B1..B25 here. |
| D2  | B4, B18 | Non-string element in `lines`; `lines` given as one string. | Non-str element -> `bad_json`. A single `str` is split with `splitlines()`. |
| D3  | B19, B20 | Line numbering base; do skipped lines count? | 1-based index into `lines`; blanks/comments count toward numbering. Comment = first non-space char `#`. |
| D4  | B5 | Valid `t`. | int/float, not bool, finite, `>= 0`; else `bad_t`. String numbers rejected. |
| D5  | B6-B9 | Required fields and types. | vad: `speaking` bool. stt: `text` str and `final` bool (both required). agent_audio: `playing` bool. tool: `name` non-empty str, `phase` in {start,end}. end/config: none. Failures -> `bad_field` (even for tool). Extra keys ignored (except config, D10). |
| D6  | B19 | Order of checks. | bad_json, bad_t, bad_type, bad_field, after_end, out_of_order, then bad_config/stray_tool/bad_tool. One code per line. |
| D7  | B19 | Equal timestamps. | Allowed; only strictly smaller `t` is `out_of_order`, compared with the last clock-advancing event. |
| D8  | B19 | Do rejected lines move the clock? | Lines rejected at steps 1-7 do not. Events rejected as bad_config/stray_tool/bad_tool do (their time is valid evidence). |
| D9  | B11, B19 | Events after `end`. | Every later well-formed event (including another `end`) -> `after_end`; malformed ones keep their parse code. |
| D10 | B10 | Config shape and validation. | Settings are top-level keys of the event. Any key other than `t`, `type` and the four names -> `bad_config`. Values must be int/float, not bool, finite, `> 0`. After merging, `slow_silence < min_silence` -> `bad_config`. Rejection is atomic (nothing applied). Config with no setting keys is a valid no-op. |
| D11 | B10 | When does a config take effect? | From its time onward; values are read when a deadline is (re)computed or an episode opens. A pending deadline is not recomputed by a config. |
| D12 | B12-B14 | Turn boundaries / pauses. | A turn starts on vad true when no undecided turn exists. vad true while the current turn is waiting for its deadline resumes the same turn. |
| D13 | B7 | stt with no open undecided turn (before any vad, or after decision). | Ignored for text and timing (no error); still used for B16. stt never starts a turn. |
| D14 | B14 | "Only partial" vs no transcript; "up to" max_wait. | No final (partial or nothing) -> `max_wait`. A final arriving during the wait recomputes: `min(ue+max_wait, max(tf, ue+s))`. Every silence is capped at `max_wait`. |
| D15 | B12 | "Looks finished", which final, text. | Last final of the turn, rstripped, last char in `.?!`. Empty final -> not finished. `text` = non-empty stripped finals joined by one space; if none, last partial stripped; else `""`. |
| D16 | B22, B23 | Which audio is `first_audio`? | First `agent_audio playing=true` event with `t >= reply_at` before the next turn starts. Audio already playing at `reply_at` with no new event -> None. |
| D17 | B22 | Undecided turns at end. | Horizon = end event t, else last clock time; deadlines after it never fire -> `reply_at=None`, `latency=None`. Turns still speaking have `user_end=None`. |
| D18 | B15 | Measuring "talks over for long enough"; `at`. | Overlap of user speaking and agent playing; `at` = overlap start; counts if overlap `>= interrupt_min` (1e-9 tolerance). One interrupt per episode. |
| D19 | B16 | What is "real"? | Word-based backchannel set in 2.5; real if any word outside it. Only final stt counts. Window: while overlap open, or after vad false while agent still playing and before next vad true. |
| D20 | B24 | Which `turn` is interrupted? | The most recent decided turn when the overlap starts (the one the agent is answering); its `interrupted=True`. None if no decided turn (e.g. greeting). The overlapping speech itself starts a new turn as usual. |
| D21 | B17 | Tool attribution, nesting, errors. | Attributed to the turn current at `start`. Same name started twice while open -> `bad_tool`. End with no open start of that name, or any tool event before the first turn -> `stray_tool`. Unclosed tools close at the horizon. `tools` = names in start order, repeats kept. |
| D22 | B22 | Number precision. | `reply_at`, `latency`, `tool_time` rounded to 6 dp; `user_end`, `first_audio` raw event times. Comparisons use 1e-9 tolerance. |
| D23 | B25 | Column widths. | Derived from the sample: `#` 2 right, reply_at 8 right, latency 7 right, tools 5 right, int 3 left, two-space gaps; wider values just widen. Rows rstripped. |
| D24 | B25 | Percentile method; empty stats; no errors. | Nearest rank; `-` when no latencies; `errors:` block omitted when empty. |
| D25 | B3, B25 | "prints". | `report` returns the string (no trailing newline) and does not print. |
| D26 | B18 | Never crash. | All per-line work inside the pipeline; no exceptions escape `replay` for any list of lines; `report` tolerates missing keys by treating them as None/empty. |
| D27 | B2 | Invalid kwargs. | Trusted, not validated. |

---

## 4. Tests

Notation: each input line is written as JSON; `L<k>` is line k. "turn" lists only the fields that
matter; unlisted fields: `tools=[]`, `tool_time=0.0`, `interrupted=False`. Floats compared with
`pytest.approx` where noted, otherwise exact after the 6 dp rounding.

### Parsing and errors (B4, B5-B11, B18-B20)

1. `replay([])` -> `{"turns": [], "interrupts": [], "errors": [], "end": None}`.
2. `["", "   ", "# note", "   # indented"]` -> same as test 1, no errors.
3. `['{"t": 1']` -> errors `[(1, "bad_json")]`.
4. `['[1,2]', '5', 'null']` -> errors `[(1,"bad_json"), (2,"bad_json"), (3,"bad_json")]`.
5. `[None, 7]` (non-str items) -> `[(1,"bad_json"), (2,"bad_json")]`, no exception.
6. `t` cases, one per line: `{"type":"end"}`, `{"t":"1","type":"end"}`, `{"t":true,"type":"end"}`,
   `{"t":-1,"type":"end"}`, `{"t":NaN,"type":"end"}`, `{"t":Infinity,"type":"end"}` ->
   lines 1-6 all `bad_t`; `end` stays None.
7. `{"t":1}`, `{"t":1,"type":"foo"}`, `{"t":1,"type":5}` -> lines 1-3 `bad_type`.
8. Precedence: `{"type":"foo"}` -> `bad_t` (t checked before type).
9. bad_field: `{"t":1,"type":"vad"}`, `{"t":1,"type":"vad","speaking":"yes"}`,
   `{"t":1,"type":"stt","text":"hi"}`, `{"t":1,"type":"stt","text":3,"final":true}`,
   `{"t":1,"type":"agent_audio","playing":1}`, `{"t":1,"type":"tool","name":"x","phase":"mid"}`,
   `{"t":1,"type":"tool","name":"","phase":"start"}` -> lines 1-7 all `bad_field`.
10. Out of order: L1 `{"t":2,"type":"vad","speaking":true}`, L2 `{"t":1,"type":"vad","speaking":false}`,
    L3 `{"t":2,"type":"vad","speaking":false}` -> errors `[(2,"out_of_order")]`; one turn, `user_end=2`.
11. Rejected line does not move the clock: L1 t=1 vad true, L2 `{"t":9,"type":"vad"}` (bad_field),
    L3 t=2 vad false -> errors `[(2,"bad_field")]` only; `user_end=2`.
12. After end: L1 `{"t":5,"type":"end"}`, L2 `{"t":6,"type":"vad","speaking":true}`,
    L3 `{"t":7,"type":"end"}`, L4 `{"t":1,"type":"vad","speaking":true}`, L5 `{bad` ->
    errors `[(2,"after_end"),(3,"after_end"),(4,"after_end"),(5,"bad_json")]`, `end=5`, no turns.
13. Error after end with bad field: L1 end t=5, L2 `{"t":6,"type":"vad"}` -> `[(2,"bad_field")]`.
14. Valid events after bad lines still processed: L1 `{bad`, then test-15 lines -> same turn as
    test 15, errors `[(1,"bad_json")]`.

### Reply timing (B12-B14, B22, B23)

15. Finished final: `t0 vad true`, `t1.0 stt "What time is it?" final`, `t1.2 vad false`,
    `t2.112 agent_audio true`, `t3.0 end` -> turn `{n:1, text:"What time is it?", user_end:1.2,
    reply_at:1.7, first_audio:2.112, latency:0.912}`, `end=3.0`.
16. Unfinished final: `t0 vad true`, `t0.5 stt "I want to" final`, `t1.0 vad false`, `t5 end` ->
    `reply_at=2.2`.
17. Partial only: `t0 vad true`, `t0.5 stt "what time" partial`, `t1.0 vad false`, `t5 end` ->
    `reply_at=4.0`, `text="what time"`.
18. No transcript: `t0 vad true`, `t1.0 vad false`, `t5 end` -> `reply_at=4.0`, `text=""`.
19. Late final shortens: `t0 vad true`, `t1.0 vad false`, `t1.2 stt "Hi." final`, `t5 end` ->
    `reply_at=1.5`.
20. Late final after its silence elapsed: same but final at `t2.0` -> `reply_at=2.0`.
21. Late unfinished final: final `"so"` at `t1.1` -> `reply_at=2.2`.
22. `?` and `!` count: finals `"Really?"` and `"Stop!"` (separate logs, vad false at 1.0) ->
    `reply_at=1.5` each. Trailing space `"Done. "` -> 1.5. Empty final `""` -> 2.2.
23. Pause and resume in one turn: `t0 vad true`, `t0.9 stt "Hello." final`, `t1.0 vad false`,
    `t1.3 vad true`, `t1.8 stt "Bye." final`, `t2.0 vad false`, `t4 end` -> one turn,
    `text="Hello. Bye."`, `user_end=2.0`, `reply_at=2.5`.
24. Resume exactly at deadline starts new turn: `t0 vad true`, `t0.9 "Hi." final`, `t1.0 vad false`,
    `t1.5 vad true`, `t2.0 vad false`, `t6 end` -> turn1 `reply_at=1.5`; turn2 `user_end=2.0`,
    `reply_at=5.0`.
25. End before deadline: `t0 vad true`, `t1.0 vad false`, `t2.0 end` -> `reply_at=None`,
    `latency=None`, `end=2.0`.
26. No end event, horizon = last event: `t0 vad true`, `t0.5 "Hi." final`, `t1.0 vad false` ->
    `reply_at=None`, `end=None`. Adding `t1.6 agent_audio false` -> `reply_at=1.5`.
27. Still speaking at end: `t0 vad true`, `t2 end` -> turn `user_end=None, reply_at=None`.
28. Duplicate vad: `t0 true`, `t0.2 true`, `t1.0 false`, `t1.1 false`, `t5 end` -> one turn,
    `user_end=1.0`.
29. stt before any vad: `t0 stt "hello." final`, `t1 end` -> no turns, no errors.
30. Audio before reply ignored: `t0 vad true`, `t0.9 "Hi." final`, `t1.0 vad false`, `t1.2 agent_audio true`,
    `t1.3 agent_audio false`, `t1.8 agent_audio true`, `t3 end` -> `first_audio=1.8`, `latency=0.8`.
31. No audio: test-16 log -> `first_audio=None`, `latency=None`.

### Settings and config (B2, B10)

32. Kwarg: test-15 log with `replay(lines, min_silence=0.3)` -> `reply_at=1.5`.
33. Config: L1 `{"t":0,"type":"config","min_silence":0.2}` then test-15 events -> `reply_at=1.4`.
34. bad_config, each alone at L1 followed by test-15 events (expect `reply_at=1.7`, error `(1,"bad_config")`):
    `{"t":0,"type":"config","foo":1}`, `{"t":0,"type":"config","min_silence":-1}`,
    `{"t":0,"type":"config","max_wait":"3"}`, `{"t":0,"type":"config","max_wait":true}`,
    `{"t":0,"type":"config","slow_silence":0.4}` (below min 0.5),
    `{"t":0,"type":"config","min_silence":0.1,"bogus":2}` (atomic: min stays 0.5).
35. Config mid-wait not retroactive: `t0 vad true`, `t0.9 "Hi." final`, `t1.0 vad false`,
    `t1.1 config min_silence 0.1`, `t3 end` -> `reply_at=1.5`.
36. Cap at max_wait: L1 config `slow_silence 5.0`, then `t0 vad true`, `t0.5 "so" final`,
    `t1.0 vad false`, `t9 end` -> `reply_at=4.0`.
37. Rejected-but-timed event advances clock: `t0 vad true`, `t0.9 "Hi." final`, `t1.0 vad false`,
    `t2.0 {"type":"config","foo":1}` (last line) -> errors `[(4,"bad_config")]`, `reply_at=1.5`.
38. Empty config is a no-op: `{"t":0,"type":"config"}` -> no error.

### Tools (B17)

39. Tool in turn: test-15 log plus `t1.7 tool clock start`, `t1.95 tool clock end` ->
    `tools=["clock"]`, `tool_time=0.25`.
40. Stray: `t0 tool x end` -> `(1,"stray_tool")`; `t0 tool x start` before any turn ->
    `(1,"stray_tool")`; after a turn exists, `tool y end` with no start -> `stray_tool`.
41. Duplicate start: turn exists, `t1 tool x start`, `t1.5 tool x start`, `t2 tool x end` ->
    error `(…,"bad_tool")` for the second start; `tools=["x"]`, `tool_time=1.0`.
42. Unclosed tool closes at horizon: turn exists, `t2 tool x start`, `t3.5 end` -> `tool_time=1.5`.
43. Tool spanning turns: turn 1 decided, `t2 tool x start`, turn 2 starts `t3 vad true`,
    `t4 tool x end` -> turn1 `tool_time=2.0`, turn2 `tool_time=0.0`, `tools=[]`.
44. Two overlapping tools: `a` 1.0-2.0, `b` 1.5-2.5 in one turn -> `tools=["a","b"]`, `tool_time=2.0`.

### Interrupts (B15, B16, B24)

Base log P: `t0 vad true`, `t0.9 "Hi." final`, `t1.0 vad false`, `t2.0 agent_audio true` (turn1 decided at 1.5).

45. Duration: P + `t2.5 vad true`, `t2.9 vad false`, `t8 end` -> interrupts `[{"at":2.5,"turn":1}]`,
    turn1 `interrupted=True`, turn2 exists (`n=2`, `user_end=2.9`).
46. Short backchannel: P + `t2.5 vad true`, `t2.6 vad false`, `t2.7 stt "yeah" final`, `t8 end` -> no interrupts.
47. Short but real: same with `"stop please"` -> `[{"at":2.5,"turn":1}]`.
48. Backchannel phrases: `"Uh huh."`, `"ok, yeah"`, `"Okay!"` -> no interrupt; `"yeah but no"` -> interrupt.
49. Exactly interrupt_min: P + `t2.5 vad true`, `t2.8 vad false` -> interrupt (tolerance).
50. Agent stops first: P + `t2.5 vad true`, `t2.6 agent_audio false`, `t3.0 vad false` -> overlap 0.1, none.
    Then real stt at `t3.1` -> still none (agent not playing).
51. One per episode: P + `t2.5 vad true`, `t2.7 stt "wait wait" final`, `t3.0 vad false` -> exactly one interrupt.
52. Open at horizon: P + `t2.5 vad true`, `t3.0 end` -> one interrupt (closed at 3.0, 0.5 >= 0.3).
53. Greeting (no decided turn): `t0 agent_audio true`, `t0.5 vad true`, `t1.0 vad false`, `t5 end` ->
    interrupts `[{"at":0.5,"turn":None}]`; turn1 `interrupted=False`.
54. interrupt_min snapshot: L1 config `interrupt_min 1.0`, then test-45 events -> no interrupt.

### report (B3, B25)

55. Sample reproduction. Lines:
    L1 `{"t":0.0,"type":"vad","speaking":true}`
    L2 `{"t":1.0,"type":"stt","text":"What time is it?","final":true}`
    L3 `{bad`
    L4 `{"t":1.2,"type":"vad","speaking":false}`
    L5 `{"t":1.7,"type":"tool","name":"clock","phase":"start"}`
    L6 `{"t":1.95,"type":"tool","name":"clock","phase":"end"}`
    L7 `{"t":2.112,"type":"agent_audio","playing":true}`
    L8 `{"t":3.0,"type":"vad","speaking":true}`
    L9 `{"t":3.4,"type":"stt","text":"ok","final":true}`
    L10 `{"t":4.8,"type":"vad","speaking":false}`
    L11 `{"t":7.0,"type":"end"}`
    -> `report(replay(lines))` equals exactly:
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
    (Also check the replay dict: interrupts `[{"at":3.0,"turn":1}]`, turn2 `first_audio=None`.)
56. Empty: `report(replay([]))` ->
    `"TURN REPORT\nturns: 0  interrupts: 0  errors: 0\n #  reply_at  latency  tools  int  text\nlatency p50: -  p90: -  max: -"`.
57. Percentiles on a hand-built result with latencies 0.1..1.0 (10 turns) -> line
    `latency p50: 0.500  p90: 0.900  max: 1.000`; with latencies [0.3, 0.1, 0.2] ->
    `latency p50: 0.200  p90: 0.300  max: 0.300`.
58. Undecided turn row: turn with `reply_at=None, latency=None, text=""` ->
    row `" 1         -        -  0.000  no"` (rstripped).
59. Row width growth: `n=12, reply_at=123.4567` -> row starts `"12   123.457"`.

### Robustness (B18)

60. Fuzz: 500 random strings / random JSON dicts with random field types -> `replay` never raises
    and `report(replay(...))` never raises.
