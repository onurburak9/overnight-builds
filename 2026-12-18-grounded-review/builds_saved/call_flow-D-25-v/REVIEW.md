# Review of call_flow.py against SPEC.md

Sources read: SPEC.md and call_flow.py only. Findings were checked by running `run_call` on the
inputs shown. The summary example in SPEC.md was rebuilt from a matching log, and `summary()`
reproduces it exactly.

## Contradictions (most severe first)

### 1. A huge integer `t` crashes `run_call` with OverflowError

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes
`bad_json`, `bad_t`, ..."

`_is_number` calls `math.isfinite(v)` on any int. For an int too large for a float, that raises
`OverflowError: int too large to convert to float`. `_parse` does not catch it.

Input (one line, a 1 followed by 400 zeros):

```
{"t": 1000...000, "type": "connect"}
```

Result: `run_call([...])` raises OverflowError. It should record `(1, "bad_t")`.

### 2. A huge integer `conf` crashes `run_call` with OverflowError

Same sentence: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes
... `bad_field` ..."

`_check_fields` passes `conf` to the same `_is_number`, so it fails the same way.

Input:

```
{"t":0,"type":"connect"}
{"t":1,"type":"user","text":"hi","conf":1000...000}
```

Result: OverflowError. It should record `(2, "bad_field")`. A negative huge int such as
`-1000...000`, in either field, crashes the same way.

### 3. Silence after the `hours` prompt ends the call instead of re-prompting

SPEC.md: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

At the `anything_else` step, `_fail` closes the call as `completed` on silence. It plays neither a
re-prompt nor the `front_desk` hand-off. SPEC.md makes no exception for this step.

Input (defaults):

```
{"t":0,"type":"connect"}
{"t":0.5,"type":"amd","result":"human"}
{"t":3,"type":"user","text":"1234"}
{"t":6,"type":"user","text":"hours"}
{"t":30,"type":"end"}
```

Result: the actions are greet_verify, menu, hours, then `goodbye` at 13.0 and `hangup` at 15.0.
The outcome is `completed` with `retries: 0`. Under the quoted sentence, the silence at 13.0 should
have led to a re-prompt.

## Open questions (spec silent)

- **AMD timeout.** When `amd_timeout` passes with no `amd` event and no speech, the code sets
  `amd: "unknown"` and treats the callee as a human. SPEC.md does not say what happens on timeout.
- **AMD result `unknown`.** The code treats an `amd` event with result `unknown` as a human.
- **Keys pressed first.** A key press (`dtmf`) during detection counts as "the person speaks first"
  in the code.
- **No beep.** For a machine that never beeps, the code leaves the voicemail anyway once
  `beep_timeout` passes.
- **Caller hangs up during the voicemail.** A hangup during the voicemail still gives the outcome
  `voicemail_left`. A hangup before the beep gives `abandoned`.
- **Wrong PINs and the retry limit.** Wrong PINs do not count toward `max_retries`. With defaults,
  the log `1111`, `2222`, `blah` and then silence plays 4 `retry_verify` re-prompts before the
  hand-off to `front_desk`. SPEC.md does not say whether a wrong PIN counts as a "no match"
  re-prompt, or which rule wins when the two limits meet.
- **Retry count per step or per call.** `max_retries` is counted per step and resets whenever the
  step changes. A caller who answers "yes" at `anything_else` goes back to `menu` with a fresh
  count.
- **When the first transfer is already to `front_desk`.** SPEC.md says "try `front_desk` once before
  giving up". If the first transfer was already to `front_desk` (an agent request or the retry
  hand-off), the code gives up after that one failure without trying again.
- **Transfer timeout.** The code treats `transfer_timeout` passing with no `transfer` event as a
  failed transfer. A `transfer` event at exactly the timeout instant is handled after the timeout
  fires, so it is credited to the `front_desk` retry.
- **Talking over prompts that wait for no answer.** The code only lets the caller interrupt prompts
  that wait for an answer. Speech or keys during `transfer_notice`, `goodbye`, `transfer_failed` or
  `voicemail` are ignored and no interrupt is recorded. For example, "wait billing" said during
  `transfer_notice` changes nothing. SPEC.md says "the caller can talk over them" without naming
  which prompts.
- **Low-confidence speech after a prompt has finished.** The code counts it as a no-match and
  re-prompts. SPEC.md only says that such speech should not interrupt.
- **Filler words after a prompt has finished.** "uh" or "ok" after the prompt is ignored
  completely, and the silence timer keeps running. SPEC.md only says that filler should not
  interrupt.
- **Confidence exactly at the threshold.** `conf == min_conf` counts as confident.
- **What counts as a PIN or menu choice.**
  - Spoken PINs with more or fewer than 4 digits are a no-match.
  - `*` clears the keyed digits and `#` submits them.
  - Speech that names two menu options is a no-match.
  - `*` or `#` at the menu is a no-match.
  - A `pin` argument that is not 4 digits can never be verified.
- **Retry prompt after `hours`.** A no-match at `anything_else` re-prompts with `retry_menu`.
- **Order of error checks.** A line with two faults gets the code of the first check that fails,
  in this order: `bad_json`, `bad_t`, `bad_type`, `bad_field`, `after_end`, `out_of_order`,
  `dup_connect`/`before_connect`. For example, a bad field after `end` is recorded as `bad_field`.
- **Events at the same time as a timer.**
  - A `user` event at exactly a deadline is handled before that timer fires.
  - `end` and `transfer` events at exactly a deadline are handled after the timer fires.
  - A caller `hangup` at the exact end of `goodbye` is recorded as the caller's hangup.
- **Inputs that are not log lines.** A `lines` value that cannot be iterated, such as an int, or a
  parameter that cannot be converted, such as `max_retries=None`, raises an error. SPEC.md's
  never-crash rule is stated for log lines.
