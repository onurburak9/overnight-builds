# Review: call_flow.py against SPEC.md

Reviewed SPEC.md and call_flow.py only. Every input below was run against the module as it stands.
Lines are JSON events; `base` means `connect` at 0, `amd human` at 0.5 (greet_verify 0.5-2.5).
The brief's own example (connect 0, amd human 1.0, user "1234" 2.5, a bad line 4, user "billing"
3.5, transfer busy 6.0, answered 9.0, end 9.0) reproduces the sample summary character for character.

Most severe first.

## 1. Crash on a huge integer `t` or `conf` ("never crash")

`_is_num` calls `math.isfinite` on a Python int. A JSON integer too big for a float raises
`OverflowError`, and the error is not caught.

- `{"t": 1000…0 (401 digits), "type": "beep"}` after `base`: `OverflowError: int too large to convert to float`.
- `{"t": 1, "type": "user", "text": "hi", "conf": 1000…0}`: the same crash (inside `_check_fields`).

Expected: `bad_t` and `bad_field`.

## 2. Number words anywhere in a sentence pick a menu item

`_intent` maps every spoken "one" / "two" / "three" / "zero" (and any digit) to billing / cancel /
hours / agent, wherever it appears in the sentence.

- After `hours`, the user says "no, one more thing actually" at 9: transfer_notice, then transfer to
  `billing`. The caller asked for nothing of the kind.
- In the menu, "I want to cancel, just one thing" gives two intents (cancel + billing), which is a
  no-match and a retry_menu.

## 3. Strings of fillers interrupt and count as a no-match

Only an utterance that is exactly one of the `FILLERS` entries is ignored.

- `base` + user "um, uh" at 1.0 records an interrupt on greet_verify and says retry_verify
  (retries 1). The same happens for "okay okay" and "uh uh".

The brief says "uh" / "ok" shouldn't interrupt.

## 4. Low-confidence or filler speech before the detector answers decides "human"

In `detect`, any `user` event counts as the person speaking first, whatever its `conf` or text.

- connect 0, user "beep boop" conf 0.1 at 0.5, amd machine at 1, end 30: amd = human. The agent greets
  and re-prompts a machine and then hands it to front_desk. It never leaves the voicemail.

The brief treats low-confidence speech as noise everywhere else.

## 5. A keyed PIN ended with `#` re-prompts the menu

The PIN auto-submits at its 4th digit, so a `#` right after it lands in the menu.

- `base` + dtmf 1, 2, 3, 4 at 3.0, then `#` at 3.2: menu at 3.0, an interrupt on menu at 3.2,
  retry_menu, retries 1. Callers commonly end a PIN with `#`.

## 6. Floating-point deadlines misjudge events that are exactly on time

Deadlines are computed as `t + length` and compared exactly. The code's documented rule is that an
event on the deadline is still in time, but rounding breaks that rule.

- connect 0.47, beep 3.47 (exactly `amd_timeout` later): the AMD timer fires at 3.4699999999999998.
  The result is amd = unknown and the call is treated as human, so the beep is ignored and no
  voicemail is left.
- amd human at 0.28, dtmf at 2.28 (exactly when greet_verify ends): this is recorded as an
  interrupt, because 0.28 + 2.0 = 2.2800000000000002.

## 7. A transfer status stamped at the transfer's own start time is rejected as `stray_transfer`

The probe fires timers with `inclusive=False`, so the transfer that starts at time t has not begun
when a status at t is checked.

- `base` + user "1234" at 3, "billing" at 6 (transfer starts at 8.0), transfer answered at 8.0: the
  line gets `stray_transfer` and the outcome is incomplete instead of transferred.

## 8. A failed transfer to `front_desk` is never retried

The brief says: "If a transfer fails, try `front_desk` once before giving up." The code skips the
retry when the failed transfer was already front_desk.

- `base`, PIN, "agent" at 6, transfer busy at 9: transfer_failed at once, with one front_desk
  attempt.
- The same holds for every retry-limit hand-off.

The brief can be read either way.

## 9. Silence after the hours answer ends the call instead of re-prompting

The brief says that on silence after a prompt the agent re-prompts. After the `hours` prompt, the
code says goodbye and the outcome is completed.

- `base`, PIN, "hours" at 6, end 20: goodbye at 13.0, hangup at 15.0, completed.

This is plausible, but it is a departure from the brief.

## 10. `end` far after the last event invents a whole call tail

At `end`, every due timer fires in a chain, including transfer timeouts, with no transfer events in
the log.

- `base`, end 200: greet, two retry_verify, transfer_notice, transfer front_desk at 23.5,
  transfer_failed at 43.5, hangup at 45.5. The outcome is `transfer_failed`, not `incomplete`.

If "end of the log" means that the recording stopped, these actions never happened.

## 11. Low-confidence speech after a prompt counts as a no-match

The brief only says that low-confidence speech shouldn't interrupt. The code re-prompts and spends
a retry.

- `base` + user "mumble" conf 0.2 at 4.0: retry_verify at 4.0, retries 1.

Ignoring it, so that the silence timer decides, is the other reading.

## 12. Wrong PINs do not count as re-prompts

A wrong PIN says retry_verify but does not add to `retries` or to the `max_retries` limit.

- Three wrong PINs give `retries: 0` with two retry_verify prompts.

The brief says "after `max_retries` re-prompts, hand off", which could include these re-prompts.

## 13. Talking over the non-listening prompts is ignored and not recorded

The brief says "the caller can talk over them" about prompts in general. The code ignores input,
and records no interrupt, during transfer_notice, goodbye, transfer_failed and voicemail.

- `base`, PIN, "billing" at 6, user "wait, actually hours" at 6.5: no interrupt, and the transfer
  still goes ahead.

## 14. A machine hang-up during the voicemail or beep wait is "abandoned"

- connect 0, amd machine at 1, beep at 2, hangup at 5 (voicemail still playing): outcome abandoned,
  by caller.

`voicemail_left` or `incomplete` may be meant. The same applies to a hang-up while waiting for the
beep. A hang-up before the detector answers is also `abandoned` (connect 0, hangup 1), where
`no_answer` is arguable.

## 15. "Yes" with "thanks" ends the call

`NO_WORDS` is checked before `YES_WORDS`, and "thanks" / "thank" / "all" are in it.

- After hours: "yes thanks" leads to goodbye and completed.
- "yes, thank you, something else" leads to goodbye as well.

## 16. Spoken PIN parsing

- **Split PIN:** a PIN said in two pieces is not joined. "one two" at 3, then "three four" at 4
  gives two wrong PINs.
- **Keyed then spoken:** keyed digits followed by speech drop the keyed part. dtmf 1, 2, then
  "three four" gives the wrong PIN "34" and a retry_verify.
- **Extra numbers:** every number in the sentence is joined into the PIN. "my pin is 1234, calling
  about 5 things" gives "12345", which is wrong.

## 17. Small or ambiguous points

- **`summary` output:** `summary` returns the text and does not print it. The brief says "prints
  this", while its signature returns `str`. The `errors:` section is left out entirely when there
  are no errors, and the brief's example does not show the empty case.
- **Error precedence:** a malformed line after `end` reports `bad_json` / `bad_t` / `bad_type` /
  `bad_field`, not `after_end`.
- **Ignored events:** `amd`, `beep` and `dtmf` events that arrive in a phase that doesn't use them
  (for example an `amd` after the timeout, or a beep during verify) are dropped with no error code.
- **AMD timeout:** when the detector never answers, `amd` reports "unknown", and the brief does not
  say what to report.
