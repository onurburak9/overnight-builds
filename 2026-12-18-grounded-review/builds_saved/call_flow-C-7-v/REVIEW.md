# Review of call_flow.py against SPEC.md

Reviewed SPEC.md and call_flow.py only. Every input below was run against the module
(`run_call` defaults unless stated). Event shorthand: `C@0` = `{"t":0,"type":"connect"}`,
`H@1` = amd human at 1, `U@t "text" (conf)` = user, `K@t d` = dtmf, `E@t` = end.
The spec's own summary example reproduces exactly (C@0, H@1, U@2.5 "1234", bad line 4,
U@3.5 "billing", transfer busy@6, answered@9).

Ordered most severe first. "Deviation" = conflicts with the brief's words; "Open" = the brief
allows more than one reading and the code picked one that a tester may not expect.

## 1. Spoken PIN is not accumulated across utterances (deviation, high)
Spec: "ask for their 4-digit PIN (spoken or keyed)". Keyed digits accumulate in a buffer until
4 are entered; spoken digits do not. Every utterance with any digit is a complete PIN attempt.
- Input: C@0, H@1, U@3.5 "one two", U@4 "three four", E@30.
- Got: two wrong PINs (`retry_verify` at 3.5 and 4.0), `verified: False`. A caller pausing
  mid-PIN burns two of their three PIN tries.
- Related: a short spoken PIN ("one two three") counts as a wrong PIN, while a short keyed PIN
  that times out counts as silence (retry counter, not wrong-PIN counter). Same caller mistake,
  two different penalties. Stray digits in a sentence also join the PIN ("1234 ... 5" -> "12345").

## 2. Silence after `hours` says goodbye instead of re-prompting (deviation, high)
Spec: "On silence (`no_input` after a prompt) or no match, re-prompt". In `anything_else` the
code treats silence as "no, I'm done".
- Input: C@0, H@1, K@3.5..3.8 "1","2","3","4", K@6 "3", E@30.
- Got: `hours` then `goodbye` + hangup, outcome `completed`, retries 0. Expected by the brief's
  wording: `retry_menu` (or a re-ask) first. Defensible design, but it is undocumented in the
  brief and changes outcome counts.

## 3. The caller's first words (before AMD) are thrown away (deviation, medium-high)
Spec: "if the person speaks first, they're human". The code marks human and greets, but the
utterance itself is discarded.
- Input: C@0, U@1 "1234", E@30.
- Got: `greet_verify` at 1.0, then two silence re-prompts and a front_desk hand-off;
  `verified: False`. A caller who answers with their PIN or "billing" is ignored.

## 4. Any noise before AMD makes the call "human" (open, medium)
Fillers and low-confidence speech are not allowed to interrupt elsewhere, but before AMD they
decide the call is a person, and the later `machine` result is ignored.
- Input: C@0, U@0.5 "uh" (conf 0.1), amd machine@1, E@30.
- Got: `amd: human`, greeted, no voicemail, outcome `incomplete`. A machine's greeting audio
  transcribed as low-confidence "uh" would send the agent into the PIN flow.

## 5. `max_retries` is per step, not per call (open, medium)
Spec: "after `max_retries` re-prompts, hand off to `front_desk`". The code keeps separate counters
for `verify` and `menu`, so a call can re-prompt 2 x `max_retries` times.
- Input: C@0, H@1, U@3.5 "blah", U@4 "blah", U@4.5 "1234", U@7 "x", U@7.5 "x", U@8 "x", E@100.
- Got: `retries: 4` (2 `retry_verify` + 2 `retry_menu`) before the front_desk hand-off.

## 6. Wrong PINs are re-prompts that are not counted, and stack with retries (open, medium)
A wrong PIN plays `retry_verify` but does not increase `retries`, and has its own limit of 3
regardless of `max_retries`.
- Input: C@0, H@1, U@3.5 "1111", U@6 "2222", U@9 "3333", E@30.
- Got: two `retry_verify` prompts, `retries: 0`, outcome `verify_failed`.
- In verify a caller can get 2 wrong-PIN re-prompts plus `max_retries` silence re-prompts.

## 7. Low-confidence speech after a prompt burns a retry (open, medium)
Spec only says low-confidence speech "shouldn't interrupt". The code also counts it as
"no match" once the prompt has ended, so line noise uses up retries and can force a hand-off.
- Input: C@0, H@1, U@3.5 "1234" (conf 0.3), E@4.
- Got: `retry_verify`, `retries: 1`. Ignoring it (like a filler) is the other reading.

