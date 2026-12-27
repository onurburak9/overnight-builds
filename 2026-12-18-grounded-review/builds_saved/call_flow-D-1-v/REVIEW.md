# Review of call_flow.py against SPEC.md

Scope: only SPEC.md and call_flow.py were read. Every input below was run against the module
as it stands. No code was changed.

## Contradictions (most severe first)

### 1. A non-hashable `result` or `status` value crashes `run_call`

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

In `_validate`, `obj.get("result") not in AMD_RESULTS` and `obj.get("status") not in
TRANSFER_STATUSES` test membership in a set. A list or dict value cannot be hashed, so the test
raises `TypeError` before the line can be recorded as `bad_field`.

```
run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"amd","result":[]}', '{"t":2,"type":"end"}'])
-> TypeError: unhashable type: 'list'

run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"transfer","status":{}}'])
-> TypeError: unhashable type: 'dict'
```

### 2. A very large integer `t` or `conf` crashes `run_call`

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

`_num` calls `math.isfinite(x)` on a Python int. JSON integers beyond the float range (about
309 digits or more) raise `OverflowError` instead of returning False, so the line is never
recorded as `bad_t` or `bad_field`.

```
run_call(['{"t":1' + '0'*400 + ',"type":"connect"}'])
-> OverflowError: int too large to convert to float

run_call(['{"t":0,"type":"connect"}',
          '{"t":1,"type":"user","text":"hi","conf":1' + '0'*400 + '}'])
-> OverflowError: int too large to convert to float
```

### 3. A failed transfer to `front_desk` gives up without trying `front_desk` once

SPEC.md: "If a transfer fails, try `front_desk` once before giving up."

`do_transfer` sets `tried_fallback = True` whenever the queue is `front_desk`, including the
first transfer. So when the first transfer goes to `front_desk` (an "agent" request, or the
hand-off after `max_retries`) and fails, the code says `transfer_failed` and hangs up straight
away. The sentence puts no condition on which transfer failed. Note: someone could read it as
"the first try already was `front_desk`". This finding follows the literal wording.

```
connect 0; amd human 0.5; user "1234" 3; dtmf "0" 6; transfer busy 9; end 30
-> actions: transfer front_desk 8.0, say transfer_failed 9.0, hangup 11.0
   outcome transfer_failed. There is no second front_desk attempt after the failure at 9.0.
```

The same happens after the `max_retries` hand-off (silence only, then `transfer failed` at
40): outcome `transfer_failed`, with one `front_desk` attempt.

## Open questions (spec silent)

- **Wrong PIN versus `max_retries`.** The spec does not say whether a wrong PIN counts as a
  "no match" toward `max_retries`, or which rule wins when they clash. The code counts wrong
  PINs separately (limit 3) from silence and no-digit retries (limit `max_retries`). Two wrong
  PINs followed by silence give four `retry_verify` re-prompts with `max_retries=2` before the
  hand-off.
- **Silence after the `hours` prompt.** The code ends the call with `goodbye`, outcome
  `completed`, instead of re-prompting. The spec does not say what follows `hours`.
- **Caller events during terminal prompts.** The code fixes the outcome when `goodbye`,
  `voicemail` or `transfer_failed` starts and ignores later events. In
  `connect 0; amd machine 1; beep 2; hangup 4; end 5` the result is `voicemail_left`,
  ended 14.0 by agent. The caller's hangup is ignored, and `ended_at` falls after the log's
  `end`.
- **Talking over prompts that wait for no input** (`transfer_notice`, `goodbye`,
  `voicemail`). Such speech or DTMF is ignored, and no interrupt is recorded.
- **DTMF during a prompt.** The code always records an interrupt. The spec only mentions
  speech.
- **Fillers beyond "uh" / "ok".** The code also ignores um, hmm, okay and others. "uh-huh"
  is not treated as a filler, because "huh" is not in the list.
- **Effect of bad lines.** A `stray_transfer` line still fires timers up to its own time
  before it is rejected, and `last_t` is not advanced. So a later line with a smaller `t` is
  accepted, and actions can come out of time order. For example,
  `connect 0; amd human 0.5; transfer answered 8; user "1234" 7; end 8.5` gives
  `retry_verify` at 7.5, then `menu` at 7.0. Without the stray line it gives `menu` at 7.0.
- **`out_of_order` reference point.** The code compares against the last accepted line, not
  the last line seen.
- **Error code precedence.** A malformed line after `end` is reported as `bad_json` or
  `bad_t`, not `after_end`.
- **Valid JSON that is not an object.** For example `[1]` or `5`: the code reports
  `bad_json`.
- **Events after a caller hangup but before `end`.** They are ignored and not recorded as
  errors.
- **AMD `unknown` and AMD timeout.** Both lead to the human path, with `amd` set to
  `unknown`.
- **DTMF before the AMD result.** It counts as "speaks first", so the caller is treated as
  human.
- **Partial DTMF PIN followed by silence.** The code counts it as a wrong PIN.
- **Spoken PIN parsing.** "one thousand two hundred thirty four" reads as 124.
- **Calls that never connected.** The outcome is `no_answer`. An unfinished call is
  `incomplete`, with `ended_at` set to the `end` time, or the last accepted line's time.
- **Summary layout edge cases.** With no errors, the `errors:` header is left out. A time of
  100 s or more is wider than six characters, so the columns shift.
