# Review of call_flow.py against SPEC.md

I read only SPEC.md and call_flow.py. Every input below was run against the module as it stands,
using the default parameters unless a different one is named. `base` means
`{"t":0,"type":"connect"}` followed by `{"t":1.0,"type":"amd","result":"human"}`, which says
`greet_verify` at 1.0. The findings are ordered from most to least severe.

## High

### 1. Ordinary speech counts as a wrong PIN (spec: "three wrong PINs end the call")
`_digits` maps "oh" and "o" to 0 and "one" to 1. Any utterance that contains one of these words
therefore becomes a PIN attempt.
- Input: `base` + `{"t":4,"type":"user","text":"Oh hello, who is this?"}`. The code reads this as
  PIN "0", counts wrong PIN #1 and says `retry_verify`.
- "hold on one second" counts as a wrong PIN in the same way.
- Three remarks like these end the call as `verify_failed`, though the caller never tried a PIN.
- Speech that is not a PIN attempt should be treated as no match, not as a wrong PIN.

### 2. "close my account" goes to hours, not cancel (spec: cancel goes to `retention`)
MENU_WORDS["hours"] contains "close", "closing" and "open".
- Input: `base`, then `"1234"` at 4, then `"I want to close my account"` at 7.
- Result: the agent says `hours`, then `goodbye`, and the outcome is `completed`. The caller
  should have been transferred to `retention`.
- "I can't open my bill" hits both billing and hours, so the code calls it no match.

### 3. More than `max_retries` re-prompts before the hand-off (spec: "after `max_retries` re-prompts, hand off to `front_desk`")
A wrong PIN says `retry_verify` and raises `retries`, but it does not raise `step_retries`.
- Input: `base`, then `"1111"` at 4, `"2222"` at 7, and silence after that.
- Result: four `retry_verify` prompts (at 4, 7, 14 and 21) before the hand-off at 28. `retries` = 4,
  while `max_retries` = 2.
- With "Oh hello" (finding 1) followed by silence, there are three re-prompts before the hand-off.
- The spec never says whether a wrong-PIN re-prompt counts toward the cap. The result reports it
  as a retry but the cap ignores it, so the two disagree.

## Medium

### 4. Backchannels and empty transcripts barge in (spec: "uh" / "ok" shouldn't interrupt)
The FILLERS set holds "uh-huh" and "uhhuh" but not "uh huh" as two words. "mm hmm" / "mm-hmm" and
"yeah" are missing too. `_is_filler("")` is False.
- Input: `base` + `{"t":1.5,"type":"user","text":"uh huh"}`. This interrupts `greet_verify` and
  says `retry_verify`.
- Input: `{"t":1.5,"type":"user","text":""}`. Same result: an interrupt, then a re-prompt. Text of
  only punctuation, such as "...", behaves the same way.

### 5. Speaking first during detection is sometimes ignored (spec: "if the person speaks first, they're human")
In `detect`, a filler or low-confidence speech is dropped, and the agent waits for the AMD timer.
- Input: connect, then `{"t":1,"type":"user","text":"hello","conf":0.3}`.
- Result: greet at 3.0 and `amd: "unknown"`. The caller should be human, greeted at 1.0.
- An AMD timeout is reported as `amd: "unknown"` and handled as a human. The spec does not say
  what a timeout means, so this is an assumption.

### 6. Caller can't talk over some prompts (spec: "the caller can talk over them")
Input during `transfer_notice`, `goodbye`, `transfer_failed` and `voicemail` is thrown away, and
no interrupt is recorded.
- Input: `base`, `"1234"` at 4, dtmf `1` at 7, then `"wait no, hours"` at 7.5.
- Result: the speech is ignored and the billing transfer goes ahead.
- The spec names no prompt that can't be interrupted. This may be intended, but the spec doesn't
  say so.

