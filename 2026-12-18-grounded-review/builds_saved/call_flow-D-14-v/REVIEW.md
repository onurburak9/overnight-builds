# Review of call_flow.py against SPEC.md

Only SPEC.md and call_flow.py were read. I checked each finding by running `run_call` on the input
shown. The worked example in SPEC.md is reproduced exactly: connect 0, amd human 1.0, "1 2 3 4" at
2.5, a bad line 4, "billing" at 3.5, busy at 6.0 and answered at 9.0 give the summary text
character for character.

## Contradictions (most severe first)

### 1. Silence after the `hours` prompt ends the call. It should re-prompt.

SPEC.md: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

In the `anything_else` step, `on_noinput` calls `close(t, "completed")`, so the agent says
`goodbye` and hangs up. It never re-prompts. When the caller says something that doesn't match,
the same step does re-prompt (`retry_menu`), so only silence skips the rule.

Input (default parameters):
```
{"t":0,"type":"connect"}
{"t":0.5,"type":"amd","result":"human"}
{"t":1,"type":"dtmf","digit":"1"}  {"t":1.1,...,"digit":"2"}  {"t":1.2,...,"digit":"3"}  {"t":1.3,...,"digit":"4"}
{"t":2,"type":"dtmf","digit":"3"}
{"t":30,"type":"end"}
```
Result: `hours` at 2.0, `goodbye` at 9.0, hangup at 11.0, outcome `completed`, `retries` 0.
Following the spec sentence, the silence at 9.0 should get a re-prompt, and only after
`max_retries` of them a hand-off to `front_desk`.

### 2. A valid JSON line with a very large integer is recorded as `bad_json`

SPEC.md: "record bad lines as `(line_number, code)` with codes `bad_json`, `bad_t`, `bad_type`,
`bad_field`, ..."

`_number` calls `math.isfinite` on an int that is too big for a float. That raises
`OverflowError`, and `run_call` catches it as `bad_json`. The line is well-formed JSON, and the bad
part is its `t` (or `conf`). This is low severity, and it rests on what the code names mean.

Input: `{"t": 1000...0 (401 digits), "type": "connect"}` gives `(1, "bad_json")`, where you would
expect `bad_t`. Likewise `{"t":1,"type":"user","text":"x","conf":1000...0}` gives `bad_json`, where
you would expect `bad_field`.

## Open questions (spec silent)

- **Wrong PINs and `max_retries`.** The spec says "three wrong PINs end the call" and also "after
  `max_retries` re-prompts, hand off". It doesn't say whether a wrong PIN counts as a "no match"
  re-prompt. In the code they are counted apart, so the verify step can re-prompt more than
  `max_retries` times. For example, "1111" at 1, "2222" at 2, then silence gives four
  `retry_verify` prompts before the hand-off, with max_retries=2.
- **Failed transfer to `front_desk` itself.** The spec says "If a transfer fails, try `front_desk`
  once before giving up." The code skips that retry when the first queue was already `front_desk`
  (the agent choice, or a hand-off after retries). It goes straight to `transfer_failed`.
- **What counts as a failure.** The spec doesn't say whether busy and no_answer count, whether the
  `front_desk` retry gets a new `transfer_notice` (the code sends none), or whether no status
  within `transfer_timeout` means no_answer (the code says it does).
- **AMD timeout or `unknown`.** The code treats both as human and sets `amd: "unknown"`.
- **What ends AMD detection.** A key press ends it as human, and so do filler or low-confidence
  speech. The speech that does this is not used as an answer.
- **Machine with no beep.** If the beep never comes, the code leaves the voicemail at
  `beep_timeout`, timed from the AMD result. With `leave_voicemail` off, it hangs up at once and no
  `vm` step is recorded.
- **Ignored input.** Filler and low-confidence speech are ignored everywhere, after a prompt too,
  and never count as an answer. A confidence exactly equal to `min_conf` is accepted.
- **Which prompts can be interrupted.** Only the question prompts can, at most once each. Key
  presses count as interrupts. Input during `transfer_notice`, `goodbye`, `transfer_failed` and
  `voicemail` is ignored.
- **PIN rules.** The code checks against `len(pin)` digits, `#` submits early and `*` clears. A
  partial keyed PIN followed by silence counts as a wrong PIN. The no-input timer runs from the
  last key. Spoken digit words include "oh" and "o", so "oh" alone, or "no one", counts as a wrong
  PIN.
- **Menu synonyms and multi-item speech.** "close my account" maps to `hours`. When speech names
  more than one item, the first word that matches wins.
- **The `anything_else` step.** The words for yes and no are the code's choice. A "no match" moves
  back to the `menu` step and starts the retry count at 1.
- **Hang-ups.** A hang-up during `goodbye` or `transfer_failed` keeps the outcome already decided.
  Any other hang-up, during a voicemail or during detection too, is `abandoned`.
- **Endings.** `no_answer` is used only when there was no connect. A log with no `end` uses its
  last line's time. Timers due exactly at `end` fire. An unfinished call is `incomplete`.
- **Error precedence and scope.**
  - A malformed line after `end` is reported as `bad_json`, not `after_end`.
  - `end` before `connect` is not `before_connect`.
  - Events after the call has finished are ignored silently, except transfers, which become
    `stray_transfer`.
  - Negative `t` is `bad_t`, and an equal `t` is in order.
  - The code accepts mixed-case or padded `result` and `status`, and also integer digits and
    `*`/`#`.
- **Bad parameters.** Non-numeric parameters (for example `max_retries="x"`) raise an error. The
  "never crash" sentence is about logs.
- **Summary details.** No `-> queue` is shown unless the call was transferred. A missing `amd`
  shows as `-`. A hangup row has an empty detail.
