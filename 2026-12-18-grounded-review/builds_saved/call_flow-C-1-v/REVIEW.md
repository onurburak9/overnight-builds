# Review of call_flow.py against SPEC.md

I read only SPEC.md and call_flow.py and changed no code. Every input below was run against the module with `python3 -I`. `J(...)` means one JSON line; `C` = `{"t":0,"type":"connect"}`; `H` = `{"t":0.5,"type":"amd","result":"human"}`; defaults are used unless a parameter is named.

The worked example in the brief can be rebuilt exactly (connect 0, amd human 1.0, DTMF 1-2-3-4 at 2.0/2.2/2.4/2.5 with a bad line 4, DTMF 1 at 3.5, transfer busy 6.0, answered 9.0). `summary` prints the brief's text character for character.

Findings, most severe first.

## 1. Crash on a huge integer `t` or `conf` (breaks "never crash")
`_num` calls `math.isfinite` on ints, and that raises `OverflowError` for ints too large for a float.
- `[C, '{"t":1' + '0'*400 + ',"type":"end"}']` -> `OverflowError: int too large to convert to float`.
- `[C, '{"t":1,"type":"user","text":"hi","conf":1' + '0'*400 + '}']` -> same crash.
These lines should be `bad_t` and `bad_field`.

## 2. A rejected `stray_transfer` line still moves the clock
For a `transfer` line, `fire_timers(t)` runs before the stray check. If the line is then rejected, the timers have already fired up to its `t`, but `last_t` is not updated. Later lines with smaller times are accepted and run "in the past", so the actions end up out of time order.
- `[C, H, J(t=20,transfer,answered), J(t=8,user,"1234"), end 30]` gives actions `0.5 greet_verify, 7.5 retry_verify, 14.5 retry_verify, 8 menu, 15 retry_menu, ...` and errors `[(3,'stray_transfer')]`.
A rejected line should have no effect on the call. Either fire no timers for it, or treat its `t` as the new `last_t`.

## 3. A transfer status at the same instant as the transfer is called "stray"
The notice timer fires only for deadlines strictly earlier than the event (`dl < t`). So a status line exactly at the moment the transfer starts arrives while `transfer_queue` is still None.
- `[C, H, user "1234" @3, dtmf "1" @6, transfer answered @8, end 40]`: the notice runs 6-8, so the transfer to billing starts at 8.0 and the "answered" line at 8 is rejected as `stray_transfer`. The call then times out to front_desk and ends `incomplete`. One would expect `transferred -> billing`.
This also contradicts the module's own rule that "an event exactly at a deadline wins the tie".

## 4. Terminal prompts record a hangup that never happened
`goodbye`, `voicemail` and `transfer_failed` call `finish()` when the prompt starts, and every later event is silently dropped.
- **Caller hangs up during goodbye.** Hours flow, then "no thanks" at 9 (goodbye runs 9-11), then caller `hangup` at 9.5. Result: `completed`, `ended_at 11.0`, `hung_up_by agent`, plus a hangup action at 11.0. The caller actually ended the call at 9.5.
- **Log ends mid-prompt.** In the same flow with `end` at 9.5, `ended_at` is 11.0, which is after the end of the log.
- **Voicemail.** A machine hangup during a 12 s voicemail is ignored in the same way.
The brief does say hangup means "the caller hung up". Keeping the outcome is defensible, but `ended_at`, `hung_up_by` and the agent hangup action should reflect the caller's hangup, or at least be capped at the log's end.

## 5. The verify step can re-prompt far more than `max_retries` times
Wrong PINs count toward the 3-wrong-PIN limit only. Silence and no-match count toward `max_retries` only. The two never add up.
- `[C, H, user "1111" @3, user "2222" @6, then silence, end 200]` gives `greet_verify`, then `retry_verify` 4 times (`retries: 4` with `max_retries=2`), then a transfer to front_desk, then `transfer_failed`.
Also, hitting the `max_retries` limit in verify hands an unverified caller to front_desk. The brief's "after max_retries re-prompts, hand off to front_desk" may mean that, but it is a security-relevant call. It should be confirmed.

## 6. Silence after "hours" ends the call as `completed` instead of re-prompting
`on_silence` in `anything_else` goes straight to goodbye. The brief says "On silence (no_input after a prompt) or no match, re-prompt".
- `[C, H, user "1234" @3, dtmf "3" @6, end 30]` -> `greet_verify, menu, hours, goodbye, hangup`, outcome `completed`, `retries: 0`.
No-match in the same step does re-prompt (`retry_menu`), so the step handles silence and no-match differently. This is plausible as a design, but it contradicts the brief's literal rule.

