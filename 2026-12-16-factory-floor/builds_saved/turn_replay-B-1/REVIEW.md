# REVIEW: turn_replay.py against SPEC.md (T5)

Reviewed clause by clause. No code was changed. Inputs below were run against the module
(`python3` with the module imported from this folder). Ordered most severe first.

## 1. `replay` raises OverflowError on huge integer `t` (violates "replay never raises") -- confirmed

P3 accepts any `int` as finite (`_is_finite_number` returns True for all ints, which matches the
spec's "finite"), but timer arithmetic then adds a float parameter to it:
`self.vad_off + silence` (R2/R3) and `max(vad_on_time, play_start) + interrupt_min` (B1).
`int + float` raises `OverflowError` when the int exceeds the float range.

Input A (reply timer):
```
{"t":0,"type":"vad","speaking":true}
{"t":1,"type":"stt","text":"hi.","final":true}
{"t":1000...0 (1 followed by 400 zeros),"type":"vad","speaking":false}
```
-> `OverflowError: int too large to convert to float` from `_reply_due`.

Input B (interrupt timer):
```
{"t":<10**400>,"type":"vad","speaking":true}
{"t":<10**400>,"type":"agent_audio","playing":true}
```
-> `OverflowError` from `_interrupt_due`.

The spec says bad content is recorded as errors and `replay` never raises. Either such `t`
should be rejected as `bad_t` (spec would need to say so), or the arithmetic must not raise.
The same applies to a `config` value that is a huge int combined with a float `t`.

## 2. `report` raises OverflowError for huge integer times -- confirmed

When all values stay ints, `replay` succeeds but `report` fails formatting with `.3f`:
```
replay(['{"t":<10**400>,"type":"stt","text":"hi.","final":true}'], min_silence=1)
```
gives a turn with `reply_at = 10**400` (int); `report(...)` raises `OverflowError` at
`f"{reply_at:>8.3f}"`. Same for `latency` / `tool_time`. The spec defines no error path for
`report` (O2), so it should return text.

## 3. Turn text containing newlines breaks the report's line structure -- confirmed, spec unclear

W1/U2 only strip surrounding whitespace; inner newlines survive into `text`. Input:
```
{"t":0,"type":"stt","text":"a\nb.","final":true}
{"t":1,"type":"end"}
```
report row becomes ` 1     0.500        -  0.000  no   a` followed by a separate line `b.`,
so the report has an extra line that is not a turn row. O4 says text_field is "the text"
(so the code is literal), but O2's fixed format implies one row per turn. Flagging as a spec gap;
the code follows the literal wording.

## 4. Floating-point due times vs. event times -- behaviour matches the literal spec, but may surprise

`vad_off + silence` is computed in floats. Input (min_silence=0.2):
```
{"t":0,"type":"vad","speaking":true}
{"t":0.1,"type":"vad","speaking":false}
{"t":0.1,"type":"stt","text":"x.","final":true}
{"t":0.3,"type":"end"}
```
Due = 0.1 + 0.2 = 0.30000000000000004 > 0.3, so no turn is produced although a human reading the
log expects one at 0.3. The spec says "due at `vad_off + silence`" with no tolerance, so this is
spec-conformant; noted only as a likely test-expectation mismatch.

## 5. Function arguments are not validated -- spec silent

C1 requires config values to be finite and `> 0`, but `replay(..., interrupt_min=0)` or negative /
non-numeric arguments are used as-is. E.g. `interrupt_min=0` with VAD on at 0 and playback start
at 5 records an interrupt at exactly the playback start (`{"at": 5, "turn": None}`); a negative
`min_silence` makes replies due before the VAD-off that caused them. Non-numeric arguments would
make `replay` raise. The spec does not say arguments are validated, so this is "might differ".

## 6. A word-less partial replaces the pending partial -- matches literal spec

U2: "The latest partial ... is the pending partial". Input:
```
{"t":0,"type":"stt","text":"hello there","final":false}
{"t":1,"type":"stt","text":" , ","final":false}
{"t":10,"type":"end"}
```
Code produces no turn (the latest partial has no words, so R3 is not due). This follows the
wording; an alternative reading (keep the last partial that had words) would give a turn at 3.0.
No change suggested; listed so the spec author can confirm.

## Clauses checked with no difference found

- P1 (stripping, blank and `#` lines, line numbering), P2 (`json.loads` defaults, non-object,
  exceptions incl. RecursionError caught), P3 (`t` missing/bool/NaN/inf/negative -> `bad_t`, `t`
  before `type`), P4 (field types, bool not 0/1, non-empty tool name, phase values), P6/P5 order
  (after_end before out_of_order; bad_field before after_end), C1 (after P5, first accepted
  event counting G3-error tools and ignored same-value events, unknown keys, no partial apply,
  config after a `bad_config` still allowed), P7 (error lines do not move time or fire timers).
- T1 (fire before and after each event, recomputed after each firing, interrupt first at equal
  due times), T2, E1.
- W1, U1, U2, R2-R6 (including R4 firing at `t` for finals and at due time for partials), G1-G5,
  B0-B6, O1.
- O2-O7: row format string, `no ` padding, 30/27 truncation, nearest-rank percentile (integer
  ceil; checked identical to `math.ceil(K/100*count)` for counts 1..2000 at K=50 and 90),
  `errors: none`, header with no turns.
