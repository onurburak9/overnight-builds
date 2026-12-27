# Review: call_flow.py against SPEC.md

Reviewed SPEC.md and call_flow.py only. Every case below was run against the module
(`python3 -I`, inline probes; no code changed). Logs are written as `t type field`, one event per
line, all JSON. "Base" means `0 connect`, `0 amd human`, `3 user "1234"` (verified, menu at 3.0).

The worked example in the brief reproduces exactly: the `summary` output matches the sample
character for character, so the layout clause is met.

Ordered most severe first.

## 1. A rejected `stray_transfer` line still moves the clock and can wreck the call (high)

Clause: "Logs are messy: never crash; record bad lines as (line_number, code)". A bad line should
be recorded and skipped. But `run_call` calls `call.advance(t)` before it checks for a stray
transfer, so every agent timer up to the bad line's time fires. `last_t` is not updated, so the
lines after it are not `out_of_order`, yet they reach a call that has already ended.

Input: `0 connect`, `0 amd human`, `100 transfer answered` (stray), `1.5 dtmf 1`, `1.6 dtmf 2`,
`1.7 dtmf 3`, `1.8 dtmf 4`, `200 end`.
Got: `outcome: transfer_failed`, `verified: False`, steps `detect, verify, transfer`. Two silences,
a hand-off to front_desk, a timeout and a goodbye all ran "inside" the rejected line. The valid PIN
at 1.5-1.8 is then silently ignored.
Expected: error `(3, stray_transfer)`, and the PIN verifies at 1.8 as if line 3 were absent.

## 2. `run_call` crashes on input that is not iterable (high, "never crash")

Clause: "never crash". `run_call(5)`, `run_call(3.2)` and `run_call(object())` raise
`TypeError: ... object is not iterable`. `enumerate(lines)` is outside the try block. The brief
says `lines` is a list of strings, so this is out of contract, but "never crash" is stated with no
exception.

## 3. Any speech during detection makes the call "human", fillers and noise included (medium)

Clause: "if the person speaks first, they're human"; "uh"/"ok" or low-confidence speech "shouldn't
interrupt". `on_user` in the `detect` state skips the filler and confidence checks that the rest of
the code applies.

Input: `0 connect`, `0.5 user "uh" conf 0.1`, `1 amd machine`, `30 end`.
Got: `amd: human`. The agent greets and asks a machine for a PIN, and the later `machine` result is
ignored. Outcome `incomplete`, no voicemail.
Expected (likely): a filler at conf 0.1 is not "the person speaking". Wait for AMD, which says
machine, then wait for the beep and leave a voicemail.

## 4. What the caller says first is thrown away (medium)

Same clause. The speech that proves the caller is human only starts the greeting. Its content is
never parsed.

Input: `0 connect`, `0.5 user "hi my pin is 1234"`, `20 end`.
Got: greet_verify at 0.5, then two retry_verify on silence, `verified: False`, `retries: 2`.
Expected (arguable): either accept the PIN, or at least say in the docs that it is dropped. The
brief does not settle this.

## 5. Menu keyword matching sends some requests to the wrong place (medium)

Clause: "a menu: billing, cancel, hours, or an agent". `INTENT_WORDS["hours"]` contains `open`
and `close`, and `_find_intent` takes the first matching word, with no handling of negation.

- `"I want to close my account"` goes to **hours**. A cancel request gets the opening hours,
  then anything_else and goodbye.
- `"open a billing dispute"` goes to **hours**, not billing.
- `"not billing, I want an agent"` goes to **billing**.
- Spoken `"one"` / `"1"` in the menu is a no-match (`retry_menu`). The words for keys 1/2/3/0 are
  not mapped. The brief lists keys only, so this is an open question rather than a bug.

## 6. Hanging up during the voicemail counts as `abandoned` by the caller (medium-low)

Clause: outcomes `voicemail_left` / `abandoned`. Input: `0 connect`, `1 amd machine`, `2 beep`,
`5 hangup`, `30 end`. Got: `abandoned`, `hung_up_by: caller`. An answering machine that cuts the
message short is not a caller abandoning the call. `voicemail_left` (partial) or `incomplete` may be
meant. A hangup during `beep_wait` also reads `abandoned`. The brief does not say.

## 7. A beep that comes before the AMD result is lost (medium-low)

