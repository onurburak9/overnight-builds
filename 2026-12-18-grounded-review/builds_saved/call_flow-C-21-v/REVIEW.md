# Review: call_flow.py against SPEC.md

Reviewer read only SPEC.md and call_flow.py. Every finding was checked by running `run_call` on the
input shown (events written as JSON, one per line, line 1 first). Defaults are used unless stated.
The spec is a short brief, so several items are "might differ": the brief allows more than one
reading and the code picks one. Most severe first.

The spec's own example works. Replaying connect 0 / amd human 1.0 / user "1 2 3 4" 2.5 / `{oops` /
user "billing" 3.5 / transfer busy 6.0 / transfer answered 9.0 / end 9.0 gives exactly the
summary shown in the spec, byte for byte.

## 1. `stray_transfer` is not reported once the call has ended (differs)

Clause: "record bad lines as `(line_number, code)` with codes ... `stray_transfer`".
`feed` returns early on `if self.finished: return` before the transfer check, so any `transfer`
event after the call has ended (but before `end`) is dropped with no error. The same is true for
every other event type, but `transfer` is the one with an error code for exactly this case.

Input: the spec example's first 7 lines, then `{"t":9.5,"type":"transfer","status":"answered"}`,
then `{"t":10,"type":"end"}`.
Got: `errors == [(4, "bad_json")]`. Expected: also `(8, "stray_transfer")`, because no transfer was
pending at 9.5.

## 2. A wrong PIN re-prompts but is not counted as a retry (might differ)

Clauses: "three wrong PINs end the call" and "On silence ... or no match, re-prompt; after
`max_retries` re-prompts, hand off". A wrong PIN plays `retry_verify` but adds nothing to
`retries` and nothing to the per-step retry count. The two counters are fully separate.

Input: connect 0, amd human 1, user "1111" 4, user "2222" 7, user "3333" 10, end 20.
Got: two `retry_verify` prompts, then `goodbye`, outcome `verify_failed`, but `retries == 0`, so
the summary says `retries: 0` after two re-prompts. Also, with `max_retries=2`, two silences plus
two wrong PINs give four `retry_verify` prompts before the call ends. If a wrong PIN is a "no
match", it should count toward `retries` and toward `max_retries`.

## 3. A failed `front_desk` transfer is never retried (might differ)

Clause: "If a transfer fails, try `front_desk` once before giving up." The code skips the retry
when the first target was already `front_desk` (an agent choice, or a hand-off after retries).

Input: connect 0, amd human 1, dtmf 1 2 3 4 at 2.0-2.3, dtmf "0" 3, transfer busy 6, end 20.
Got: one transfer to `front_desk` at 5.0, then `transfer_failed` at 6.0 and hangup at 8.0. A
literal reading tries `front_desk` once more (a second transfer at 6.0) before giving up.

## 4. A spoken PIN split over two utterances counts as two wrong PINs (might differ)

Clause: "ask for their 4-digit PIN (spoken or keyed)". Keyed digits are buffered until 4 arrive,
but each spoken utterance is checked on its own, so any utterance with 1-3 digits is a wrong PIN
at once.

Input: connect 0, amd human 1, user "one two" 4, user "three four" 5, end 20.
Got: two `retry_verify` prompts (wrong PINs 1 and 2), `verified == False`. A caller who pauses
between halves of the PIN is two thirds of the way to `verify_failed`. Spoken and keyed input are
treated differently here; buffering spoken digits like keyed ones would accept this caller.

## 5. No beep within `beep_timeout` still leaves the voicemail (might differ)

Clause: "For a machine, wait for the beep (up to `beep_timeout`) and leave a voicemail". The code
plays the voicemail when the wait runs out, as if the beep had come.

Input: connect 0, amd machine 1, end 30.
Got: `say voicemail` at 6.0, hangup at 18.0, outcome `voicemail_left`. The other reading is that
no beep means no voicemail (for example `voicemail_skipped`, or hang up). The brief does not say;
the code's choice should be confirmed.

## 6. Caller hang-ups take the outcome of whatever was pending (might differ)

Clause: outcomes `abandoned`, `voicemail_left`, `completed`, and so on, with `hung_up_by`.
`hangup` finishes with the pending outcome if a closing prompt is playing, else `abandoned`:

- Machine hangs up mid-voicemail: connect 0, amd machine 1, beep 2, hangup 4, end 30 gives
  `voicemail_left`, `hung_up_by: "caller"`, after only 2 of 12 s of the message.
- Hang-up during detection: connect 0, hangup 1, end 2 gives `abandoned` with `amd: null`.
  `no_answer` is arguably the better fit; the code uses `no_answer` only when there is no
  `connect` at all.
- Hang-up while a transfer rings: connect 0, amd human 1, user "1234" 2, user "cancel" 3,
  hangup 10, end 30 gives `abandoned`, `transferred_to: null`.
- Hang-up during `goodbye` after hours gives `completed` by `caller`.

Each choice is defensible, but none is stated in the brief.

## 7. Low-confidence speech after a prompt counts as a no-match (might differ)

Clause: "'uh' / 'ok' or low-confidence speech shouldn't interrupt." The code ignores both kinds
while a prompt plays. Once the prompt has ended, filler is still ignored, but low-confidence
speech triggers a re-prompt and uses up a retry.