### 7. A failed `front_desk` transfer is never tried again (spec: "If a transfer fails, try `front_desk` once before giving up")
- Input: `base`, `"1234"` at 4, dtmf `0` at 7, then `{"t":10,"type":"transfer","status":"busy"}`.
- Result: `transfer_failed` and a hangup right away.
- The spec can be read as "always one more `front_desk` try", which would mean a second try after
  an agent transfer fails. This is ambiguous.

### 8. Outcomes that are open to debate
- **Hours, then the caller hangs up.** Input: menu, dtmf `3` at 7, hangup at 10. The outcome is
  `abandoned`. The caller got what they asked for, so `completed` is arguably right.
- **The machine hangs up during the voicemail.** Input: amd machine at 1, beep at 2, hangup at 8.
  The outcome is `no_answer`, although the `voicemail` prompt was already playing.
  `voicemail_left` is just as plausible.

## Low

### 9. Spoken menu numbers don't select anything
After verifying, the user says `"one"` (or "press 2"). This is no match and leads to
`retry_menu` twice, then a hand-off. Keys 1/2/3/0 work, but the same numbers spoken do not.

### 10. Menu phrases with two intents, or with negation
- "I need a person about my bill" names two intents, so it is no match.
- "don't cancel, I have a billing question" also names two intents, so it is no match.
- "please don't cancel" is read as cancel and goes to `retention`.

### 11. A keyed PIN is always cut at 4 keys
`len(self.keys) >= 4` is fixed rather than `len(pin)`.
- With `pin="12345"`, keys 1-2-3-4 are submitted as a wrong PIN, and the 5 starts a new attempt.
  A 5-digit PIN can never be keyed.
- The spec says the PIN has 4 digits, so this only matters if `pin` is set to some other length.

### 12. Edge cases of a PIN attempt
- "twelve thirty four" contains no digits, so it is no match rather than an attempt.
- A partly keyed PIN (`1`, `2`) followed by silence counts as silence, not as a wrong PIN.
- Keys `12` followed by spoken "34" are read as the spoken attempt "34", which is wrong.

### 13. Wrong error code for huge numbers
`math.isfinite` raises OverflowError on very large ints. The catch-all then records `bad_json`.
- `{"t": 1000…(400 zeros), "type":"connect"}` gives `bad_json`. It should be `bad_t`.
- A user event with `"conf": 1000…0` gives `bad_json`. It should be `bad_field`.
- A huge int `digit` has the same problem.

### 14. Crashes on input that isn't a list
`run_call(5)` raises `TypeError: 'int' object is not iterable`. The spec says "never crash". It
also says `lines` is a list, so this is outside the contract.

### 15. Events after the call is over get no error
- `hangup` at 0 followed by `connect` at 1: the connect is dropped silently with no code, and the
  `amd` at 2 is recorded as `before_connect`.
- User or dtmf events after the agent's hangup are dropped with no code.
- The spec has no code for "after hangup", so this follows the spec as written. It is noted
  because these lines leave no trace in `errors`.

### 16. A late transfer status counts for the wrong target
- Input: billing transfer at 9, which times out at 29 and moves to `front_desk`. Then
  `{"t":29.5,"type":"transfer","status":"answered"}` arrives.
- Result: `transferred -> front_desk`, even if the answer was billing's. The log does not say
  which leg answered, so this is unavoidable, but nothing records it.

### 17. Timing ties are treated differently for `end`
Any other event that arrives exactly at a timeout wins. An `end` at that exact moment fires the
timeout instead.
- Input: greet at 1, then `end` at 8.0.
- Result: a `retry_verify` at 8.0 is recorded before `incomplete`.

### 18. `summary` layout
- Times of 100 s or more print as 7 characters (`100.000`) under `%6.3f`, which pushes the table
  out of line.
- The `errors:` block is left out when there are no errors. The spec's example only shows the case
  with errors, so this is probably fine.
- Apart from these two points, the spec's example reproduces exactly, with every action line and
  header matching. Built from a log of 1.0 greet, "1234" at 2.5, "billing" at 3.5, busy at 6.0 and
  answered at 9.0.
