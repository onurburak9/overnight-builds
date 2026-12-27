# Review of call_flow.py against SPEC.md

Reviewed SPEC.md and call_flow.py only. No code was changed. Each item says which clause it touches,
gives an input that shows it, and what the code does (checked by running the module unless marked
"from reading"). Most severe first.

In the inputs, `C` = `{"t":0,"type":"connect"}`, `H` = `{"t":1,"type":"amd","result":"human"}`,
`V` = `{"t":4,"type":"user","text":"1234"}` (verifies; menu said at 4.0).

## 1. It can crash on a messy log ("Logs are messy: never crash")

Line validation runs outside the `try` block, and `math.isfinite()` on a very large JSON integer
raises `OverflowError`.

- `C`, then `{"t": 1000…0 (400 zeros), "type": "end"}`: `run_call` raises
  `OverflowError: int too large to convert to float` (in `_valid_t`). Expected `bad_t`.
- `C`, then `{"t":1,"type":"user","text":"x","conf": 1000…0 (400 zeros)}`: same crash (in
  `_field_ok`). Expected `bad_field`.

The same `try/except Exception: pass` around `apply()` also hides any other bug. The event is
dropped with no error code and the call state may be half updated.

## 2. A filler word in a spoken PIN makes the PIN wrong ("ask for their 4-digit PIN (spoken or keyed)")

`_NUM_WORDS` maps "oh" and "o" to 0, and `_spoken_digits` joins every digit in the text.
- `C, H, {"t":4,"type":"user","text":"oh, it is 1234"}` reads as "01234", which counts as a
  **wrong PIN** (`retry_verify`, `verified` false). "oh" is also a common filler.
- Words an ASR engine often outputs for digits are not mapped ("one two three for", "to", "too"),
  so a correct spoken PIN can count as a wrong one (from reading). That uses up one of the three
  tries.
- Any digits in the text join the PIN, for example "1234, I'm calling from 5th street" becomes
  "12345", which is wrong (from reading).

## 3. Menu words route to the wrong place ("Then a menu: billing, cancel, hours, or an agent")

`_intent` takes the first keyword it finds, and its word list goes past the four options.
- `C, H, V, {"t":7,"type":"user","text":"I want to close my account"}`: "close" goes to
  **hours**, so the caller hears the hours prompt instead of reaching cancel/retention.
- "open" also goes to hours ("I want to open an account").
- Number words win: `"I have one question about hours"` goes to **billing** (a transfer to
  `billing`).
- Negation is ignored: "not billing, I want to cancel" goes to billing (from reading).

## 4. "No, ..." after the hours prompt ends the call (re-prompt and routing)

In `anything_else`, any "no" word without a "yes" word means goodbye, even when the caller names a
menu choice.
- `C, H, V, {"t":7,"type":"user","text":"hours"}, {"t":10,"type":"user","text":"no, I need billing"}`
  gives outcome **completed** (goodbye), not a transfer to billing.
