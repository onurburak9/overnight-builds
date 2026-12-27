# Review of call_flow.py against SPEC.md

Fresh read of SPEC.md and call_flow.py only. Each finding gives the spec clause, what the code does,
and an input that shows it (default parameters unless stated). I ran each input against the module
to confirm the result; no code was changed. Shorthand: `C0` = `{"t":0,"type":"connect"}`,
`H1` = `{"t":1,"type":"amd","result":"human"}`, `PIN` = `{"t":1.5,"type":"user","text":"1234"}`,
`END` = `{"t":30,"type":"end"}`.

Most severe first.

## High

### 1. A transfer status at the same moment as the transfer is rejected as `stray_transfer`, and a real answer is lost
Spec: "Billing goes to the `billing` queue ... If a transfer fails, try `front_desk` once";
`stray_transfer` is for a status that answers no transfer.
Code: an event at exactly a timer deadline wins over the timer (`advance` is not inclusive
except for `end`). So a status at the exact end of `transfer_notice` arrives while the phase is
still `notice`, and it is logged as `stray_transfer`. The transfer then starts, and 20 s later it
"times out" to front_desk.
Input: `C0, H1, PIN, {"t":2,"type":"user","text":"billing"}, {"t":4,"type":"transfer","status":"answered"}, END`
-> transfer to billing at 4.0, error `(5, "stray_transfer")`, then a fallback transfer to front_desk
at 24.0, outcome `incomplete`. Expected: `transferred -> billing` at 4.0.

### 2. Fallback to front_desk when front_desk already failed
Spec: "If a transfer fails, try `front_desk` once before giving up."
Code: the fallback always dials front_desk, even when the transfer that failed was front_desk
itself (agent choice, or a hand-off after retries). So front_desk is dialled twice. A plain reading
is that front_desk is the fallback for the other queues, and a failed front_desk transfer gives up
at once.
Input: `C0, H1, PIN, {"t":2,"type":"user","text":"agent"}, {"t":4.5,"type":"transfer","status":"busy"}, {"t":5,"type":"transfer","status":"busy"}, END`
-> actions `transfer front_desk` at 4.0 **and** at 4.5, then `transfer_failed`.
The same happens after a retry hand-off: two front_desk transfers 20 s apart (see the summary
probe: 24.000 and 44.000).

### 3. Silence in `anything_else` ends the call instead of re-prompting
Spec: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`." It makes no exception for `anything_else`.
Code: `fail()` closes with goodbye/`completed` on the first silence in `anything_else`.
Input: `C0, H1, PIN, {"t":2,"type":"user","text":"hours"}, END`
-> `say goodbye` at 9.0, hangup at 11.0, `completed`, retries 0. Under the literal spec this would
be `retry_menu` at 9.0, and so on. This is a defensible product choice, but it contradicts the spec
text.

### 4. A `#` after a keyed PIN counts as a menu no-match (retry)
Spec: PIN "spoken or keyed"; the menu uses keys 1, 2, 3, 0.
Code: the PIN is checked as soon as 4 digits arrive. A terminating `#` (common on phone keypads)
then lands in the menu and counts as a no-match.
Input: `C0, H1`, dtmf `1,2,3,4` at 1.5-1.8, dtmf `#` at 2.0, END -> `retry_menu` at 2.0,
`retries` = 1, and the caller is eventually handed off to front_desk. The same happens after a wrong
keyed PIN: `5678#` gives `retry_verify` for the PIN, then `#` on an empty buffer is a second,
counted no-match.

## Medium

### 5. Filler or low-confidence noise before the AMD result makes the call human
Spec: "if the person speaks first, they're human", and "uh"/"ok" or low-confidence speech
shouldn't interrupt.
Code: in `detect`, any `user` event is taken as human. Filler and `conf` are not checked.
Input: `C0, {"t":0.5,"type":"user","text":"uh","conf":0.1}, {"t":1,"type":"amd","result":"machine"}, END`
-> `amd: human`, greet_verify at 0.5, and the machine result is ignored. No voicemail is left. A
machine's greeting noise would routinely cause this.

### 6. "Oh" at the start of a spoken PIN becomes a 0 digit
Spec: 4-digit PIN, spoken.
Code: `NUMBER_WORDS` maps "oh" to "0", and every number token in the utterance is concatenated.
Input: `C0, H1, {"t":1.5,"type":"user","text":"Oh, it is one two three four"}, END` -> "01234"
(5 digits), no match, `retry_verify`. Any other number in the sentence breaks it the same way
("I have 2 accounts, 1234"). The common ASR homophones "to"/"too"/"for" are not mapped either.

### 7. A `stray_transfer` line advances the clock without updating `last_t`, so later lines can go back in time
Spec: `out_of_order` exists to stop time going backwards.
Code: `advance(t)` runs before the stray check, so timers fire up to the stray line's time. But
`last_t` is not updated, so a later, earlier-timed event is accepted.
Input: `C0, H1, PIN, {"t":20,"type":"transfer","status":"answered"}, {"t":10,"type":"user","text":"billing"}, {"t":40,"type":"end"}`
-> actions `retry_menu` 8.5, `retry_menu` 15.5, then `transfer_notice` **10.0**. The action times
are no longer monotonic. Retries counts the two re-prompts, even though the caller answered at 10.

