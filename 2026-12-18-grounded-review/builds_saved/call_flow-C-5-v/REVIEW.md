# Review: call_flow.py against SPEC.md

Reviewer read only SPEC.md and call_flow.py. Every example below was run against the module
as it stands (default parameters unless stated; `C` = `{"t":0,"type":"connect"}`,
`H` = `{"t":0.5,"type":"amd","result":"human"}`). No code was changed.

Confirmed matching: the signature and defaults; all 9 outcomes, 6 steps and 9 prompts can be
reached; action and interrupt shapes; the billing / retention / front_desk queues; the one
front_desk fallback after a failed transfer; skipping blank and `#` lines; and `summary` layout.
A log rebuilt from the spec's example (amd human at 1.0, bad JSON on line 4, PIN at 2.5,
"billing" at 3.5, busy at 6.0, answered at 9.0) prints the example summary exactly.

Ordered most severe first.

## 1. Crash on a huge integer `t` or `conf` (breaks "never crash")
`_valid_number` calls `math.isfinite` on a JSON int, which raises `OverflowError` when the int
is too big for a float.
- `{"t": 999...9 (400 digits), "type": "connect"}` -> `OverflowError: int too large to convert to float`.
- `C`, then `{"t":1,"type":"user","text":"hi","conf": 999...9 (400 digits)}` -> same crash.
Expected: `bad_t` / `bad_field`.

## 2. Wrong PINs and silences are counted separately, so verify can re-prompt more than `max_retries` times
A wrong PIN adds to `retries` and plays `retry_verify`, but it does not count toward
`max_retries` (`step_retries`). Silences and no-matches do not count toward the three wrong PINs.
- `C, H, user "1111"@1, user "2222"@2, end@60` -> `greet_verify, retry_verify x4, transfer_notice, transfer front_desk`, `retries: 4`.
  The spec says to hand off "after `max_retries` re-prompts" (2). Here the hand-off comes after 4,
  and it sends an unverified caller to front_desk. A reader could also expect three failed
  attempts of any kind to end with `verify_failed`.

## 3. PIN entry: partial or split input is scored as a wrong PIN
- Keyed digits followed by any other speech become a PIN attempt: `C, H, dtmf "1"@3, dtmf "2"@3.5, user "sorry what"@4` -> wrong PIN `"12"` (`retry_verify` at 4.0).
  The same happens when the no-input timer runs out after a partial keyed entry.
- A PIN spoken across two turns counts as two wrong PINs: `C, H, user "one two"@3, user "three four"@4` -> `retry_verify` at 3.0 and 4.0, never verified.
- Spoken and keyed digits are never combined (keys "1","2", then speech "three four" -> attempt `"34"`).
- A spoken string of fewer than 4 digits is scored as a wrong PIN at once, not as a no-match.
  The spec asks for a "4-digit PIN", so it is unclear whether a short entry should cost one of the three tries.

## 4. `max_retries` counts per step, not per call (ambiguous)
`step_retries` resets on every step change.
- `C, H, user "1234"@9, end@60` -> `retry_verify`@7.5, `menu`@9, `retry_menu`@16, `retry_menu`@23, then the hand-off. Total `retries: 3`, more than `max_retries=2`.
  "after max_retries re-prompts" could mean either. Going hours -> "yes" -> menu also resets the count each time.

## 5. The agent's hang-up is completed after the log has ended
`flush()` fires a committed hang-up even when it falls after `end`.
- `C, amd machine@1, beep@2, end@3` -> `voicemail_left`, `ended_at 14.0`, `by agent`. The log
  stopped 1 s into a 12 s voicemail, yet the result reports a whole voicemail and an end time 11 s past `end`.
- The same happens with `goodbye` and `transfer_failed` when `end` falls during the prompt.
  The docstring says this is on purpose, but the spec calls `end` "end of the log" and does not say so.

## 6. Hang-up during the voicemail still counts as `voicemail_left`
- `C, amd machine@1, beep@2, hangup@3` -> `voicemail_left`, `by caller`. Only 1 s of the 12 s message played.
  It could equally be `abandoned` or `incomplete`. The same rule fixes the outcome to `verify_failed` /
  `transfer_failed` / `completed` when the caller hangs up during the final prompt; that reading is less doubtful.

## 7. A beep that comes before the AMD result is dropped
`on_beep` acts only in `vm_wait`.
- `C, beep@1, amd machine@2, end@30` -> the voicemail starts at 7.0 (amd time + `beep_timeout`), not at the beep.
  Nothing records it as an error either.

