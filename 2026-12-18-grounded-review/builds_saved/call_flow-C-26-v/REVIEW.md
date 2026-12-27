# Review of call_flow.py against SPEC.md

Inputs are JSON Lines. `C` = `{"t":0,"type":"connect"}`, `H` = `{"t":0,"type":"amd","result":"human"}`.
Defaults apply unless stated. Every case below was run against the module; results are quoted.

The spec's sample summary reproduces exactly (connect, amd human at 1.0, "1 2 3 4" at 2.5, a bad line 4,
"billing" at 3.5, busy at 6.0, answered at 9.0).

## 1. Crash on a huge integer in `t` or `conf` (spec: "never crash")
`_validate` calls `math.isfinite()` on any int. An integer too large for a float raises.
- `C`, then `{"t":999...9 (400 nines),"type":"end"}`: **OverflowError**, not `bad_t`.
- `{"t":1,"type":"user","text":"hi","conf":999...9}`: **OverflowError**, not `bad_field`.
(`1e400` is fine: it parses as inf and becomes `bad_t`.)

## 2. Menu speech matches number words anywhere in the sentence
`_menu_intent` maps every token through `NUM_WORDS` and returns the first hit, so ordinary words count as keys.
- After verify, "I have two questions about my bill" routes to **cancel** (retention), because "two" = key 2 comes before "bill".
- "one question about your hours" routes to **billing**. Plain negation also fails: "I don't want to cancel, just billing" routes to **cancel**.

## 3. Wrong PINs bypass `max_retries`
A wrong PIN re-prompts (`retry_verify`) without counting toward `step_retries`. The spec says "after `max_retries` re-prompts, hand off to front_desk".
- `C`, `H`, then silence, silence, "1111" at 17, "2222" at 20, then silence: **4** `retry_verify` prompts before the hand-off, with `retries` = 4 and `max_retries`=2.
- With `max_retries=0`, `C`, `H`, "1111" at 3: still gives `retry_verify` at 3.0.
The spec leaves open how wrong-PIN re-prompts interact with `max_retries`. Neither reading is implemented consistently.

## 4. A closing prompt that is still playing when the log ends is finished after the log
In `end()`, a playing voicemail, goodbye or `transfer_failed` prompt is played to completion.
- `C`, machine at 1, beep at 2, `end` at 5: the outcome is **voicemail_left**, with `ended_at` **14.0** and a hangup action at 14.0. That is 9 s after the log ended, and the voicemail was cut off at 3 of its 12 s. `incomplete` (ended 5.0) is the likely intent.

## 5. Low-confidence noise or a filler during detect is taken as a human
`on_input` sets `amd = "human"` before the filler and confidence checks.
- `C`, `{"t":0.5,"type":"user","text":"uh","conf":0.1}`, then amd machine at 0.9: the result is **amd=human**, and the greeting plays to the machine. The machine result is ignored, and the call later hands off to front_desk.
Elsewhere the spec says "uh" and low-confidence speech don't count as speech.

## 6. `front_desk` transfer failure gets no retry
Fallback only runs when the failed queue is not `front_desk`. The spec says "If a transfer fails, try front_desk once before giving up".
- `C`, `H`, "1234" at 1, dtmf "0" at 2, `busy` at 5: the result is **transfer_failed**, with a single front_desk attempt. The same happens after a `max_retries` hand-off. The spec is ambiguous here, but it could be read as one more front_desk attempt.

## 7. Silence after the hours answer transfers the caller instead of ending
In `anything_else`, the generic retry and hand-off apply.
- `C`, `H`, "1234", dtmf "3", then silence: `hours`, `retry_menu`, `retry_menu`, `transfer_notice`, and a front_desk transfer. With no transfer event this ends as **transfer_failed**. A caller who got their answer and went quiet probably should get `goodbye` and `completed`. The spec doesn't define `anything_else`, so this is a guess either way.

## 8. Machine hangs up during the voicemail: outcome `abandoned`
`on_hangup` excludes the voicemail prompt.
- `C`, machine at 1, beep at 2, `hangup` at 5: **abandoned**, by the caller. A partly left voicemail could arguably be `voicemail_left`. Not specified.

## 9. Speech during `transfer_notice`, `goodbye` or `transfer_failed` is silently dropped
Only "input" prompts can be interrupted. The spec says "the caller can talk over them" without exceptions.
- `C`, `H`, "1234" at 1, "billing" at 2, "actually hours please" at 2.5: there is no interrupt, and billing goes ahead.

## 10. A spoken partial PIN counts as a full wrong attempt; DTMF `#` isn't a terminator
- "one two" at 3, then "three four" at 3.5: these are **two wrong PINs**, each followed by `retry_verify`. The same digits keyed as DTMF would be buffered.
- DTMF "1","2","3","#", then silence: `#` is ignored and the partial buffer is dropped on timeout. The result is `retry_verify` as a silence, not a wrong PIN.
- Number words that aren't digits are lost: "twelve thirty four" gives "4", a wrong PIN. "oh" isn't read as zero.

## 11. `pin` given as an int loses leading zeros
`str(pin)` with `pin=123`, intending "0123", makes the PIN "123", so a spoken "0 1 2 3" is wrong. This is minor: the signature's default is a string.

## 12. Validation choices the spec doesn't state
- An integer DTMF digit, `{"t":1,"type":"dtmf","digit":1}`, gives `bad_field`. DTMF A to D are also rejected.
- Negative `t` gives `bad_t`.
- A malformed line after `end` gets its own code, for example `bad_json`, not `after_end`.
- After the call is done, events other than transfers (user speech, a second hangup, a late amd or beep) are silently ignored, with no error code.
- An out-of-order line isn't processed, and it doesn't move `last_t`.

## 13. Late transfer answer is credited to the fallback
- A billing transfer at 4.0 times out at 24.0. The automatic front_desk attempt starts, and `answered` at 30 gives **transferred to front_desk**. That's consistent with the timer model, but if the late event meant billing answered, it is lost.

## 14. Summary details not shown in the spec
- With no errors it prints `errors: none`. The spec's example only shows the case with errors.
- Times ≥ 100 s overflow the 6-wide column and misalign it.
- There is no trailing newline.
- Interrupts are counted but not listed.

## 15. `retries` counts wrong-PIN re-prompts too
The field's meaning isn't defined. See case 3, where `retries` = 4.
