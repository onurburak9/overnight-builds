# Review: call_flow.py against SPEC.md

Scope: SPEC.md and call_flow.py only. No code changed. Every input below was run against the
module as it stands. `C` = `{"t":0,"type":"connect"}`, `H` = `{"t":0.5,"type":"amd","result":"human"}`,
and the defaults apply unless a parameter is named.

Checked and matching: the example in the brief can be reproduced exactly (connect 0, amd human 1.0,
"1234" at 2.5, a bad line 4, key 1 at 3.5, busy at 6.0, answered at 9.0). `summary` prints it
character for character the same as the brief.

## Differences, most severe first

### 1. Wrong-PIN re-prompts are not counted as retries and do not reset the retry count
Spec: "On silence ... or no match, re-prompt; after `max_retries` re-prompts, hand off". The result
has a `retries` field. A wrong PIN says `retry_verify` (a re-prompt), but `pin_attempt` never adds to
`retries` and never touches `fails`.
- `C, H, user "1111" @3, user "1234" @6, end @30` -> actions hold `retry_verify` at 3.0, but `retries`
  counts only the two later `retry_menu` prompts (2). A reader of `retries` or `summary` sees one
  re-prompt fewer than were played.
- `max_retries=1`: `C, H, (silence -> retry_verify @7.5), user "1111" @13, user "blah" @19` -> the
  wrong PIN neither counts nor clears the earlier silence, so "blah" goes straight to front_desk at 19.
  `retries` reads 1 although two `retry_verify` prompts were played.

### 2. A failed transfer to front_desk is never retried "once"
Spec: "If a transfer fails, try `front_desk` once before giving up." The code only retries when the
first queue was not front_desk. An agent request (key 0) or a max-retries hand-off goes to front_desk
and gives up on the first failure.
- `C, H, "1234" @3, dtmf 0 @6, transfer busy @9` -> `transfer_failed` at 9.0, with no second
  front_desk attempt. Whether "once" applies when front_desk was already the target is open in the
  brief. The code reads it as "no".

### 3. "ok" is thrown away even when it is the answer
Spec: "uh" / "ok" "shouldn't interrupt", which is about barge-in. The code ignores filler words
everywhere, also after the prompt has ended. They are never a reply and never a no-match.
- `C, H, "1234" @3, dtmf 3 @6 (hours), user "ok" @9` -> "ok" (a likely yes to "anything else?") is
  ignored. The call times out to `retry_menu` at 13.0 and later goes to front_desk.
- "uh-huh", "okay sure" and similar replies are not all fillers, so they take different paths
  ("okay sure" -> yes, "uh huh" -> no-match).

### 4. Filler and low-confidence speech in detect is taken as a human
Spec: "if the person speaks first, they're human". The code skips only empty text in detect.
- `C, user "uh" @0.2, amd machine @1, beep @2` -> amd "human". The agent greets a machine, and the
  call later goes to front_desk instead of `voicemail_left`.
- `C, user "hello" conf 0.1 @0.2, amd machine @1` -> the same thing. The fillers and `min_conf` rules
  the brief gives for prompts are not used here.

### 5. No beep: the voicemail is left anyway
Spec: "wait for the beep (up to `beep_timeout`) and leave a voicemail". The code leaves it at the
deadline when no beep comes.
- `C, amd machine @2, end @30` -> `voicemail` at 7.0, `voicemail_left`. The brief can also be read
  as "no beep within the timeout -> no voicemail" (`voicemail_skipped`, or `no_answer`). This is open.

### 6. A beep before the AMD result is ignored
- `C, beep @1.8, amd machine @2` -> the beep is dropped. The agent waits for a beep that already
  happened and speaks at 7.0 instead of about 2.0.

### 7. Hangup outcomes that may not match intent
- Hangup during the voicemail: `C, amd machine @2, beep @3, hangup @10` -> `abandoned`, `by: caller`.
  A machine cutting off the message may be meant as `voicemail_left` (or something else). `abandoned`
  reads as a person giving up.
- Hangup during detect: `C, hangup @1` -> `abandoned` with amd null. `no_answer` is an equally
  plausible reading. The code uses `no_answer` only when `connect` never came.
- Hangup while the transfer is ringing -> `abandoned`. That is plausible, but the brief does not say.

