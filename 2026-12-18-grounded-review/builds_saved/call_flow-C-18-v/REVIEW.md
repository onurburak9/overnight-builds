# Review of call_flow.py against SPEC.md

Reviewer read only SPEC.md and call_flow.py. Every input below was run against the module
(`python3 -B`, defaults unless stated). Shorthand used in the examples:

- `H` = `{"t":0,"type":"connect"}`, `{"t":1.0,"type":"amd","result":"human"}` (greet_verify plays 1.0-3.0)
- `HV` = `H` + `{"t":3.5,"type":"user","text":"1234"}` (verified, menu plays 3.5-5.5)
- `HH` = `HV` + `{"t":6,"type":"dtmf","digit":"3"}` (hours plays 6.0-8.0, step anything_else)
- `M` = `{"t":0,"type":"connect"}`, `{"t":1.0,"type":"amd","result":"machine"}`

What matches: the `summary` example in the spec is reproduced byte for byte from a log that fits it
(connect 0, amd human 1.0, "1234" at 2.5, bad line 4, dtmf 1 at 3.5, busy 6.0, answered 9.0). All
nine error codes are produced; blank lines and `#` comments are skipped and still counted in line
numbers. No crash found on any input tried.

Findings, most severe first.

## 1. Spoken PIN parsing turns a correct PIN into a wrong one (counts toward verify_failed)

Spec: "ask for their 4-digit PIN (spoken or keyed); three wrong PINs end the call."
`_spoken_digits` concatenates every digit and number word in the utterance, and treats "oh" and "o"
as 0.

- `H` + `{"t":3.5,"type":"user","text":"Oh, it's 1234"}` -> entry `01234`, wrong PIN, `retry_verify`.
  Said three times, the call ends `verify_failed`.
- `H` + `{"t":3.5,"type":"user","text":"I have 2 accounts, the pin is 1234"}` -> `21234`, wrong PIN.
- `H` + `"one two"` at 3.5, `"three four"` at 4.5 -> two wrong PINs. Keyed digits are collected
  across events, spoken ones are not, so a PIN spoken in two chunks always fails.

## 2. Any speech, or low-confidence noise, in the middle of a keyed PIN counts as a wrong PIN

`_no_match` treats pending keyed digits as a wrong PIN, and `_verify_input` sends speech without
digits to `_no_match`.

- `H` + dtmf `1` at 3.5, dtmf `2` at 3.6, `{"t":4.0,"type":"user","text":"hang on"}` -> wrong PIN,
  partial entry discarded, `retry_verify` at 4.0.
- `H` + dtmf `1` at 3.5, `{"t":4.0,"type":"user","text":"zzz","conf":0.2}` -> wrong PIN as well,
  though the spec says low-confidence speech should not interrupt.

## 3. Low-confidence speech after a prompt uses up retries and can hand off an unverified caller

Spec: low-confidence speech "shouldn't interrupt". The code ignores it while a prompt plays, but once
the prompt has ended it is a no-match that re-prompts and counts in `retries`.

- `H` + `{"text":"x","conf":0.3}` at 3.5, 6.0 and 8.5 -> `retry_verify`, `retry_verify`, then
  `transfer_notice` and a transfer to `front_desk` at 10.5 with `verified: false`. Three blips of
  line noise send the caller to a person. An alternative reading is to ignore low-confidence speech
  entirely and let the `no_input` timer run.

## 4. Fillers are only recognised as a whole, exact utterance

`FILLERS` is a fixed set of whole strings, so combinations interrupt and count as a no-match.

- `H` + `{"t":1.5,"type":"user","text":"uh ok"}` -> interrupt of `greet_verify` at 1.5, then
  `retry_verify` (retries 1). Same for `"um, um"`, `"okay uh"`, `"uh uh"`.
- Spec: "'uh' / 'ok' ... shouldn't interrupt."

## 5. A late transfer status is credited to the fallback queue

The log's `transfer` event carries no queue, and the timeout fallback starts the next transfer
before the late status arrives.

- `HV` + dtmf `1` at 6 (transfer to `billing` at 8.0), `{"t":29,"type":"transfer","status":"answered"}`
  -> the billing transfer times out at 28.0, `front_desk` starts at 28.0, and the answer at 29.0 gives
  `transferred` to `front_desk`. It may have been billing answering late. Possibly intended, but the
  spec does not say what a status after `transfer_timeout` means.

## 6. `ended_at` can come after the `end` event, and the outcome is claimed for a prompt cut off by the log

At `end`, a pending closing prompt is played out and the agent's hangup is recorded at the prompt's
end time.

- `M` + `{"t":6.0,"type":"end"}` -> voicemail starts at 6.0 (beep timeout), and the result is
  `voicemail_left`, `ended_at: 18.0`, hangup action at 18.0. The log ended at 6.0, the moment the
  voicemail began.
- `HH` + `{"t":9,"type":"user","text":"no"}`, `{"t":9.5,"type":"end"}` -> `completed`,
  `ended_at: 11.0`.
- `incomplete` would be the other reading ("end (end of the log)").

## 7. Transfer fallback when the failed queue is already `front_desk`

Spec: "If a transfer fails, try `front_desk` once before giving up." The code skips the second try
when the failed queue was `front_desk`.

- `HV` + dtmf `0` at 6 (transfer to `front_desk` at 8.0), `{"t":8.5,"type":"transfer","status":"busy"}`
  -> `transfer_failed` at once, with no second `front_desk` attempt. The same applies to every
  `max_retries` hand-off. A reasonable reading, but it is a reading.

