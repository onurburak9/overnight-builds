# Review of call_flow.py against SPEC.md

Read only SPEC.md and call_flow.py, then ran probe inputs (`python3 -I`, nothing saved). The spec's
summary example comes out exactly as the spec shows it: connect 0, amd human 1.0, DTMF 1/2/3/4 at
1.2-2.5, bad line 4, "billing please" 3.5, transfer failed 6.0, answered 9.0.

Findings are listed most severe first. "Ambiguous" means the brief does not decide the point and the
code made a choice that someone should confirm.

## 1. Crash on a huge integer `t` or `conf` (breaks "never crash")
`_is_num` calls `math.isfinite`, which raises `OverflowError` for an int too big for a float.
- `{"t": 1000…000 (401 digits), "type": "connect"}` gives `OverflowError: int too large to convert to float`.
- `{"t":0.5,"type":"user","text":"hi","conf": 10**400}` crashes the same way.
These lines should be recorded as `bad_t` / `bad_field`.

## 2. Rejected lines still move the clock, so a later good `connect` becomes `out_of_order`
`last_t` is set before the `before_connect`, `dup_connect` and `stray_transfer` checks. A line the
code rejects still raises the bar for the next line.
- `{"t":10,"type":"user","text":"hi"}`, `{"t":5,"type":"connect"}`, `{"t":6,"type":"amd","result":"human"}`, `{"t":20,"type":"end"}`
  gives errors `[(1,before_connect),(2,out_of_order),(3,out_of_order)]` and outcome `no_answer`.
  The call did connect at 5.

## 3. Filler or low-confidence speech counts as "the person spoke first"
In `detect`, any `user` or `dtmf` event sets `amd = "human"`, and the filler and confidence checks are
skipped. The brief says "uh" and low-confidence speech shouldn't interrupt. By the same reasoning
they probably shouldn't count as speech for detection either.
- `connect 0`, `user "uh" conf 0.2 @0.5`, `amd machine @1` gives `amd: human` and steps
  `detect, verify, …`. The machine result is then ignored, and no voicemail is left.

## 4. Re-prompts after a wrong PIN are not counted in `retries` (ambiguous)
`submit_pin` calls `say("retry_verify")` directly, without going through `no_match`.
- Wrong PINs "1111", "2222", "3333" give `verify_failed` with `retries: 0`, even though `retry_verify`
  was said twice.
These re-prompts also don't count toward `max_retries`. That may be intended (the PIN has its own
3-strike rule), but the brief doesn't say.

## 5. Any non-PIN speech during the greeting is a failed attempt and an interrupt
- `user "hello?" @1.0` while `greet_verify` plays (0.5-2.5) records an interrupt and says
  `retry_verify` at 1.0, using up one retry. A caller saying hello over the greeting is common.

## 6. Spoken PIN parsing turns partial or unrelated numbers into wrong PINs
`_digits` collects every digit in the utterance. Any non-empty result is submitted as a PIN and
counts toward the three strikes.
- "one two three for" gives "123", so it is a wrong PIN ("for"/"to"/"won" homophones are not handled).
- "I have 2 kids" gives "2", also a wrong PIN.

## 7. Intent matching: the first matching word wins, which misreads common phrases
- In `anything_else`, "yes billing please" returns to the menu instead of going to billing, because
  "yes" comes first.
- In the menu, "I can't open my bill" goes to hours, because "open" comes before "bill".
- In the menu, "option one" doesn't match: a spoken digit only counts when it is the only remaining token.

## 8. Low confidence in `anything_else` is handled differently from silence
- After `hours`, low-confidence speech ("mumble", conf 0.1) goes back to `menu`, which can then lead
  through `retry_menu` to a `front_desk` handoff. Silence in the same state ends the call with
  `goodbye` and outcome `completed`. Unclear speech also goes back to the menu, and that state never
  re-prompts. Ambiguous, but the two paths are inconsistent.

## 9. The closing prompt finishes past the end of the log (ambiguous)
`close_log` always fires the `closing` timer.
- `goodbye` said at 9.0 and `end` at 9.5 give `ended_at: 11.0` and a hangup action at 11.0, which is
  later than the log's end. In every other state, a log that ends mid-timer gives `incomplete` at the end time.

## 10. Talking over non-input prompts is ignored completely (ambiguous)
The brief says "the caller can talk over them" (prompts). The code only treats the five input
prompts as interruptible. Input during `transfer_notice`, `goodbye`, `transfer_failed` or
`voicemail` is dropped: it is not recorded as an interrupt and not acted on.
- `user "wait cancel" @6.5` during `transfer_notice` (6.0-8.0) gives `interrupts: []`, and the transfer goes ahead.

## 11. Whatever the caller says first is thrown away
When speech ends detection, the utterance itself is not processed.
- `user "1234" @0.5` before any AMD result says `greet_verify` and leaves the call unverified.
  It is followed by re-prompts and a `front_desk` handoff.

## 12. Error-code precedence (ambiguous)
- A malformed line after `end` is reported as `bad_json` / `bad_t` / …, not as `after_end`. In
  `[connect 0, end 1, "{bad", user 0.5]` the result is `(3,bad_json)` then `(4,after_end)`.
- `out_of_order` is checked before `before_connect`, `dup_connect` and `stray_transfer`.

## 13. Behaviour the brief leaves open (choices to confirm)
- An AMD timeout or an `unknown` result is treated as human (`amd: "unknown"`, greet).
- When the beep times out, the voicemail is left anyway: `amd machine @1` with no beep gives
  `voicemail` at 6.0 and `voicemail_left` at 18.0.
- A `hangup` during voicemail playback, or during the beep wait, gives `abandoned` with `hung_up_by: caller`.
- A `hangup` during `closing` keeps the planned outcome (e.g. `completed`), sets `by: caller`, and
  adds no agent hangup action.
- Ties: an event exactly at a timer deadline goes first (`advance` is non-inclusive). Timers at
  exactly the `end` time do fire (inclusive).
- With no `end` line, the result is `incomplete` with `ended_at` set to the last event's time.
  `no_answer` needs both an `end` and no connect.
- When a transfer to `front_desk` itself fails, there is no fallback and the call goes straight to
  `transfer_failed` (this reading of "try front_desk once" seems right).
- A late transfer result arriving after the timeout has already started the `front_desk` fallback
  is credited to `front_desk`.

## 14. Validation strictness
- `{"type":"dtmf","digit":1}` (an int, not a string) gives `bad_field`. Messy logs may carry digits as numbers.
- `conf: null` is accepted as missing, `conf` of exactly `min_conf` is not low, and booleans are rejected.
- Second or late `amd`/`beep` events, and `user`/`dtmf`/`amd` events after the call has finished,
  are dropped with no error code. Only `transfer` gets one (`stray_transfer`).

## 15. `summary` layout edge cases
- A time of 100 s or more widens the time column and shifts the other columns:
  `123.500  say       menu`, against a header `     t`.
- The `errors:` header is left out when there are no errors.
- The ` -> queue` suffix appears only when `transferred_to` is set.
- There is no trailing newline.
None of these is shown in the brief.