## 7. A failed transfer to front_desk does not try front_desk again
"If a transfer fails, try front_desk once before giving up." When the first queue is already front_desk (agent option, or the retry hand-off), `tried_fallback` is set and the first failure gives up at once.
- `[C, H, "1234" @3, dtmf "0" @6, transfer busy @9, end 40]` -> a single transfer to front_desk, then `transfer_failed`.
The brief doesn't say which reading is meant, so this is ambiguous; the module picks "no second try".

## 8. A beep before the AMD result is thrown away, which delays the voicemail
`on_beep` is ignored during `detect`. After `amd: machine`, a fresh `beep_timeout` starts.
- `[C, beep @1, amd machine @1.5, end 30]`: the voicemail starts at 6.5 instead of 1.5 (or 1.0).

## 9. Backchannels barge in and use up a retry
Only the listed fillers (uh/um/ok/okay/mm/mhm...) are ignored. "yeah", "uh huh" and "right" all interrupt.
- `[C, H, user "yeah" @1, user "uh huh" @1.5]` -> two interrupts and `retries: 2` (two `retry_verify`).
The brief only names "uh" / "ok", so this is defensible, but a real caller would see it as wrong.

## 10. A filler "oh" is read as the digit 0 in a PIN
`NUMBER_WORDS["oh"] = "0"`.
- `user "Oh, it's 1234"` -> the digits are "01234", the PIN is wrong, and the agent says `retry_verify`.
- Homophones such as "for", "to" and "won" are not mapped, and grouped numbers ("twelve thirty four") give no digits at all, so they count as a no-match.

## 11. Any user event during detection makes the call human
This includes empty text and very low confidence.
- `[C, user "" conf 0.05 @0.2, amd machine @0.6]` -> `amd: human`, and the machine result is ignored.
The brief's "if the person speaks first" arguably excludes noise and filler. The same filler/low-confidence rule used for barge-in would fit here.

## 12. Menu and "anything else" matching are loose
- **Earliest keyword wins, with no negation.** "I don't want to cancel, just billing" -> retention.
- **In anything_else, any NO word beats any YES word.** "no, I need more help" -> goodbye (`completed`), and "not done yet, one more thing" -> goodbye.
- **Digit words count only when the reply is two tokens or fewer.** "option one please" -> no match.
- **"open" maps to hours.** "I want to open an account" -> hours.

## 13. Messy-but-meaningful lines are rejected
- `"conf": null` -> `bad_field`. One could read null as "no confidence given".
- `"digit": 1` (an int) -> `bad_field`.
- A UTF-8 BOM on the first line (the connect) -> `bad_json`. Every later event then becomes `before_connect`, and the call ends `no_answer`.
All of these match the letter of the brief, but they may be stricter than intended for "messy logs".

## 14. Error precedence and silent drops (ambiguous)
- **Validation before after_end.** A malformed line after `end` is reported as `bad_json` or `bad_type`, not `after_end`.
- **out_of_order before before_connect.** A line that is both is reported as `out_of_order`.
- **Silent drops after the call ends.** Events after the call has finished (for example a DTMF after the goodbye hangup) are dropped with no error, while a `transfer` in the same place gets `stray_transfer`.

## 15. A log with no `end` line
Pending timers never fire, and `ended_at` is the time of the last accepted event, with outcome `incomplete`. With an `end`, timers up to `end.t` do fire. This is reasonable, but the brief doesn't cover it.

## 16. summary / output format details
- **Wide times break the columns.** `%6.3f` is 7 characters from t = 100 s on (`105.500  say ...`), so the rows no longer line up under the header. Long calls (a 20 s transfer timeout, a 12 s voicemail, retries) easily get there.
- **No errors section when there are no errors.** The `errors:` line is omitted. The brief's example only shows the case with errors, so it doesn't say which is right.
- **Integer log times stay integers.** They come through unchanged into `actions`, `interrupts` and `ended_at` (`{"t": 2, ...}` rather than `2.0`). This is equal in Python but differs in JSON.

## 17. Robustness outside the log
- **A whole log string is read one character at a time.** If `lines` is passed as one multi-line string, every character becomes a line (`bad_json` x N). It doesn't crash.
- **Parameters are not validated.** For example `max_retries=None` raises `TypeError` at the first retry. "Never crash" is stated for logs, so this is low priority.