## 8. The retry budget is per step, not per call

Spec: "after `max_retries` re-prompts, hand off to `front_desk`". The code resets the budget on
entering each step, so a call can re-prompt 2 x `max_retries` times.

- `H`, silence through `retry_verify` x2, PIN `"1234"` at 15.5, then silence -> `retry_menu` x2 and
  the hand-off at 36.5, with `retries: 4`. Under a per-call reading the first silence in the menu
  would hand off. It is also unclear whether wrong PINs should count as re-prompts. Here they don't:
  `retries` stays 0 after three wrong PINs.

## 9. Menu speech matching misses common phrasings and takes the first keyword

- `HV` + `{"t":6,"type":"user","text":"press 1"}` (or `"option two"`, `"1 please"`) -> no match. A
  digit is only taken when it is the whole utterance.
- `HV` + `"I want my account cancelled"` (or `"canceled"`) -> no match. Only `cancel`,
  `cancellation`, `cancelling` and `canceling` are listed.
- `HV` + `"can someone tell me your hours"` -> `agent` (`someone` comes first), so the caller goes to
  `front_desk` instead of hearing the hours.
- Negation is ignored: `"I don't want to cancel"` -> `retention`.

## 10. "Anything else" answers are misread

- `HH` + `{"t":9,"type":"user","text":"no, I don't need billing"}` -> transfer to `billing`. Menu
  keywords are checked before "no".
- `HH` + `"thank you"` / `"thanks"` -> no-match, `retry_menu`, and after two more silences a
  hand-off to `front_desk`, instead of `goodbye` / `completed`.
- A no-match here switches the step to `menu` (steps become `..., anything_else, menu`) with
  `retry_menu`. The spec has no anything-else retry prompt, so this is plausible, but it is a choice.

## 11. A beep logged before the AMD result is lost

- `{"t":0,"type":"connect"}`, `{"t":0.8,"type":"beep"}`, `{"t":1.0,"type":"amd","result":"machine"}`
  -> the beep is ignored in `detect`. The agent waits the full `beep_timeout` and starts the voicemail
  at 6.0 instead of 1.0.

## 12. Voicemail edge cases the spec leaves open

- No beep within `beep_timeout` -> the voicemail is left anyway (`M` + end at 30 -> `voicemail_left`).
  The spec could also be read as "give up" (`voicemail_skipped` or `no_answer`).
- The machine hangs up mid-voicemail: `M` + beep 2, hangup 5 -> `voicemail_left`,
  `hung_up_by: caller`, though only 3 of the 12 s were played.
- Hangup before the beep: `M` + hangup 2 -> `abandoned`, `amd: machine`.

## 13. Detection: fillers make the caller human, and early input is dropped

- `connect 0`, `{"t":0.5,"type":"user","text":"uh"}` -> `amd: human`. The spec says only that "if the
  person speaks first, they're human". Whether "uh" counts is open. Low-confidence speech does not
  count.
- `connect 0`, `{"t":0.5,"type":"dtmf","digit":"1"}` -> human, but the digit is not kept as the first
  PIN digit. Speech that decides "human" is likewise not used as input.
- AMD `unknown`, or no result by `amd_timeout`, is treated as human with `amd: "unknown"`. The spec
  doesn't say.

## 14. Verify-step choices the spec leaves open

- Speech with no digits (`"I forgot"`) is a no-match (counts in `retries`), not a wrong PIN.
- Silence in verify leads, after `max_retries`, to a hand-off to `front_desk` with
  `verified: false`. That follows the generic retry rule, but you may not want unverified callers
  routed on.
- `pin=123` (an int) becomes `"123"`, so the caller's `"0123"` is wrong. A `pin` that is not 4 digits
  long can never match a keyed entry without `#`.

## 15. Error-code labelling and precedence

- `{"t":1e400...}` written as a huge integer (`"t": 10**400` in JSON) -> `bad_field`, not `bad_t`.
  `math.isfinite` raises OverflowError, and the catch-all handler labels every unexpected exception
  `bad_field`.
- Valid JSON that is not an object (`[1,2]`, `5`) -> `bad_json`. That is defensible, but another
  reader might pick `bad_type`.
- Validation runs before the sequence checks, so a malformed line after `end` gets `bad_field`, not
  `after_end`. An out-of-order `end` (`H` + end at 0.5) is rejected and the log carries on.
- After the call is over (for example after a caller hangup), a `transfer` event gets
  `stray_transfer`, but `user`/`dtmf`/`hangup`/`amd` events are accepted silently. The rule is
  inconsistent, though harmless.

## 16. Ties at the same timestamp

- `HH` + "no" at 9 (goodbye 9.0-11.0), `{"t":11,"type":"hangup"}` -> the caller hangup wins at exactly
  the prompt's end, so no agent `hangup` action is recorded. An input at exactly a `no_input`
  deadline also beats the timer. Both are documented in the module docstring, but the spec says
  nothing about them.

## 17. A log without `end`

- `[{"t":0,"type":"connect"}]` -> `incomplete`, `ended_at: 0.0`, and the AMD timer never fires. A
  plausible reading.

## 18. `summary` details outside the example

- `-> queue` is shown only for `transferred`, and not for `transfer_failed`.
- A `hangup` row has an empty detail column (trailing spaces stripped).
- `None` values print as `-`.
- `summary` assumes a well-formed result dict. A malformed `errors` entry would raise. The "never
  crash" rule is stated for logs only.