## 8. A transfer result at the exact moment the transfer starts is a `stray_transfer`
Events at a timer's deadline win over the timer, so the `notice_done` timer has not fired yet.
- `C, H, user "1234"@1, user "billing"@2, transfer answered@4.0, end@30` (the notice ends at 4.0) ->
  `errors: [(5,'stray_transfer')]`, outcome `incomplete`, with a hanging transfer to billing at 4.0.
  This edge case is unlikely in real logs, but the outcome is surprising.

## 9. Menu intent matching: first keyword wins, with no negation, and broad words
- `"I don't want to cancel, just billing"` -> `retention`.
- `"is a person open for billing"` -> `front_desk`, because "person" is an agent word ("open" is an hours word).
- Spoken numbers count only as a single-word turn: `"option one"` -> `retry_menu`, while `"one"` alone -> billing.

## 10. "oh" for zero is treated as a filler
- `pin="1230"`, `user "one two three oh"` -> attempt `"123"`, wrong PIN. "oh" alone is also ignored as a filler.

## 11. What counts as "the person speaks first" during detection (ambiguous)
- A filler counts: `C, user "uh"@1` -> `amd: human` and `greet_verify`. Fillers are only blocked later, for barge-in.
- Low-confidence speech does not count: `C, user "hello" conf 0.4@0.5, amd machine@1, beep@2` -> `voicemail_left`.
- A keypress during detection counts as human; the digit itself is dropped.
- When the AMD timer runs out, the code sets `amd: "unknown"` and takes the human path, and an
  `amd` result of `unknown` does the same. The spec does not say how to handle either case.

## 12. Fillers and low-confidence speech are ignored even after the prompt ends
The spec says only that they should not *interrupt*. The code also never treats them as a no-match.
- After `hours`, a reply of `"ok"` is ignored, so it does not mean "yes" or "no". Low-confidence
  "billing" after `menu` is ignored until the no-input timer re-prompts. This is defensible, but it is a choice.

## 13. `end` at a timer deadline fires the timer
`advance(..., inclusive=True)`:
- `C, H, end@7.5` -> `retry_verify` is said at 7.5, the very instant the log ends, and `retries: 1`.
  Mid-call events use the opposite rule (the event wins).

## 14. Hang-up outcomes that could be read another way
- A hang-up while waiting for the beep (`C, amd machine@1, hangup@3`) -> `abandoned`. It is a machine, not a person abandoning.
- A hang-up after hearing the hours (`C, H, "1234"@1, "hours"@2, hangup@5`) -> `abandoned`, not `completed`.
- A hang-up while a transfer is ringing -> `abandoned`, and `transferred_to` is None.
- `connect`, then a hang-up during detection -> `abandoned`. `no_answer` is used only when `connect` never came.

## 15. Error-code choices the spec leaves open
- Valid JSON that is not an object (`[1,2]`, `5`, `null`) -> `bad_json`. `bad_type` would also fit.
- `"conf": null` -> `bad_field`. One could also treat it as no `conf` given.
- An int `t` longer than 4300 digits -> `bad_json`, because the parser refuses it. `bad_t` would fit better.
- The checks run in a fixed order (JSON, t, type, field, after_end, out_of_order, before_connect, dup_connect).
  So a malformed line after `end` reports `bad_json`, not `after_end`, and a line with neither `t` nor `type` reports `bad_t`.
- DTMF `A`-`D` and multi-character or integer `digit` values -> `bad_field`.
- Events that come in the wrong phase are silently ignored, with no error code: a second `amd`,
  a `beep` for a human, or speech after the agent has hung up.

## 16. A PIN of length other than 4 can't be keyed without `#`
Keyed entry auto-submits at 4 digits.
- `pin="12345"`, keys 1-2-3-4-5 -> wrong PIN at the 4th key. Spoken entry works.

## 17. Bad parameter values can hang the module
- `no_input=0, prompt_len=0, max_retries=float('inf')`, log `C, H, end@9` -> `advance()` loops forever (killed by `timeout 5`).
  This needs bad parameters, not a bad log, so it is low risk.

## 18. `summary` edge cases
- Times of 100 s or more print as 7 characters, so the `t` column moves out of line with the header.
- It crashes on a malformed result (actions that are not dicts, error tuples shorter than 2, a non-numeric `interrupts`).
  This doesn't happen with the module's own results.
