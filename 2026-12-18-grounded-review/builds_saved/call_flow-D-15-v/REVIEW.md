# Review of call_flow.py against SPEC.md

Scope: only `SPEC.md` and `call_flow.py`. No code was changed. Every input below was run against
the module as it stands.

## Contradictions (most severe first)

### 1. A large integer in `t` or `conf` crashes `run_call`

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes
`bad_json`, `bad_t`, ..."

`_valid_t` and the `conf` check in `validate` call `math.isfinite()` on a plain JSON integer. For an
integer too big for a float, `math.isfinite` raises `OverflowError`, which nothing catches.

Input (one line each):

```
{"t": 1000...0, "type": "connect"}        <- "1" followed by 400 zeros
```

Result: `OverflowError: int too large to convert to float`. It should be recorded as `(1, "bad_t")`.

```
{"t": 0, "type": "connect"}
{"t": 1, "type": "user", "text": "hi", "conf": 1000...0}   <- 400 zeros
```

Result: the same `OverflowError`. It should be recorded as `(2, "bad_field")`.

### 2. Silence after the `hours` prompt ends the call and does not re-prompt

SPEC.md: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

In step `anything_else`, the `no_input` timer goes straight to `close(t, "goodbye", "completed")`
(`fire`, lines 212-213). No re-prompt is made and `retries` stays at 0.

Input:

```
{"t":0,"type":"connect"}
{"t":1,"type":"amd","result":"human"}
{"t":2,"type":"dtmf","digit":"1"}  {"t":2.1,...,"digit":"2"}  {"t":2.2,...,"digit":"3"}  {"t":2.3,...,"digit":"4"}
{"t":3,"type":"dtmf","digit":"3"}      <- hours
{"t":30,"type":"end"}
```

Actions: `say hours` at 3.0, then `say goodbye` at 10.0 and `hangup` at 12.0. Outcome: `completed`.
The rule quoted above asks for a re-prompt after the 5 s of silence that follow the `hours` prompt.

Caveat: SPEC.md lists `completed`, `goodbye` and the step `anything_else`, but never says how a call
reaches `completed`. A reader could take silence after "anything else?" as the natural way to finish.
The spec's text still says "on silence ... re-prompt" with no exception, so this is listed as a
contradiction. Whoever owns the spec should confirm which is meant.

No other contradiction was found. The spec's `summary` example was reproduced exactly: same layout,
the same 2 interrupts, and the fallback to `front_desk` at 6.000 after `billing` failed.

## Open questions (spec silent)

- **Wrong PINs and `max_retries`.** A wrong PIN also counts as a re-prompt. So with
  `max_retries=1`, or with a silence between two wrong PINs at the default of 2, the caller is handed
  off to `front_desk` before a third wrong PIN can end the call. Example: `max_retries=1`, PINs
  "1111" at t=4 and "2222" at t=7 produce `transfer_notice` and then `transfer front_desk`. The spec
  does not say which of its two rules wins.
- **A `front_desk` transfer that fails.** When the first transfer was already to `front_desk` (an
  agent request or a retry hand-off), the code gives up at once with `transfer_failed` and makes no
  second `front_desk` try. "Try `front_desk` once" does not say whether this case gets that try.
- **Retry counting.** The count is per step, not per call. It resets on every new step, including
  when `anything_else` falls back into `menu`. So the menu can be re-prompted more than
  `max_retries` times in one call.
- **When AMD times out.** The code greets the caller as if human and records `amd: "unknown"`.
  `amd: "unknown"` from the detector is treated the same way.
- **Keys and noise before AMD.** A key press, a filler ("uh") or low-confidence speech during
  detection counts as "the person speaks first" and marks the caller human. The content of that first
  input is thrown away: a PIN spoken before AMD is not used.
- **Low-confidence speech.** During a prompt it is ignored. After a prompt it counts as no match and
  uses up a retry. Filler after a prompt is ignored and does not count as no match.
- **Text that is empty or only punctuation.** It is treated as filler and ignored.
- **Inputs during prompts that are not listening steps.** Input during `transfer_notice`, `goodbye`,
  `transfer_failed` and `voicemail` is ignored. It is neither an interrupt nor handled.
- **PIN entry details.** A spoken PIN of the wrong length counts as a wrong PIN. Only the digits in
  the utterance are kept ("my pin is 1 2 3 4"). On keys, `*` clears the entry and `#` submits it.
  The PIN length comes from the `pin` argument, not a fixed 4. "oh" is both a filler and the digit 0,
  so "oh" said alone is ignored.
- **Intent words.** The first word that matches any menu option wins, and "one" or "two" anywhere
  selects billing or cancel (for example "no one" picks billing). Yes and no words are only checked
  after the menu options.
- **Hang-ups.** A hang-up during `goodbye` or the `transfer_failed` prompt keeps that prompt's outcome
  (with `hung_up_by: "caller"`). A hang-up anywhere else, voicemail and transfer wait included, gives
  `abandoned`.
- **A transfer that never answers.** It counts as failed after `transfer_timeout`. A late `transfer`
  event that arrives after the fallback has started is credited to the `front_desk` attempt.
- **Error-code precedence and coverage.** The checks run in this order: JSON, then `t`, then type,
  then fields, then `after_end`, `out_of_order`, `before_connect`, `dup_connect`, `stray_transfer`.
  Events after the call is done (other than `transfer`) are dropped with no error. A non-object JSON
  value or a non-string line is `bad_json`. A negative `t` is `bad_t`.
- **Timer edges.** Input exactly at a `no_input` deadline is still accepted. At `end`, timers due at
  or before `end` fire first. A log with no `end` gives `incomplete` or `no_answer`, with `ended_at`
  set to the last accepted `t`.
- **`hung_up_by` values and the `summary` details.** The values are `"agent"`, `"caller"` or `None`.
  `summary` leaves out the `errors:` heading when there are no errors, and prints `-` for missing
  values.