## 8. Wrong error code for huge numbers (deviation, medium)
`math.isfinite` / `float()` raise `OverflowError` on very large JSON integers; the exception is
caught in `run_call` and labelled `bad_json`, although the JSON is valid.
- Input: `{"t": 1000...000 (400 digits), "type": "connect"}` -> `bad_json`, expected `bad_t`
  (a float `1e400` correctly gives `bad_t`).
- Input: C@0, then `{"t":1,"type":"user","text":"x","conf": <400-digit int>}` -> `bad_json`,
  expected `bad_field`.

## 9. A transfer that fails at `front_desk` is never retried (open, medium)
Spec: "If a transfer fails, try `front_desk` once before giving up." The code skips the retry
when the failed queue was already `front_desk` (agent option, or a retries hand-off).
- Input: C@0, H@1, U@3.5 "1234", K@6 "0", transfer busy@8.5, E@100.
- Got: `transfer front_desk`, then `transfer_failed` + hangup, no second try. "Try front_desk
  once" could also mean one more front_desk attempt in every case.

## 10. No beep in time still leaves a voicemail (open, medium-low)
Spec: "wait for the beep (up to `beep_timeout`) and leave a voicemail". On timeout the code
records anyway.
- Input: C@0, amd machine@1, E@30. Got: `say voicemail` at 6.0, hangup 18.0, `voicemail_left`.
  `voicemail_skipped` (or hang up) on no beep is the other reading.

## 11. Hang-ups during voicemail or a transfer become `abandoned` (open, medium-low)
- Input: C@0, amd machine@1, beep@2, hangup@10, E@30. Got: `abandoned`, `hung_up_by: caller`.
  The machine cutting off a voicemail that was mostly recorded could reasonably be
  `voicemail_left` (or `incomplete`); "abandoned" reads as a person giving up.
- Same for a hangup while the agent waits on `transfer` (`abandoned`, transferred_to None).

## 12. Internal exceptions are reported as `bad_field` on a valid line (deviation, low-medium)
`run_call` wraps `on_event` in `except Exception` -> `bad_field`. A bad parameter therefore
shows up as a log error instead of failing.
- Input: `run_call([C@0, H@1, U@3.5 "a"], max_retries=None)` -> no crash, line 3 reported
  `bad_field` though the line is fine. (`prompt_len="x"` does raise `ValueError`.)

## 13. Error precedence after `end` (open, low)
Format errors are checked before `after_end`, so a broken line after `end` is `bad_json`, not
`after_end`.
- Input: C@0, E@1, `{x`, U@0.5 "a". Got: `(3, bad_json)`, `(4, after_end)`.
  Note line 4 is also earlier than the clock but gets `after_end`, not `out_of_order` (fine).

## 14. Events after the call has ended (before `end`) are silently dropped (open, low)
After the agent or caller hangs up, later events produce no error, except a `transfer` which is
`stray_transfer`.
- Input: C@0, hangup@1, U@2 "a", hangup@3 -> `errors: []`. Inconsistent with `stray_transfer`
  and `after_end`; a tester may expect these flagged.

## 15. Menu matching is strict (open, low)
- An utterance naming two options is "no match": U "I want to talk to a person about my bill"
  -> `retry_menu` (agent + billing), and after retries a front_desk hand-off.
- Spoken key numbers are not options: U "one" in the menu -> no match; only DTMF 1/2/3/0 work.
- No negation: "not billing" -> billing.

## 16. Key presses are recorded as interrupts (open, low)
Spec: "the caller can talk over them". The code also logs DTMF barge-in as an interrupt.
- Input: C@0, H@1, K@1.2..1.5 "1","2","3","4" -> `interrupts: [{t:1.2, prompt: greet_verify}]`.
  Counts in `interrupts` will differ from a speech-only reading.

## 17. AMD timeout reports `amd: "unknown"` (open, low)
- Input: C@0, E@30 -> `amd: "unknown"`, greeted as human. `None` (no result) or `human` are the
  other readings; the brief only says what to do, not what to record.

## 18. Field validation choices (open, low)
- DTMF `A`-`D` are `bad_field` (valid DTMF tones). `conf` outside 0..1 (e.g. 85 as a percent)
  is `bad_field`. Empty `text` is treated as a filler (ignored), not as no match.
- A JSON line that is a list or string (`[1]`, `"x"`) is `bad_json`; `bad_type` is arguable.

## 19. `summary` layout edge cases (low)
- Times of 100 s or more print 7 characters wide and push the columns right:
  `102.000  say       voicemail` vs header `     t  action    detail`.
- With no errors, the `errors:` section is omitted entirely; the brief shows only the case with
  errors, so an `errors:` header with nothing under it (or `errors: none`) is also possible.
- `hangup` rows have no detail (trailing spaces stripped); the brief shows no hangup row.
