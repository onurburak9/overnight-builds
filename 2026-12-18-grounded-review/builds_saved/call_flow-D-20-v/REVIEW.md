# Review of call_flow.py against SPEC.md

Scope: SPEC.md and call_flow.py only. No code was changed. Inputs below are JSON Lines passed
as `lines` to `run_call` with default parameters unless stated. The SPEC.md summary example was
replayed and `summary()` reproduces it exactly (same actions, 2 interrupts, `line 4: bad_json`).

## Contradictions (most severe first)

### 1. Deeply nested JSON crashes `run_call` (RecursionError)

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes
`bad_json`, ..."

`json.loads` raises `RecursionError` on deeply nested input, and the code catches only
`ValueError` (call_flow.py line 422), so the exception escapes `run_call`.

Input:
```
{"t": 0, "type": "connect"}
[[[[[[ ... (100000 "[" characters)
```
Result: `RecursionError: maximum recursion depth exceeded while decoding a JSON array`.
Expected per spec: no crash, the line recorded as `(2, "bad_json")`. The same crash happens
when the nesting sits inside an otherwise valid event, e.g. an extra field
`{"t": 1, "type": "user", "text": "hi", "x": [[[[...]]]]}`.

### 2. An integer `t` (or `conf`) too large for a float crashes `run_call` (OverflowError)

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes
`bad_json`, `bad_t`, `bad_type`, `bad_field`, ..."

`_num` calls `math.isfinite(x)` on a Python int; for an int beyond float range that raises
`OverflowError: int too large to convert to float` (call_flow.py line 88), called unguarded from
line 428 (`t`) and line 104 (`conf`).

Inputs:
```
{"t": 0, "type": "connect"}
{"t": 1000000...000 (a 1 followed by 400 zeros), "type": "amd", "result": "human"}
```
and
```
{"t": 0, "type": "connect"}
{"t": 0, "type": "user", "text": "x", "conf": 1000000...000 (400 zeros)}
```
Both raise `OverflowError`. Expected per spec: no crash, the line recorded (as `bad_t` and
`bad_field` respectively, or some listed code).

### 3. The caller cannot talk over `transfer_notice`, `goodbye` or `transfer_failed`

SPEC.md: "Prompts last `prompt_len`; the caller can talk over them, but "uh" / "ok" or
low-confidence speech shouldn't interrupt."

The sentence exempts only fillers and low-confidence speech, not any prompt. The code drops
all caller input, speech and keys, while a prompt outside `INPUT_PROMPTS` plays (line 301,
`if self.playing not in INPUT_PROMPTS ... return`), and it ignores input in the `transfer`
step entirely (line 294). No interrupt is recorded and the input has no effect.

Input (PIN by keys, then "cancel", then a correction over the transfer notice):
```
{"t": 0, "type": "connect"}
{"t": 0.5, "type": "amd", "result": "human"}
{"t": 1.0, "type": "dtmf", "digit": "1"}
{"t": 1.1, "type": "dtmf", "digit": "2"}
{"t": 1.2, "type": "dtmf", "digit": "3"}
{"t": 1.3, "type": "dtmf", "digit": "4"}
{"t": 2.0, "type": "user", "text": "cancel"}
{"t": 3.0, "type": "user", "text": "no wait, billing"}
{"t": 30, "type": "end"}
```
Result: no interrupt at 3.0 (interrupts only at 1.0 and 2.0), transfer to `retention` at 4.0.
Same for `goodbye`: after `3` (hours), "no thanks" at 5.0 starts `goodbye`; "actually billing"
at 5.5 is ignored and the agent hangs up at 7.0 with outcome `completed`.
Severity is lower than 1-2, and it rests on reading "talk over" as "interrupt" (which the
"but ... shouldn't interrupt" clause implies). What an interrupt of a closing prompt should then
do is not settled by the spec (see open questions).

## Open questions (spec silent)

- AMD timeout with no `amd` event: the code greets as a human and records `amd: "unknown"`.
  An `amd` result of `unknown` is also treated as human.
- Beep timeout with no `beep`: the code starts the voicemail anyway at the deadline.
- Whether the first utterance that proves the caller is human (speech or a key during `detect`)
  should also be used as input; the code only greets and discards it. DTMF and filler/low-
  confidence speech during `detect` also count as "speaks first".
- Whether a wrong PIN counts as a "no match" re-prompt under `max_retries`. The code keeps them
  separate: a wrong PIN plays `retry_verify` without counting a retry. Example: wrong PIN
  "9999" at 3.0 then silence gives three `retry_verify` prompts before the hand-off, with
  `retries: 2`. (Counting them would collide with "three wrong PINs" at the default
  `max_retries=2`.)
- What counts as a PIN attempt: any spoken digits count, so "I have two questions" is a wrong
  PIN ("2"); partial keys followed by silence are also checked as a (wrong) PIN; keys `#`/`*`
  act as submit/clear.
- Effect of an interrupt during a closing prompt or transfer notice, if finding 3 is accepted.
- Low-confidence speech when no prompt is playing: the code treats it as a no match
  (re-prompt, counted as a retry); filler speech in that window is ignored and the silence timer
  keeps running.
- Which speech maps to which menu choice: the word lists are the code's own. Example: "I want to
  close my account" maps to `hours` (word "close"), not `cancel`; an utterance naming two
  choices is a no match; "oh" alone is a filler even though it is also read as the digit 0.
- No-match re-prompt in the `anything_else` step uses `retry_menu`; retry counts reset on each
  new step.
- "Try `front_desk` once before giving up" when the failed transfer was already to
  `front_desk` (agent choice or retry hand-off): the code gives up at once. The fallback
  transfer is made without a new `transfer_notice`. `busy`, `no_answer`, `failed` and a
  `transfer_timeout` with no event all count as failure.
- Caller `hangup` while a closing prompt plays keeps the decided outcome (e.g.
  `verify_failed`) with `hung_up_by: "caller"`; during voicemail or a transfer wait it is
  `abandoned`.
- Log ending before the agent's hangup/transfer completes gives `incomplete`; a log with no
  `end` line ends at the last valid `t`; `no_answer` is used only when no `connect` was seen.
- Error-code details: negative `t` is `bad_t`; `conf` outside 0..1 or `null` is `bad_field`;
  DTMF `A`-`D` or an integer `digit` is `bad_field`; when a line has several problems the first
  check wins (json, t, type, field, order); any non-blank, non-comment line after `end` is
  `after_end` regardless of content; valid events after the call has ended (other than
  `transfer`) are dropped without an error.
- `summary` details beyond the example: the `errors:` heading is printed even with no errors, a
  `hangup` row shows no detail, and times of 100 s or more widen the time column.