### 8. `conf` above 1 throws away the whole utterance
Spec: `conf` is optional. No range is given.
Code: `conf > 1` (or < 0) is `bad_field`, and the event is dropped.
Input: `C0, H1, {"t":1.5,"type":"user","text":"1234","conf":1.2}, END` -> error `(3,"bad_field")`,
then two silence retries and a hand-off. Some ASR engines report confidence on other scales (0-100),
and this rejects all of their speech.

### 9. Error code precedence: `after_end` is checked before `out_of_order`
Spec lists the codes as `... bad_field, out_of_order, after_end, before_connect ...`.
Code: `after_end` comes first. Input: `C0, H1, {"t":5,"type":"end"}, {"t":2,"type":"user","text":"x"}`
-> `(4,"after_end")`. If a test follows the spec's listing order, it expects `out_of_order`. This is
ambiguous; either answer is arguable.

### 10. A caller (machine) hangup during the voicemail gives `abandoned`
Spec: outcomes include `voicemail_left`.
Code: the `vm` phase is not `closing`, so a hangup mid-voicemail is `abandoned`.
Input: `C0, {"t":1,"type":"amd","result":"machine"}, {"t":2,"type":"beep"}, {"t":10,"type":"hangup"}, END`
-> `abandoned`, `hung_up_by: caller`. This is arguably right, but for a machine call `abandoned` reads oddly. A hangup
in `beep_wait` behaves the same way.

### 11. A beep before the AMD result is ignored
Code: `beep` is handled only in `beep_wait`.
Input: `C0, {"t":1,"type":"beep"}, {"t":1.5,"type":"amd","result":"machine"}, {"t":40,"type":"end"}`
-> the agent waits the full `beep_timeout` and speaks the voicemail at 6.5, not right away.

## Low

### 12. `anything_else` yes/no words are matched without negation
- "I am not sure" matches "sure" (yes) -> the menu again.
- "wait I am not done" matches "done" (no) -> goodbye, `completed`.

Input: `C0, H1, PIN, {"t":2,"type":"user","text":"hours"}, {"t":3,"type":"user","text":"wait I am not done"}, END`
-> `completed` at 5.0.

### 13. Menu speech recognition is narrow
- A single bare token only: "option one please" -> no match.
- Two intents -> no match: "can I talk to someone about my bill" (agent + billing) -> `retry_menu`.
- No negation: "not billing, cancel" -> two intents -> no match.

### 14. `voicemail_skipped` never enters the `vm` step
Spec steps include `vm`. Code: with `leave_voicemail=False`, steps = `["detect"]` and the hangup
comes at the AMD time. A test may expect `["detect","vm"]`.

### 15. `transferred_to` is None on `transfer_failed`
Spec doesn't say. A reader might expect the last queue tried. Only `answered` sets it.

### 16. Input during non-barge prompts is silently dropped
Spec: "Prompts last `prompt_len`; the caller can talk over them" (all prompts, as written).
Code: speech during `transfer_notice`, `transfer_failed`, `goodbye` or `voicemail` records no
interrupt and is not acted on.
Input: `..., {"t":2,"type":"user","text":"billing"}, {"t":2.5,"type":"user","text":"wait cancel instead"}`
-> no interrupt, and billing goes ahead.

### 17. Speech that detects a human is thrown away
Code: input in `detect` only marks human. Input: `C0, {"t":0.5,"type":"user","text":"one two three four"}, END`
-> greet_verify, then silence retries. A caller who says their PIN at once must repeat it. This
matches the docstring's stated decision, but the spec doesn't say so.

### 18. Step retries are not reset when "hours" is chosen again from `anything_else`
Input: hours, "blah", "blah", "hours", "blah" -> the last "blah" hands off right after the hours prompt
is replayed. `set_step` doesn't reset because the step is unchanged.

### 19. `*` on an empty PIN buffer counts as a no-match retry
Input: `C0, H1, {"t":1.5,"type":"dtmf","digit":"*"}, END` -> `retry_verify`, retries 1.

### 20. Mixed key + spoken PIN is not supported
Keys `1 2`, then speech "three four", gives no match and clears the buffer.

### 21. An empty `pin` verifies any speech
Input: `pin=""`, user "hello there" -> verified, menu. (The spec says the PIN is 4 digits, so a
4-digit check on `pin` would be safer.)

### 22. Without an `end` line, no timer fires after the last event
Input: `C0, machine at 1, beep at 2` (no end) -> `incomplete`, though the voicemail was spoken. This is
documented, and a log without `end` is already messy.

### 23. A second `answered` after the call is done is logged as `stray_transfer`
This is reasonable, but a duplicate status could also be ignored silently.

### 24. `summary` details
- `%6.3f` overflows at t >= 100 (`123.456` is 7 characters), so the columns shift.
- With no errors, the `errors:` block is omitted. The spec shows only a case with errors.
- The spec says `summary` "prints"; the code returns the string and prints nothing. The signature
  `-> str` supports returning.
- There is no trailing newline.

The layout of the spec's sample (header, column widths, `-> front_desk`, `by: -`) matches exactly.
