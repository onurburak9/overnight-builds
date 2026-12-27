# Review of call_flow.py against SPEC.md

Scope: only `SPEC.md` and `call_flow.py` were read. No code was changed. Each finding below was
reproduced by calling `run_call` / `summary` directly. The spec's own example was checked too: a
log that matches it gives exactly the summary shown in SPEC.md.

## Contradictions (most severe first)

### 1. A large integer `t` or `conf` makes `run_call` crash (OverflowError)

Spec: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes `bad_json`,
`bad_t`, `bad_type`, `bad_field`, ..."

`_validate` calls `math.isfinite()` on `t`, and on `conf`, after checking only that it is an int or
float. When JSON holds an integer too big for a float, `math.isfinite` raises
`OverflowError: int too large to convert to float`. That error is never caught, so the whole replay
fails. The line is not recorded as `bad_t` or `bad_field`.

Inputs (`1` followed by 400 zeros):

```
{"t": 0, "type": "connect"}
{"t": 1000...000, "type": "connect"}
```

```
{"t": 0, "type": "connect"}
{"t": 1, "type": "user", "text": "hi", "conf": 1000...000}
```

Both raise `OverflowError` from `run_call`.

### 2. Silence after the `hours` prompt ends the call instead of re-prompting

Spec: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

In the `anything_else` step, the `no_input` timer goes straight to `goodbye` and a hang-up with
outcome `completed`. There is no re-prompt, and `retries` stays 0. A no-match in the same step does
re-prompt (`retry_menu`). Silence is the only case that skips the re-prompt.

Input (defaults):

```
{"t": 0, "type": "connect"}
{"t": 1, "type": "amd", "result": "human"}
{"t": 2, "type": "dtmf", "digit": "1"}
{"t": 2.1, "type": "dtmf", "digit": "2"}
{"t": 2.2, "type": "dtmf", "digit": "3"}
{"t": 2.3, "type": "dtmf", "digit": "4"}
{"t": 5, "type": "dtmf", "digit": "3"}
{"t": 30, "type": "end"}
```

Actions: `greet_verify` 1.0, `menu` 2.3, `hours` 5.0, `goodbye` 12.0, `hangup` 14.0. Outcome
`completed`, retries 0. The general rule calls for a re-prompt at 12.0.

This finding depends on reading the general silence rule as covering the `hours` prompt. The spec
gives no exception for it.

## Open questions (spec silent)

- **Do wrong-PIN re-prompts count toward `max_retries`?** Only silence and no-match use up the
  per-step budget. Two wrong spoken PINs followed by silence, with `max_retries=2`, give four
  `retry_verify` prompts before the hand-off, and `retries` reads 4. Whether a wrong PIN is a
  "no match" is not stated.
- **Is the retry budget per step or per call?** The code resets it when the step changes, for
  example verify to menu. It carries the count over when `anything_else` falls back to the menu.
- **What makes a caller human?** "If the person speaks first, they're human": the code also treats
  a DTMF key, a filler ("uh") and low-confidence speech during detection as the person speaking
  first. The speech or key that triggers the greeting is then thrown away, not used as an answer.
- **AMD timeout and an `unknown` AMD result.** Both are handled as human: `amd` is set to
  `unknown` and the agent greets.
- **Beep timeout.** If no beep comes within `beep_timeout`, the voicemail is left anyway.
- **Hang-up during the voicemail** gives outcome `voicemail_left`, `hung_up_by: caller`. A hang-up
  while waiting for the beep gives `abandoned`.
- **A failed transfer that was already to `front_desk`** (an agent request, or the hand-off after
  retries) is not tried again. "Try `front_desk` once" is read here as applying only to other
  queues.
- **Talking over prompts that are not questions.** "The caller can talk over them": speech or keys
  during `transfer_notice`, `goodbye`, `transfer_failed` and `voicemail` are ignored, and no
  interrupt is recorded. DTMF during an interruptible prompt is recorded as an interrupt.
- **Fillers.** The filler list goes beyond "uh" / "ok" (um, hmm, huh, er, mhm, ...). Fillers are
  also ignored after a prompt has finished, and they do not reset the no-input timer.
- **Low-confidence speech after a prompt has finished** counts as a no-match and re-prompts. During
  a prompt it is ignored completely. `conf` equal to `min_conf` is not treated as low.
- **Partial PINs.** One keyed digit followed by silence, or a spoken "one two three", counts as a
  wrong PIN. A full keyed PIN is submitted at `len(pin)` digits, not at a fixed 4 digits.
- **Non-ASCII digits** in speech ("²", Arabic-Indic digits) pass `isdigit()` and are tried as a PIN.
- **Spoken menu choice: the first matching word wins.** "one question about my opening hours" goes
  to billing, because "one" maps to key 1.
- **Precedence of error codes.** A malformed line after `end` is reported with its validation code,
  not `after_end`. A `before_connect` line still advances the order clock. So
  `{"t":5,"type":"user",...}` followed by `{"t":1,"type":"connect"}` reports the connect as
  `out_of_order`, and the call becomes `no_answer`. A `transfer` before connect is reported as
  `before_connect`, not `stray_transfer`.
- **Events after the call has ended** but before `end` (another hang-up, user speech) are ignored,
  with no error recorded.
- **Timeout boundaries.** An event that arrives exactly at a wait deadline still counts as in time.
- **Summary layout.** Times of 100 s or more widen the `t` column. The `errors:` block is left out
  when there are no errors.
