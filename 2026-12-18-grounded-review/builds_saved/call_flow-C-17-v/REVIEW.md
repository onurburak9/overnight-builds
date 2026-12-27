# Review of call_flow.py against SPEC.md

Reviewed clause by clause. Each item gives a concrete input and what the code does. Every result
below was reproduced with `run_call` (defaults unless stated). Most severe first.

## 1. Crash on a huge integer `t` or `conf`. Breaks "never crash" (high)

`_num()` calls `math.isfinite(x)` on a Python int. JSON integers with more than about 309 digits
parse as int and cannot become a float, so `math.isfinite` raises `OverflowError`. Nothing catches it.

- `'{"t": 1' + '0'*400 + ', "type": "connect"}'` raises `OverflowError: int too large to convert to float`
- `{"t":0,"type":"connect"}` then `'{"t":1,"type":"user","text":"hi","conf":1' + '0'*400 + '}'` raises the same error

Expected: a `bad_t` (or `bad_field`) entry for that line, and the replay goes on.

## 2. Menu keywords send callers to the wrong place (medium)

`_menu_intent` takes the first keyword that matches and ignores context.

- "I want to close my account" contains `close`, which is a keyword for `hours`. The agent says
  `hours` and goes to `anything_else`, when the caller clearly wants cancel (`retention`).
- "not billing, I want to cancel" matches `billing` first and transfers to `billing`.
- "is it open"/"opening" is fine, but "open a new account" also maps to `hours`.

## 3. A decided ending keeps playing after the log's `end` (medium, spec unclear)

`flush_agent()` and the inclusive firing at `end` let the goodbye, voicemail or transfer_failed
prompt finish after the log has stopped. So `ended_at` can be later than the `end` event.

- connect 0, amd machine 1, beep 2, end 5: result is `voicemail_left`, `ended_at` 14.0, a hangup action at 14.0
- After hours, user "no" at 4.0, end at 4.5: result is `completed`, `ended_at` 6.0, hangup at 6.0

The spec says `end` is the end of the log, so `ended_at` > `end` is surprising. If this is meant,
the spec should say so. Otherwise these calls could be `incomplete`, or end at `end.t`.

## 4. Silence after the hours prompt ends the call instead of re-prompting (medium, spec unclear)

The spec says: "On silence (no_input after a prompt) ... re-prompt". In `anything_else` the code
treats silence as "no" and closes the call as `completed` with `goodbye`.

- dtmf 3 at 3.5, then nothing until end 30: hours at 3.5, goodbye at 10.5, `completed`, retries 0

That is a reasonable product choice, but it differs from the literal rule.

## 5. Caller hangs up during the voicemail and the outcome is still `voicemail_left` (medium-low)

`leave_vm` sets the outcome when the voicemail starts. A hangup 1 s into a 12 s voicemail
still reports `voicemail_left` (`hung_up_by: caller`).

- connect 0, amd machine 1, beep 2, hangup 3: result is `voicemail_left`, `ended_at` 3.0

`abandoned` or `incomplete` may fit better, since the voicemail was cut off. The spec does not say.

## 6. How retries are counted (medium-low, spec unclear)

- **Wrong PINs:** a wrong PIN re-prompts with `retry_verify`, but `retries` stays the same and it
  does not count toward the `max_retries` handoff. With user "1111" at 3, "2222" at 6, "3333" at 9,
  the agent says `retry_verify` twice, ends `verify_failed`, and reports `retries: 0`.
- **Per step:** the `max_retries` counter resets at each step, while `retries` is the call total.
  Two failed verify attempts, a good PIN, then two failed menu attempts gives `retries: 4` and the
  handoff happens only on the menu's third failure. "After max_retries re-prompts" could also mean
  per call.
- **Unverified handoff:** silence in verify hands off to `front_desk` with `verified: false`.
  This follows the literal rule, but it lets an unverified caller reach an agent.

## 7. A late transfer status goes to the fallback transfer (low-medium, spec unclear)

When no status arrives within `transfer_timeout`, the code starts the `front_desk` fallback. A
status that arrives later is then applied to the fallback.

- dtmf 1 at 3.5: billing transfer at 5.5, then "answered" at 30. The billing timeout fires at
  25.5 and starts front_desk. The answer at 30 is credited to front_desk: `transferred -> front_desk`.

The status event carries no queue, so this is ambiguous. If it belongs to the billing attempt
that was given up, the result is wrong.

## 8. Some transfer statuses are dropped with no error (low)

`finish()` does not clear `transfer_target`. A transfer status that arrives after the caller hung
up passes the `stray_transfer` check, and then the `call.done` skip drops it silently.

- billing transfer at 5.5, hangup at 6, transfer "answered" at 7: no error is recorded

The same happens to any event after the call is over. That is probably fine, but a status for a
call that has ended looks like a `stray_transfer`.

## 9. Filler and low-confidence edge cases (low)

- **"uh huh":** `huh` is not a filler, so "uh huh" during `greet_verify` counts as an interrupt and
  a no-match (`retry_verify` at 1.0).
- **"okay" after hours:** "okay" is ignored as a filler, so a caller saying "okay" to mean yes
  gets a goodbye when the silence timer runs out.
- **Low confidence after a prompt:** low-confidence speech after the prompt has ended triggers an
  immediate re-prompt and counts as a retry. The spec only says it "shouldn't interrupt". Treating
  it like silence (keep waiting) is also a valid reading.

## 10. What counts as "the person speaks first" during detect (low)

- A DTMF key during detect counts as human (dtmf "5" at 1 gives greet at 1.0). The spec only
  mentions speaking.
- A `user` event with empty text `""` also counts as human. A filler or low-confidence event does too.
- A `beep` that arrives before `amd: machine` is ignored. The agent then waits the full
  `beep_timeout` and starts the voicemail at 6.0 instead of right away.
- Speech during the `vm` step (a human after a wrong `machine` result) is ignored.

## 11. Asking for an agent during verify is not honoured (low)

User "agent" during verify is a no-match: two `retry_verify` prompts follow, then a handoff. The
spec does not say whether the menu choices work before the PIN, so this is a choice, not a bug.

## 12. Small format and validation points (low)

- **summary width:** `summary` uses `%6.3f`. A time of 100 s or more prints 7 characters and
  shifts that row's columns (for example `123.000  say ...`). The spec example only shows times
  under 10.
- **Error-code precedence:** a malformed line after `end` is recorded as `bad_json`/`bad_type`
  rather than `after_end`. A connect that is both early and duplicate is `out_of_order`, not
  `dup_connect`. The spec gives no order, so this is reasonable.
- **digit as a number:** `"digit": 1` is `bad_field`. Only one-character strings in `0-9*#` are accepted.
- **conf range:** `conf` outside 0..1 is `bad_field`. The spec gives no range.
- **steps list:** `steps` drops only consecutive repeats. Hours, then "yes", gives
  `[..., "menu", "anything_else", "menu"]`. The spec does not say whether steps are unique.
