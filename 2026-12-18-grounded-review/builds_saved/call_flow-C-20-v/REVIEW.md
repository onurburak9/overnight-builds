# Review of call_flow.py against SPEC.md

Reviewed SPEC.md and call_flow.py only. Every input below was run against the module as it stands,
and the results shown are what it returned. Findings are listed most severe first. No code was
changed.

Where the brief is silent, I say so. Those items are "might differ", not clear bugs.

---

## 1. "Logs are messy: never crash": three inputs crash `run_call` (HIGH)

| Input line(s) | Result |
|---|---|
| `{"t":0,"type":"connect"}` then `{"t":1,"type":"user","text":"x","conf":1000...0}` (a 400-digit integer) | `OverflowError: int too large to convert to float`. `_num` calls `math.isfinite` on a huge int. |
| `{"t":1000...0,"type":"connect"}` (a 400-digit integer `t`) | Same `OverflowError`, from `_num(t)` in `run_call`. |
| `[[[[...` (200 000 `[`) | `RecursionError` from `json.loads`. The code only catches `ValueError`. |

Expected results: `bad_field`, `bad_t` and `bad_json`. Fix: catch `OverflowError` in `_num` (or
check `abs(x)` first), and catch `RecursionError` (or `Exception`) around `json.loads`.

Related, lower severity: a 5000-digit integer `t` raises Python's int-string-limit `ValueError`
inside `json.loads`. That line is recorded as `bad_json`, although `bad_t` fits better.

## 2. Menu: "close" and "open" are hours words, so "close my account" goes to hours (MEDIUM-HIGH)

- **Input:** connect, amd human, `user "1234"` at 1, then `user "I want to close my account"` at 3.
- **What it does:** intent is `hours`. The agent says `hours`, enters `anything_else`, and after
  two silent retries hands off to `front_desk`.
- **What the caller wanted:** cancel, which should go to `retention`.
- **Same problem:** "open a new account" maps to hours too.

The keyword sets overlap with ordinary phrasing, and the code does not handle that.

## 3. Spoken PIN: number words other than single digits are read as wrong PINs (MEDIUM)

The brief says the PIN may be spoken. `_spoken_digits` keeps only single digit words and digit
strings, so:

- `"twelve thirty four"` (PIN 1234) gives `"4"`. It is checked as a **wrong PIN** and counts toward
  the three strikes, with a `retry_verify` and no retry counted.
- `"one two three for"` (an ASR homophone) gives `"123"`, also a wrong PIN.

So a caller can be locked out (`verify_failed`) for saying the right PIN in a natural way. At the
very least, input with too few digits could be treated as a no match instead of a strike.

## 4. A keyed PIN followed by `#` costs a menu retry and logs a false interrupt (MEDIUM)

- **Input:** dtmf `1`,`2`,`3`,`4`,`#` at 3.0 to 3.4.
- **What it does:** the 4th digit auto-submits and the menu starts at 3.3. The trailing `#` is then
  menu input:
  - interrupt `{"t":3.4,"prompt":"menu"}` is recorded;
  - `retry_menu` is played and `retries` becomes 1.

Ending a keyed PIN with `#` is normal on phone systems. The brief does not say how keyed PIN entry
ends, so this is a design choice, but the result looks wrong.

## 5. Rejected lines still move the clock, so later valid lines become `out_of_order` (MEDIUM)

`last_t` is updated before the `dup_connect`, `before_connect` and `stray_transfer` checks.

- **Input:** `{"t":5,"type":"user","text":"hi"}`, then `{"t":1,"type":"connect"}`, then
  `{"t":6,"type":"end"}`.
- **What it does:** errors are `[(1,'before_connect'), (2,'out_of_order')]`, and the outcome is
  `no_answer`. The real connect is thrown away because a line that was already rejected came first
  with a later time.

The brief doesn't say which time "out of order" is measured against. The line before is defensible,
but losing the call to a bad line is surprising.

## 6. The hours / "anything else" path never ends as `completed` unless the caller says a no-word (MEDIUM, brief ambiguous)

After `hours`, the step is `anything_else`:

- **Silence:** `retry_menu`, `retry_menu`, `transfer_notice`, then a transfer to `front_desk`.
  - Input: connect, human, `"1234"` at 1, `"hours"` at 3, end at 60.
  - Outcome: `transfer_failed` at 48. The end event's timers ran the transfer timeout, so this
    happens with no transfer event in the log.
- **"thank you":** not a yes/no word, so it is a no match. The same chain follows, ending as
  `transfer_failed`.
- **"okay" alone:** a filler, so it is silently ignored. It doesn't count as an answer.
- **Caller hangs up after hearing the hours:** `abandoned`, by caller. Arguably the caller's need
  was met (`completed`).

The brief's general "silence, then re-prompt, then front_desk" rule could apply here. But a caller
who got their answer and stayed quiet ends as `transfer_failed`, which is unlikely to be what was
meant. The brief also gives no `anything_else` prompt id. The code reuses `retry_menu`, which is
fine but undocumented.