- The same happens with "that's", "done" or "nothing" next to a choice ("I'm done with hours, now
  billing", from reading).

## 5. Wrong PINs are not counted in `retries`, though `retry_verify` is said ("re-prompt"; the `retries` field)

- `C, H, {"t":4,"text":"1111"}, {"t":5,"text":"2222"}, {"t":6,"text":"1234"}` (user events) says
  `retry_verify` twice, but those two prompts add 0 to `retries`.
- Wrong PINs have their own counter (3 ends the call). Silence and no-match count toward
  `max_retries`.
- The spec does not say whether a wrong PIN is a "no match". If it is, then with
  `max_retries=2` a third failed try would hand off to `front_desk` instead of ending with
  `verify_failed`. The code's reading is plausible, but `retries` then does not equal the number of
  re-prompts said.

## 6. `max_retries` counts per step, not per call ("after max_retries re-prompts, hand off to front_desk")

`step_retries` resets when the menu starts.
- With the default of 2, two silences at verify (2 re-prompts), a correct PIN, then two silences at
  the menu gives `retries` = 4 before any hand-off (from reading).
- If the brief means the whole call, the hand-off should come at the first menu failure.

## 7. The `anything_else` loop never re-prompts or hands off (no-match, then hand off)

A no-match after the hours prompt plays the full `menu` again (not `retry_menu`), resets the
step's retry count, and counts no retry.
- `C, H, V`, then the user alternates "hours" and "blah" (t 7 to 12): the call loops menu,
  anything_else, menu, and so on, with `retries` 0 for the whole loop. A caller who never gives a
  clear answer is never handed off.
- Low-confidence speech in `anything_else` does the same.

## 8. Transfer fallback when the target already is `front_desk` ("If a transfer fails, try front_desk once before giving up")

- `C, H, V, {"t":7,"type":"dtmf","digit":"0"}, {"t":11,"type":"transfer","status":"busy"}` gives
  up at once (`transfer_failed`). Only one transfer action is made.
- The spec can be read as "always try front_desk once more", which would mean a second
  front_desk attempt here. The same applies to the hand-off to `front_desk` after `max_retries`.
- The fallback is also made with no `transfer_notice` prompt. This matches the spec's example
  (5.5 billing, then 6.0 front_desk), so it is fine.

## 9. A backchannel interrupts the prompt ("'uh' / 'ok' or low-confidence speech shouldn't interrupt")

Only the words in `_FILLERS` are ignored.
- `C, H, {"t":2,"type":"user","text":"yeah"}` records an **interrupt** of `greet_verify` and then
  counts as a no-match re-prompt.
- "yeah", "right" and "sure" are backchannels much like "ok". This is defensible from the spec's
  wording, but worth deciding on purpose.
- On the other side, a filler is ignored even when no prompt is playing, so "ok" is never an
  answer anywhere (for example after the hours prompt it does nothing until the timeout ends the
  call).

## 10. Speech that answers the AMD is thrown away ("if the person speaks first, they're human")

- `C, {"t":1,"type":"user","text":"1234"}` sets the call to human and greets, but the PIN that was
  spoken is not used: at 8.0 the caller gets `retry_verify` after silence.
- A leading DTMF digit is also dropped.
- Also, any user event during detection means human, even a filler or low-confidence speech
  (for example a machine's greeting picked up by the ASR at conf 0.2).

## 11. Voicemail edge cases ("wait for the beep (up to beep_timeout) and leave a voicemail")

- With no beep, the voicemail is still left when `beep_timeout` runs out:
  `C, {"t":1,"type":"amd","result":"machine"}, end at 40` gives `voicemail_left` (say at 6.0,
  hangup at 18.0). This is plausible, but the spec does not say so.
- If the machine hangs up during the voicemail (`… beep at 4, hangup at 8`), the outcome is
  `abandoned`. `voicemail_left` or a partial voicemail may be what is wanted.
- A `beep` during detect, before the AMD answers, is ignored and does not count as a sign of a
  machine (from reading).

## 12. Error codes: precedence and gaps (the error code list)

- The checks run in this order: bad_json, bad_t, bad_type, bad_field, out_of_order, after_end,
  before_connect, dup_connect.
  - A line after `end` with a smaller `t` is reported as `out_of_order`, not `after_end`.
  - The spec gives no order, so another implementation may disagree.
- Lines rejected as `before_connect` do not move the clock. So `{"t":5,"type":"user",…}` then
  `{"t":1,"type":"connect"}` gives only `before_connect` and accepts a connect that is earlier in
  time.
- A `stray_transfer` does move the clock, while other rejected lines do not. This is inconsistent.
- DTMF keys A to D are `bad_field`. A digit sent as a JSON number (`"digit": 1`) is also
  `bad_field`.
- Events after the call has ended but before `end` are dropped silently with no error code.
  Example: a user line after the caller hangs up. This is allowed by the spec's list, but it
  leaves no trace.

## 13. Outcome details

- If the caller hangs up during a `goodbye` that the agent already started, the outcome is the
  pending one (`completed` or `verify_failed`) with `hung_up_by` "caller". That is reasonable.
- If the caller hangs up during detection (`C, {"t":1,"type":"hangup"}`), the outcome is
  `abandoned`, not `no_answer` (from reading). The spec does not say which.
- A log with no `end` line ends at the last accepted event as `incomplete` and records no error.

## 14. `summary` layout ("match the layout")

- The spec's example matches exactly (it was reproduced with a log of 8 lines).
- With no errors the report ends with a bare `errors:` line. The spec does not show this case.
- Times of 100 s or more widen the `t` column (`%6.3f`), so the columns stop lining up.
- The outcome line shows `-> target` only when `transferred_to` is set. A `transfer_failed` call
  does not show which target failed.