### 8. A log without `end` stays `incomplete` even when the agent's last step is certain
- `C, H, "1234" @3, dtmf 3 @6, user "no" @9` (no `end`) -> `goodbye` at 9.0, then `incomplete`,
  ended 9.0. The hangup at 11.0 is scheduled but never run, because timers only run when a later
  event arrives. With `end @20`, the same call is `completed`. This is defensible ("end of the
  log"), but it is easy to trip over.

### 9. Order of error codes
The brief lists `out_of_order` before `after_end`. The code checks `after_end` first, so a line that
is both gets `after_end`.
- `{"t":5,"type":"connect"}, {"t":6,"type":"end"}, {"t":1,"type":"user","text":"x"}` -> line 3
  `after_end`, not `out_of_order`. The precedence is unstated, but the listed order suggests the
  other one.

### 10. A rejected `stray_transfer` line still moves the clock
The docstring says rejected lines are ignored. For `stray_transfer`, however, `last_t` is set and
`advance(t)` runs before the check.
- `C, H, transfer busy @8, user "1234" @7` -> line 3 `stray_transfer`. The no-input timer fires at
  7.5 because of the rejected line, and the real PIN at 7 then gets `out_of_order` (line 4). Other
  rejected codes do not move the clock, so this case is the odd one out.

### 11. Any spoken digit in verify is a PIN attempt
- `C, H, user "I have 2 questions" @3` -> PIN attempt "2", wrong, and it counts toward the three
  strikes. The brief says only "spoken or keyed".
- Number words only cover single digits: "twelve thirty-four" -> no digits -> no-match, not a PIN.

### 12. Menu speech that people often say gets no match, or the wrong one
- "press one" or "option 1" -> no match. Digit words count only as a one-word reply.
- "cancel, let me talk to someone" -> two intents found -> no match -> `retry_menu`.
- "I want to open an account" -> `hours` (because of "open").
- "I don't want to cancel" -> retention (negation is not handled).
- In the menu, keys `#`, `*` and 4-9 are no-match re-prompts. That is plausible, but unstated.

### 13. `pin` handling beyond the 4-digit default
- Keys auto-submit at `len(pin)`, not at 4. With `pin=12345`, keys 1,2,3,4 wait for silence and
  then count as a wrong PIN.
- An integer `pin` loses leading zeros: `pin=123` with "0123" spoken -> wrong. An empty `pin` makes
  every key a wrong PIN at once. The brief says the PIN is 4 digits, so these are edges.

### 14. A late transfer answer is credited to the fallback queue
- billing starts at 5.5 and times out at 25.5, then front_desk starts. An `answered` at 26 (possibly
  billing picking up late) gives `transferred -> front_desk`. The log cannot tell the two apart. This
  is noted only so it is known.

### 15. "Never crash" holds for logs, not for parameters
- `amd_timeout=None` -> TypeError. `max_retries=float('inf')` -> OverflowError. A huge `max_retries`
  with `no_input=0`, `prompt_len=0` loops once per retry inside one `advance` call (effectively a
  hang). Every log input tried was handled without a crash, including non-strings, NaN or infinite
  `t`, deep nesting and non-dict JSON.

### 16. Events after the call has finished are accepted silently
- A `user`, `dtmf` or `amd` event after the agent's hangup but before `end` gets no error code, and
  nothing happens. A `transfer` gets `stray_transfer`, and a second `connect` gets `dup_connect`.
  The brief has no code for "after hangup", so this is acceptable. It is noted because the handling
  is not uniform.

### 17. `summary` details the brief's example does not cover
- With no errors, the `errors:` section is left out entirely. The brief's example always has one, so
  its layout for zero errors is unknown.
- Times of 100 s or more print wider than six characters, which shifts the column.
- An `ended_at` of null prints `-`. The `hangup` rows have no detail, and their trailing spaces are
  stripped.

## Points where the brief is open and the code's choice looks reasonable
- An AMD timeout or `unknown` leads to the human path, with amd "unknown".
- An input exactly at a deadline is in time, and the agent's own scheduled steps run before an event
  at the same t.
- Silence with keys pending counts as a PIN attempt.
- After `hours` comes `anything_else`: yes -> menu, no -> goodbye (`completed`).
- The fallback to front_desk after a failed transfer is silent, which matches the example's 5.5/6.0
  rows.
- A caller hangup during goodbye or `transfer_failed` keeps that outcome.
- Steps are recorded without consecutive duplicates.
