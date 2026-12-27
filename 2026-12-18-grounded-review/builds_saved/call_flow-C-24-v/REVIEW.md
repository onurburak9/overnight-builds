# Review: call_flow.py against SPEC.md

Reviewed SPEC.md and call_flow.py only, clause by clause. Each finding gives a concrete input and
what the code does; I confirmed each one by running it. Most severe first. No code was changed.

The spec's own summary example reproduces exactly (connect 0, amd human 1.0, bad line 4, "one two
three four" at 2.5, "billing please" at 3.5, transfer failed 6.0, answered 9.0).

## 1. Crash on a huge integer `t` or `conf` (breaks "never crash")
`_number()` calls `math.isfinite(v)`. For an int too large for a float, this raises `OverflowError`,
and the code does not catch it.
- `run_call(['{"t": 1' + '0'*400 + ', "type": "connect"}'])` raises `OverflowError: int too large to convert to float`.
- The same happens with `"conf": 1000…0` (400 digits) on a `user` event.

Expected: `bad_t` / `bad_field`.

## 2. Machine hangs up during the voicemail: outcome is `abandoned`
`voicemail()` doesn't set `closing`, so a hangup during the voicemail prompt becomes `abandoned`.
- Input: connect 0, amd machine 1, beep 2, hangup 5.
- Result: `outcome: abandoned, hung_up_by: caller`.

Answering machines often cut a message off. `voicemail_left` (or at least something other than
`abandoned`) seems intended. It is also inconsistent with goodbye / transfer_failed, which keep
their outcome on a hangup.

## 3. "If a transfer fails, try front_desk once": no retry when front_desk was the first target
If the first target is `front_desk` (an agent request, or the max-retries handoff) and it fails, the
code says `transfer_failed` straight away.
- Input: PIN, key `0`, transfer busy at 6.
- Result: transfer front_desk 5.0, then transfer_failed 6.0, then hangup.

One reading of the brief is that every failed transfer gets one more front_desk try. The module
docstring makes the other choice, but the spec doesn't settle it.

## 4. A late status for the first queue is credited to front_desk
When the timeout fires, the code moves to front_desk at the deadline. A status that arrives just
after the deadline is then applied to front_desk.
- Input: PIN, key `1` (billing at 4.0), `transfer answered` at 24.5, timeout 20.
- Result: `transferred -> front_desk`, with a front_desk transfer at 24.0 that "answered" 0.5 s later.

The log has no queue field, so this is partly the brief's gap. But it's arguably a late or stray
status, not a front_desk answer.

## 5. The `max_retries` budget resets when the caller visits hours, so the handoff can be avoided
`step_retries` resets on every step change, and `anything_else` → `menu` counts as one.
- Input: PIN at 1.5, then silence, silence, "hours" at 17, then silence.
- Result: four `retry_menu` prompts (`retries: 4`) before the handoff, with `max_retries=2`.

The brief says "after max_retries re-prompts, hand off". That could be per step, per prompt, or per
call. The code picks per step, with a reset that a caller can loop.

## 6. AMD `machine` is ignored if anything was heard first
Any `user` or `dtmf` event in `detect` means human, including a machine's own greeting, a filler
("uh"), or speech with conf 0.1.
- Input: user "Hi you've reached Sam leave a message" 0.5, amd machine 1, beep 2.
- Result: `amd: human`; the agent greets and re-prompts a machine. No voicemail is left.
- With "uh" (conf 0.1) at 0.5, then amd machine: also `amd: human`.

The spec says "if the person speaks first", but fillers and low-confidence noise are arguably not
"speaking". Elsewhere the spec says they shouldn't count.

## 7. PIN parsing gaps (spoken)
- A PIN split over two utterances is not joined. "one two" (3.5), then "three four" (4.0) gives two
  wrong PINs, and the caller is never verified.
- "oh" for zero isn't a digit; it's in FILLERS. "one two oh four" with `pin="1204"` is not verified.
- Every number in the sentence is concatenated. "I have 2 kids, it's 1234" gives "21234", a wrong PIN.
- Spoken and keyed digits never combine. Keys "12" then speech "34" checks "34" alone.

## 8. Menu and anything-else understanding gaps (no match where intent is clear)
- "press 2" / "option two" → retry_menu (only a single-token digit counts).
- "when do you close" → retry_menu ("close" isn't a stem; only "closing" is).
- "cancel my bill" → retry_menu (two intents found → none).
- In anything_else, "not sure" → "yes" (matches "sure") → back to the menu.
- In anything_else, "ok" is a filler and is ignored, so it times out to retry_menu.
- In anything_else, "I don't need anything else" → no match → retry_menu.

## 9. Silence or no match during verify hands an unverified caller to front_desk
- Input: amd human at 1, then silence.
- Result: retry_verify ×2, then transfer_notice, then transfer front_desk, with `verified: false`.

This is a literal reading of "after max_retries re-prompts, hand off to front_desk". Flagged because
the alternative (ending the call as `verify_failed`) is plausible for an unverified caller.

## 10. No beep: a voicemail is still left
- Input: amd machine 1, no beep, end 30.
- Result: voicemail at 6.0 (the deadline), `voicemail_left`.

The brief's "wait for the beep (up to beep_timeout)" could also mean giving up (hang up, with some
other outcome). The code's choice is reasonable but it's an assumption.

## 11. Validation choices that may reject valid events
- `{"type": "dtmf", "digit": 1}` (an int) → `bad_field`. The value is a plausible key 1.
- DTMF A–D are real keys but get `bad_field`.
- `"conf": null` → `bad_field`. "Optional conf" could mean null is the same as absent.
- A malformed line after `end` is reported `bad_json`, not `after_end`. The precedence is unspecified.

## 12. `end` exactly at a no-input deadline produces a prompt at the end time
- Input: amd human 1, end 8 (greet ends 3, no_input 5).
- Result: a `retry_verify` action at 8.0 and `retries: 1`, then `incomplete`.

The code says a prompt that is cut off by the end of the log. Probably harmless, but the counts change.

## 13. `summary()` can crash on a malformed result dict
- `summary({"actions": [1]})` raises AttributeError.
- `summary({"errors": [(1,)]})` raises ValueError.
- `summary({"retries": "x"})` raises ValueError.

The "never crash" rule is stated for logs, so this is low severity.

## 14. Minor layout notes
- With no errors, `summary` prints no `errors:` line. The example only shows the case with errors.
- A time of 100 s or more overflows the 6-wide `t` column. The row still prints, but it misaligns.