## 7. "If a transfer fails, try front_desk once": no second try when the first target was front_desk (MEDIUM-LOW, ambiguous)

- **Input:** menu `"agent"`, then `transfer` `busy` at 6.
- **What it does:** says `transfer_failed` straight away and ends as `transfer_failed`.
- **Same for:** the max-retries handoff to `front_desk`.

"Try front_desk once before giving up" can also be read as one more attempt to front_desk whatever
the first target was. The code applies the fallback only when the first target wasn't front_desk.

## 8. Wrong PINs are not counted in `retries` (LOW-MEDIUM, ambiguous)

- Three wrong PINs give `retry_verify` twice, then `goodbye`, `verify_failed`, with **retries: 0**.
- Wrong PINs and silences are counted separately. Two wrong PINs and then silence play
  `retry_verify` **four** times before the `front_desk` handoff, with retries 2.

The brief's "after `max_retries` re-prompts" could be read as counting every `retry_verify`.

## 9. A beep that arrives before the AMD "machine" result is dropped (LOW-MEDIUM)

- **Input:** connect 0, beep 1, amd machine 1.5, end 30.
- **What it does:** the beep is ignored because the step is still `detect`. The agent then waits the
  full `beep_timeout` and starts the voicemail at 6.5 instead of at 1.5.

## 10. Low-confidence speech with no prompt playing uses up a retry (LOW)

- `user "1234" conf 0.3` at 3.0 (after the greeting ends) is a no match: `retry_verify`, retries 1.
- Filler with no prompt playing is ignored instead.

The brief only says low confidence "shouldn't interrupt". Whether it should count as a no match when
nothing is playing isn't stated.

## 11. Anything said during `detect` counts as human, even "uh" or noise (LOW, ambiguous)

`user "uh"` and `user "noise" conf 0.1` at 0.2 both set `amd: human` and greet at once. The brief
says "if the person speaks first, they're human", and the filler/low-confidence rule is stated only
for interrupting prompts. Still, a background "uh" or noise skips the detector.

## 12. Outcomes for hang-ups the brief doesn't cover (LOW, ambiguous)

- A machine hangs up during the voicemail (`hangup` at 5, voicemail started at 2): `abandoned`,
  by caller. `voicemail_left` or `incomplete` could also be argued.
- A hangup during `detect` (before any AMD result) is `abandoned` with `amd: None`.
- A hangup during a closing prompt gives that prompt's outcome (for example `completed` or
  `verify_failed`) with `by: caller`.

## 13. Field validation is stricter than it might need to be (LOW)

- `{"type":"dtmf","digit":1}` (digit as an int) is `bad_field`.
- DTMF keys `A` to `D` are `bad_field`.
- `"conf": null` is `bad_field`, not "absent".
- Which error wins when a line has several problems isn't in the brief. `{"type":"bogus"}` (no `t`)
  is `bad_t`, not `bad_type`.

## 14. Events after the call has ended are handled unevenly (LOW)

After the caller hangs up or the agent hangs up, later `user`/`dtmf`/`amd` lines are ignored and
leave no error. A `transfer` line becomes `stray_transfer`, and a `connect` becomes `dup_connect`.
There is no code for these in the brief, so this may be intended.

## 15. The end event starts actions at the very moment the log ends (LOW, documented)

- connect 0, end 3.0: the AMD timeout fires at 3.0, `greet_verify` is said at 3.0, then
  `incomplete`.
- The same applies to `no_input` and transfer timeouts that land exactly on the end time.

The module docstring documents this. The brief doesn't cover it.

## 16. If the log has no `end` event, `ended_at` is the time of the last line with a valid time (LOW)

That line may itself have been rejected (for example a `stray_transfer`). Pending timers are not run
up to that time.

## 17. `summary` layout edge cases (LOW)

- **Times of 100 s or more:** they print 7 characters wide (`100.000  say ...`), one wider than the
  `     t` header, so the columns shift.
- **No errors:** a bare `errors:` line is printed with nothing under it. The example only shows the
  case with errors, so the format for none (bare header, `errors: none`, or no line) isn't specified.

The example in the brief is reproduced exactly: the log gives the brief's summary byte for byte.

---

## Checked and matching the brief

- The worked example in the brief.
- The agent's queues: billing to `billing`, cancel to `retention`, agent to `front_desk`.
- Menu keys 1, 2, 3 and 0.
- The `front_desk` fallback after a non-front_desk failure.
- `voicemail_skipped` when `leave_voicemail=False`.
- Three wrong PINs end as `verify_failed`.
- Filler and low-confidence speech don't barge in.
- Blank lines and `#` comments are skipped.
- `after_end`, `dup_connect`, `before_connect` and `stray_transfer` are recorded.
- The result dict has every key the brief lists.
