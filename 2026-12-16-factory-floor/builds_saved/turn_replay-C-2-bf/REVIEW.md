# REVIEW: turn_replay.py against SPEC.md (T5)

Reviewer read only SPEC.md and turn_replay.py. Each finding has a concrete input; findings marked
"verified" were run against the module. Most severe first.

## 1. `replay` raises OverflowError on huge integer `t` or config values (P3, C1, "replay never raises") — verified

P3 and C1 accept any finite number, and `is_num` deliberately accepts huge ints
(`except OverflowError: return True`). The timer arithmetic then mixes them with floats
(`self.vad_off + sil`, `max(...) + interrupt_min`), and `int + float` overflows.

- `['{"t":0,"type":"config","max_wait":1000...0}', '{"t":1,"type":"stt","text":"hi","final":false}']`
  (1 followed by 400 zeros) -> `OverflowError: int too large to convert to float` from `replay`.
- `['{"t":0,"type":"config","interrupt_min":1000...0}', '{"t":1.5,"type":"agent_audio","playing":true}', '{"t":2,"type":"vad","speaking":true}']` -> OverflowError.
- `['{"t":1,"type":"vad","speaking":true}', '{"t":1,"type":"stt","text":"hi","final":true}', '{"t":1000...0,"type":"vad","speaking":false}']` -> OverflowError.

The spec says `replay` never raises for bad log content. Either these values are valid, and must
then be handled without raising, or they are bad and should get `bad_t` / `bad_config`. Both
readings conflict with the current code.

## 2. `report` raises on a huge integer time (O4) — verified

`['{"t":1000...0,"type":"stt","text":"hi.","final":true}']` is accepted, and R4 fires a reply at
`reply_at = 10**400`. `replay` returns normally, but `report(result)` raises OverflowError while
formatting `{reply_at:>8.3f}`. Same root cause as #1.

## 3. Float rounding in due times misses `<=` boundaries (R2, R4, T1, B1) — verified

Due times are computed with float addition, so an exactly-on-time event can miss.
`replay([vad on @0.1, vad off @0.1, stt "hi." final @0.3, end @0.3], min_silence=0.2)`: the due
time is mathematically 0.1 + 0.2 = 0.3 <= 0.3, so R4 should fire a reply at 0.3. The code computes
0.30000000000000004 > 0.3 and produces **no turn at all** (the `end` at 0.3 does not fire it
either). The spec does not say whether its arithmetic is exact or IEEE float, so this may be
acceptable, but test authors writing "natural" decimal fixtures will hit it. The same applies to
interrupt due `max(vad_on, play_start) + interrupt_min` at B1.

## 4. G2 first_audio for an R3 reply that fires in the past (G2, R4) — verified, spec ambiguous

`[agent_audio playing:true @4, stt "hello there" partial @5, tool x start @6]`:
the partial gives 2 content words, so an interrupt fires at 5 (turn None), and then R3 fires a
reply back-dated to `reply_at = 3.0`. The playback that started at 4 started "at or after
`reply_at`", but the code leaves `first_audio = None`, `latency = None`, because the turn did not
exist yet when that event was processed. The tool at 6 is then attached to turn 1, not
`stray_tool`. A literal reading of G2 ("first agent_audio ... at or after reply_at") would give
`first_audio = 4`, `latency = 4.0`, and make the tool `stray_tool` (with the interrupt's `turn`
possibly 1). The code's reading ("while this is still the latest turn" in processing order) is
defensible, but the spec does not settle this case.

Related same-time case: `agent_audio playing:true @2` then `stt "hello there." final @2` (interrupt,
then R4 reply at 2). The playback start is at `t == reply_at` but came earlier in file order. The
code gives `first_audio None`, which is likely intended ("starts a playback" while the turn is
latest), but this is the same ambiguity.

## 5. P6 against C1 order for a `config` after `end` (P6, P7, C1) — verified, spec ambiguous

`[{"t":0,"type":"end"}, {"t":1,"type":"config","foo":1}]` -> code: `(2, "after_end")`.
P6 says a line "bad for another reason gets that other error", which suggests `bad_config`.
P7/C1 put the config check after P6, which gives `after_end`. The code follows the explicit
check order. The same reasoning covers out-of-order lines after `end`, where P7 is explicit,
so `after_end` there is correct.

## 6. Turn text containing a newline breaks the report's line structure (O2, O4) — verified

`{"t":0,"type":"stt","text":"a\nb.","final":true}` gives turn text `"a\nb."`, and the report row
becomes two lines (`" 1     0.500 ... no   a"` and `"b."`). The spec only strips surrounding
whitespace (U2), so this follows the letter of O4, but it breaks "every line" in O2 and the fixed
format. The spec is silent on internal newlines. Low severity.

## 7. Integer times leak into result fields (G1, G2) — verified, minor

With integer `t` values, `reply_at`, `user_end`, `first_audio` and `latency` come back as `int`
(for example `{"reply_at": 5, "user_end": 2, "latency": 5}`), while `user_end` defaults to the
float `0.0` and `tool_time` is always float. The spec fixes the type only for `tool_time`
("float"), so this is compliant. Tests that compare `type(...)` or use `repr` could still differ.

## 8. `str.strip()` removes more than JSON whitespace (P1) — not verified, minor

`raw.strip()` also strips characters such as `\x1c`, `\x85` and `\u2028`. A line
`"\x1c{\"t\":0,\"type\":\"end\"}"` is accepted, where a stricter reading would give `bad_json`.
P1 says "stripped of surrounding whitespace" without defining whitespace, so Python's definition
is a reasonable reading.

## Checked and found consistent

- P1 blank / `#` skipping and line numbering; P2 `bad_json` for non-objects, NaN and Infinity
  rejected at P3. P3 check order (`t` before `type`, bool excluded, negative rejected).
  P4 field types and `bad_field`. P5 / P6 / P7 order, and error lines fire no timers.
- C1: first-accepted-event rule (G3-error tool lines count as accepted), no partial apply,
  check placed after P5, and a valid config allowed after a `bad_config`.
- T1: interrupt before reply at equal due times, re-evaluated after each firing, firing both
  before and after the event. T2 / E1.
- W1 word splitting. U1, U2 (an empty final clears the partial), R2 to R6, including an R3
  past-due reply at its due time, never at `t`.
- G1 to G5: tools dropped on a new turn, closed at first_audio, `stray_tool` checked before
  `bad_tool`. B0 to B6, one interrupt per playback.
- O1 to O7: row format, the 27+`...` truncation above 30 characters, and the nearest-rank
  percentile, which the code computes in exact integer arithmetic. This matches the float
  formula `ceil(K/100*n)` for K = 50 and 90 and all n <= 2000.
