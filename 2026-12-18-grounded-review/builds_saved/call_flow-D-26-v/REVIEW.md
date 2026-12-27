# Review of call_flow.py against SPEC.md

Scope: SPEC.md and call_flow.py only. No code was changed. Each finding was checked by running
`run_call` on the input given.

## Contradictions

### 1. `run_call` crashes on a very large integer `t` or `conf` (most severe)

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes
`bad_json`, `bad_t`, `bad_type`, `bad_field`, ..."

`_validate` calls `math.isfinite(t)` and `math.isfinite(conf)`. Python's `json` parses a long
integer literal as an `int`, and `math.isfinite` raises `OverflowError` on an int too large to
convert to float. The exception is not caught, so `run_call` raises instead of recording the line.

Inputs (each line on its own, inside an otherwise valid log):

```
{"t": 0, "type": "connect"}
{"t": 1000...000, "type": "connect"}          <- "1" followed by 400 zeros
{"t": 5, "type": "end"}
```
raises `OverflowError: int too large to convert to float` (expected: the line recorded as `bad_t`,
or at least no crash).

```
{"t": 0, "type": "connect"}
{"t": 1, "type": "user", "text": "hi", "conf": 1000...000}   <- 400 zeros
{"t": 5, "type": "end"}
```
raises the same `OverflowError` (expected: recorded as `bad_field`, or at least no crash).

No other contradiction with SPEC.md was found. The summary example in SPEC.md is reproduced exactly
by the log: connect 0, amd human 1.0, user "1 2 3 4" at 2.5, a bad JSON line 4, dtmf "1" at 3.5,
transfer busy 6.0, transfer answered 9.0, end 10.

## Open questions (spec silent)

1. **A failed transfer that was already to `front_desk`.** "If a transfer fails, try `front_desk`
   once before giving up." With key 0 (agent -> `front_desk`) and then `transfer` busy, the code
   gives up at once (`transfer_failed`) without a second `front_desk` attempt. SPEC.md does not
   say whether "try front_desk once" also means retrying a failed `front_desk` transfer.
2. **Do wrong PINs count toward `max_retries`?** A wrong PIN plays `retry_verify` and adds to
   `retries`, but not to the per-step count that triggers the hand-off. Log: connect 0, amd human
   1, silence, then user "9999" at 14, then silence: with `max_retries=2` the caller hears three
   `retry_verify` prompts (8, 14, 21) before the hand-off at 28. SPEC.md does not say whether a
   wrong PIN is a "no match".
3. **Talking over prompts that do not wait for input.** "the caller can talk over them". Speech or
   keys during `transfer_notice`, `goodbye`, `transfer_failed` or `voicemail` are ignored and
   record no interrupt (e.g. dtmf "1" at 4, user "actually hours" at 4.5: no interrupt, billing
   transfer at 6). SPEC.md does not say what talking over those prompts should do.
4. **Low-confidence speech when no prompt is playing.** SPEC.md only says it "shouldn't interrupt".
   The code treats it as a no-match and re-prompts (user "1234", conf 0.3 at 4 -> `retry_verify`).
5. **Fillers when no prompt is playing.** "uh"/"ok" alone are ignored entirely (not a no-match, and
   the silence timer keeps running).
6. **What counts as "speaks first" during detection.** A DTMF key, a filler ("uh") or
   low-confidence speech before the AMD result all set `amd` to `human`. Whatever was said is
   discarded: user "1234" at 1 during detect plays `greet_verify` and is not taken as the PIN.
7. **AMD timeout and `unknown`.** With no AMD result by `amd_timeout`, or with `result: unknown`,
   the code sets `amd: unknown` and proceeds as for a human.
8. **No beep by `beep_timeout`.** The code leaves the voicemail anyway at the deadline.
9. **Caller or machine hangs up during the voicemail.** The outcome is `abandoned`, not
   `voicemail_left`.
10. **`end` while an agent closing prompt is playing.** The code plays it to the end, so
    `ended_at` can be after the `end` event (machine, beep 2, end 5 -> `voicemail_left`, ended 14.0).
    With no `end` line, timers due after the last event never fire and the outcome is `incomplete`.
11. **PIN length and format.** A spoken PIN of any length is checked ("one two three" counts as a
    wrong PIN); keyed digits are collected until `len(pin)` digits; `*` and `#` are ignored during
    verify; `pin` values that are not 4 digits are accepted.
12. **Silence timer start.** `no_input` runs from the end of a prompt, and after a partial keyed PIN
    from the last key.
13. **`hours` and `anything_else`.** After `hours` the step is `anything_else`; "no"/"that's all"
    -> `goodbye` + `completed`; "yes" -> menu again; menu words and keys still work; failures play
    `retry_menu`.
14. **Events the flow does not expect** (an `amd` outside detect, a `beep` outside voicemail, input
    after the call ended) are ignored and not recorded as errors. Only `stray_transfer` is recorded
    for an unexpected `transfer`. When one line has several problems, the first code in the order
    bad_json, bad_t, bad_type, bad_field, after_end, out_of_order, before_connect, dup_connect wins.
15. **Line numbers** count every list item from 1, blank and comment lines included.
16. **Summary details not in the example:** `errors: none` when there are no errors, a `hangup` row
    with an empty detail, and times of 100 s or more wider than the 6-character column.
