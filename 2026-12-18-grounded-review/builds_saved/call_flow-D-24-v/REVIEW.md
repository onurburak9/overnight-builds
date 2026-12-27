# Review of call_flow.py against SPEC.md

Scope: only SPEC.md and call_flow.py were read. Each finding was checked by running `run_call`
on the input given. I changed no code.

The spec's own summary example works as written. I rebuilt the log behind it (connect 0, amd human
1.0, PIN spoken at 2.5, a bad line at line 4, key 1 at 3.5, busy at 6.0, answered at 9.0), and
`summary` prints the exact block the spec shows.

## Contradictions (most severe first)

### 1. A very large integer `t` or `conf` crashes `run_call` (OverflowError)

Spec: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes `bad_json`,
`bad_t`, `bad_type`, `bad_field`, ..."

`_number()` calls `math.isfinite(v)` on a Python int. For an int too large for a float, that call
raises `OverflowError` and nothing catches it.

- Input: `['{"t": 999...9 (400 nines), "type": "connect"}']`
  - Result: `OverflowError: int too large to convert to float`
  - Expected: a recorded error such as `(1, "bad_t")`
- Input: `['{"t":0,"type":"connect"}', '{"t":0.5,"type":"user","text":"hi","conf": 999...9 (400 nines)}']`
  - Result: the same `OverflowError`, raised on the `conf` check
  - Expected: `bad_field`

A float literal such as `1e400` is handled, because it parses as `inf` and is reported as `bad_t`.
Only big integer literals crash.

### 2. Some common spellings of "uh" / "ok" still interrupt a prompt (low severity, depends on reading)

Spec: "the caller can talk over them, but "uh" / "ok" or low-confidence speech shouldn't interrupt."

The filler check compares each word against a fixed list. Common transcript spellings of the same two
fillers are not on it, so they count as barge-in.

- Input: connect 0, amd human 1, then `{"t":1.5,"type":"user","text":"uhh"}` during `greet_verify`
  (which plays from 1.0 to 3.0)
  - Result: `interrupts == [{"t": 1.5, "prompt": "greet_verify"}]`, and the line is also handled as a
    no-match re-prompt (`retry_verify` at 1.5)
- `"O.K."` gives the same result, because it splits into the words "o" and "k".
- `"ok"`, `"Okay."`, `"Uh, okay."` and `"uh huh"` are ignored, as the spec asks.

## Open questions (spec silent)

- **AMD `unknown` and AMD timeout.** Both lead to a greeting, as for a human. A timeout records
  `amd: "unknown"`.
- **What counts as the human going first.** A key press (`dtmf`), a filler or low-confidence speech
  during `detect` all count as the person speaking first.
- **No beep within `beep_timeout`.** The voicemail is left at the deadline.
- **Beep before the AMD result.** It is ignored.
- **Confidence boundary.** `conf == min_conf` counts as confident. Low-confidence speech after a
  prompt has ended is treated as a no-match.
- **Keys and interrupts.** Keys always count as barge-in.
- **Talking over other prompts.** Talking over `transfer_notice`, `goodbye`, `transfer_failed` or
  `voicemail` is not recorded as an interrupt, and the input is dropped.
- **Other fillers.** Fillers other than uh/ok (for example "mm-hmm") interrupt.
- **Fillers after a prompt.** A filler after the prompt has ended is treated as silence: it does not
  reset the no-input timer.
- **PIN entry details:**
  - A partial key entry followed by silence counts as a wrong PIN.
  - `#` submits early, and `#` with no digits is a no-match.
  - `*` clears the digits.
  - Spoken digits are joined across the whole utterance, so "my pin is 12 34" reads as "1234".
  - "oh" is a filler and is not read as zero.
  - Wrong PINs do not count toward `retries`.
- **How `max_retries` is counted:**
  - The count is per step and starts again whenever the step changes. In particular it starts again
    on the move from `anything_else` back to `menu`, so the call-wide `retries` can go past
    `max_retries` without a hand-off.
  - Running out of retries in `verify` hands an unverified caller to `front_desk`.
- **What follows `hours`.** The `anything_else` step uses "yes" / "no" words. A menu choice beats a
  "no" in the same utterance ("no, I need an agent" goes to an agent).
- **Menu speech:**
  - An utterance that matches two intents is a no-match.
  - Only a single-word digit ("1", "zero") selects by number, so "option two" is a no-match.
- **The "try `front_desk` once" rule:**
  - When the failed transfer was itself to `front_desk` (an agent request, or a hand-off after
    running out of retries), it is not tried again. The call goes straight to `transfer_failed`.
  - The retry to `front_desk` starts at once, with no `transfer_notice`.
  - No status within `transfer_timeout` counts as a failure.
  - A late status from the first queue cannot be told apart from the `front_desk` status.
- **Caller hangup outcome.** A caller hangup during the voicemail, while a transfer is waiting,
  after `hours`, or during `detect` is `abandoned`. During `goodbye` or `transfer_failed` the closing
  outcome is kept.
- **Logs with no `end` line.** Agent actions due at a prompt's end fire only when a later event or
  `end` arrives. If the log stops without `end` (for example connect, amd machine, beep), the result
  is `incomplete` with `ended_at` set to the last event, and the voicemail hangup never happens.
- **Events that don't fit the current state.** These are ignored with no error code: an `amd` after
  the greeting, a `beep` on a human call, and events after the agent hung up (except `transfer`,
  which is reported as `stray_transfer`).
- **What counts as a bad line, and line numbers:**
  - A negative `t` is reported as `bad_t`.
  - Line numbers count blank and comment lines.
  - A non-string item in `lines` is reported as `bad_json`.
- **`lines` that is not a list.** `run_call(5)` raises `TypeError`. The spec says `lines` is a list
  of strings, so this is outside the log-messiness rule.
- **Summary layout details:**
  - The `errors:` section is left out when there are no errors.
  - `-> queue` is shown only for `transferred`.
  - A `hangup` row has an empty detail column.
  - Times of 1000 s or more widen the `t` column and break the alignment.