Clause: "For a machine, wait for the beep (up to beep_timeout)". A `beep` event is used only in
`beep_wait`. Input: `0 connect`, `1 beep`, `1.5 amd machine`, `30 end`. Got: the agent waits for
another beep, then starts the voicemail at 6.5 (1.5 + beep_timeout). Expected (likely): the
voicemail starts at 1.5, since the beep was already heard. A beep during `detect` could also be
taken as a sign of a machine.

## 8. With no input in verify, the caller is transferred without ever being verified (medium-low)

Clause: "after max_retries re-prompts, hand off to front_desk" set against "three wrong PINs end
the call". Input: `0 connect`, `0 amd human`, `60 end`. Got: greet_verify, retry_verify x2,
transfer_notice, transfer to front_desk, `verified: False`. This is a literal reading of the brief.
But a caller who stays silent reaches an agent unverified, while one who tries three wrong PINs is
hung up on. Worth confirming with the product owner.

## 9. Wrong PINs are not counted as retries (low)

Clause: "On silence ... or no match, re-prompt ... `retries`". Input: Base, but the PINs are
`3 "1111"`, `6 "2222"`, `9 "3333"`. Got: two `retry_verify` re-prompts, then verify_failed,
`retries: 0`. Whether a wrong PIN is a "no match" re-prompt is left open by the brief. The code
counts them apart (the docstring says so). A wrong PIN and a silence also share no limit, so a
caller can get up to 2 silence re-prompts plus 2 wrong-PIN re-prompts.

## 10. The retry limit resets after "hours" (low)

Clause: "after max_retries re-prompts, hand off". `enter_step("menu")` from anything_else sets
`step_retries` back to 0. Input: Base, `6 "blah"`, `9 "blah"`, `12 dtmf 3`, `15 "blah"`,
`18 "blah"`, `60 end`. Got: four retry_menu re-prompts in the menu before the hand-off
(`retries: 4`). With max_retries=2 a reader may expect the hand-off after the second. Each extra
round needs the caller to choose hours again, so the loop is bounded.

## 11. A failed front_desk transfer is not retried (low)

Clause: "If a transfer fails, try front_desk once before giving up." When the first target is
already front_desk (an agent request, or a retry hand-off), the code gives up straight away.
Input: Base, `6 dtmf 0`, `9 transfer busy`. Got: one transfer to front_desk, then transfer_failed.
"Try front_desk once" could mean one more attempt even then. This is ambiguous, and the code's
reading (no second try of the same queue) is reasonable.

## 12. Error code precedence and edge values (low)

- A huge integer `t` gives `bad_field`, not `bad_t`. For `{"t": 1000...0 (400 digits), "type":
  "end"}`, `math.isfinite` raises OverflowError, and the catch-all records `bad_field`.
- Checks run in a fixed order: validation (bad_json, bad_t, bad_type, bad_field), then after_end,
  out_of_order, before_connect, dup_connect. So a malformed line after `end` is reported as
  `bad_json` / `bad_type` / `bad_field`, not `after_end`, and `{"type":"zzz"}` with no `t` is
  `bad_t`, not `bad_type`. One code per line is fine, but the brief gives no order.
- `t` given as a string (`"1"`) is rejected as `bad_t`, and a numeric dtmf digit (`1`) as
  `bad_field`. This is strict but defensible.
- A line that starts with a UTF-8 BOM (`\ufeff{...}`) is `bad_json`, so a log saved with a BOM
  loses its first event, often `connect`.
- Events after the call has ended but before `end` (for example speech after the agent hung up)
  are dropped with no error. Only transfers get one (`stray_transfer`). That is consistent with the
  code list, but silent.

## 13. Timing edge cases decided by the code, not the brief (low, for awareness)

- An event exactly at a timer deadline wins, but at `end` a timer due at the end time fires
  (inclusive). The rule is asymmetric. It is documented in the module, not in the brief.
- Speech exactly at the prompt's start time is not counted as a barge-in (strict inequality).
- A log with no `end` line ends at its last accepted event. Timers due later never fire, so the
  call is `incomplete` (`0 connect`, `1 amd machine`, `2 beep` gives incomplete at 2.0).
- An `amd unknown` result, or AMD timing out, is treated as human and greeted. That is reasonable,
  but not stated in the brief.

## 14. `summary` crashes on a malformed result dict (low)

`summary({"interrupts": "x"})` raises ValueError, and `summary({"actions": [1]})` raises
AttributeError. "Never crash" is stated only for `run_call`, so this matters only if `summary` is
fed hand-made dicts. Times of 100 s or more widen the `t` column and break the alignment
(`%6.3f`).