Input: connect 0, amd human 1, user "1234" conf 0.3 at 4, end 20.
Got: `retry_verify` at 4.0, `retries` 1 (and after more silence, a hand-off). If low-confidence
speech should just be ignored, like filler, the re-prompt should come only from the `no_input`
timer at 8.0.

## 8. Error-code precedence (might differ)

Clause: the list of codes. Validation runs `bad_json`, `bad_t`, `bad_type`, `bad_field`, then
`after_end`, `out_of_order`, `before_connect`, `dup_connect`, so a malformed line after `end` gets
the format code and not `after_end`.

Input: connect 0, end 1, `{"t":2,"type":"amd"}`, `{"type":"beep"}`, `{"t":0.5,"type":"beep"}`.
Got: `[(3,"bad_field"), (4,"bad_t"), (5,"after_end")]`. Equally, a line that is both out of order
and before connect is reported as `out_of_order`. This order is one reasonable choice, but the
brief gives none.

## 9. `max_retries` is a budget per step, not per call (might differ)

Clause: "after `max_retries` re-prompts, hand off to `front_desk`". The counter resets on each new
step (verify, menu, anything_else).

Input: connect 0, amd human 1, user "1234" 12 (after one silence), end 40.
Got: `retry_verify`, then `menu`, `retry_menu`, `retry_menu`, then the hand-off: three re-prompts
in all (`retries == 3`) before hand-off with `max_retries=2`. A per-call reading hands off one
re-prompt sooner.

## 10. Detection: any `user` event counts as a human, and its words are dropped (might differ)

Clause: "if the person speaks first, they're human".

- Empty, low-confidence noise counts as a human: connect 0, user "" conf 0.05 at 0.5 gives
  `amd: "human"` and a greeting at 0.5. Filler and low-confidence speech are ignored everywhere
  else.
- The first utterance is not used: connect 0, user "hello 1234" 0.5 gives `greet_verify` at 0.5,
  then the retries; the spoken PIN is ignored. Probably fine, since the PIN has not been asked
  for yet.
- DTMF during detection also counts as a human. This is reasonable, but the brief says "speaks".

## 11. Barge-in is possible only on prompts that listen (might differ)

Clause: "Prompts last `prompt_len`; the caller can talk over them". Input is taken, and
interrupts recorded, only during `greet_verify`, `retry_verify`, `menu`, `retry_menu` and `hours`.
Speech during `transfer_notice`, `goodbye`, `transfer_failed` or `voicemail` is dropped silently,
with no interrupt recorded. Example: say "billing" 0.5 s into `transfer_notice` after choosing
cancel: nothing changes.

## 12. Menu matching edge cases (might differ)

Clause: "a menu: billing, cancel, hours, or an agent (keys 1, 2, 3, 0)".

- Negation is ignored: "I don't want to cancel, I have a billing question" goes to `retention`
  (the earliest keyword wins).
- Spoken numbers do not pick options: user "one" at the menu gives `retry_menu`. Only DTMF keys
  map to options.
- Loose keywords: "open" means hours, so "I want to open an account" plays `hours`. "pay" means
  billing.
- After `hours`, "ok"/"okay" count as filler and are ignored, not taken as yes or no.

## 13. A no-match after `hours` can end in a hand-off where silence would end in goodbye

After `hours`, silence gives `goodbye`/`completed`, but a no-match moves back to step `menu`
with `retry_menu`, and any later silence counts as a menu silence.
Input: connect 0, amd human 1, user "1234" 2, dtmf "3" 5, user "ok" 8, user "what" 9, end 30.
Got: `retry_menu` at 9 and 16, then a `front_desk` transfer at 25. The brief does not cover this.

## 14. Verification: no way out but a PIN, and unverified callers are handed off (might differ)

"I want an agent" during verify is a no-match. After `max_retries` silences or no-matches in
verify, the caller goes to `front_desk` with `verified: false` (input: connect 0, amd human 1,
user "I want an agent" 4, end 30 gives a transfer to `front_desk` at 20.0). That follows the
generic retry clause, but the brief may not intend unverified callers to reach a person.

## 15. Late `amd` / `beep` events are ignored silently

An `amd` after the timeout or after a human was detected, and a `beep` outside the beep wait, have
no effect and no error. The brief has no code for them, so this is consistent, but noted.

## 16. Exceptions are recorded as `bad_field` against valid lines

`run_call` catches any exception from `feed` and records `bad_field`, even when the line was valid
and state was half-updated. Input: connect 0, amd human 1, end 2 with `amd_timeout=None` gives
`errors == [(1, "bad_field")]` for a valid `connect`, and the call still goes on to greet. Only
odd parameters trigger it, so the impact is low.

## 17. `summary` layout details (might differ)

- Times of 100 s or more overflow the 6-wide column: `"%6s" % "100.000"` is 7 characters, which
  pushes the action column one space right.
- With no errors, the `errors:` header is left out entirely. The spec's example has errors, so
  it does not show which is right.
- `transfer_failed` prints no target (`outcome: transfer_failed`); only `transferred` gets
  `-> queue`.
- A `hangup` row has an empty detail and its trailing spaces are stripped. There is no trailing
  newline at the end of the output.
