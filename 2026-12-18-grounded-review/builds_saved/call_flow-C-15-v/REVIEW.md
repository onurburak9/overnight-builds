# Review: call_flow.py against SPEC.md

Method: read the brief clause by clause, then ran each input below through `run_call` / `summary`
(no code changed). `C` = `{"t":0,"type":"connect"}`, `H` = `{"t":1,"type":"amd","result":"human"}`,
default parameters unless stated. Most severe first.

## Definite bugs

1. **Crash on a huge integer `t` or `conf` ("never crash").** `_valid_t` and the `conf` check call
   `math.isfinite` on a Python int, which raises `OverflowError` for ints beyond float range.
   Input: `C`, then `{"t": 1000...(400 zeros), "type": "end"}` → `OverflowError: int too large to
   convert to float`. Same with `{"t":2,"type":"user","text":"hi","conf":1000...}`. Expected: `bad_t` /
   `bad_field`.

2. **A rejected `stray_transfer` line still moves the clock.** `feed` runs `advance(t)` before the
   stray check, but does not set `last_t`. Timers fire up to the stray line's time, then a later,
   earlier-timed line is still accepted (not `out_of_order`) and acts in the past.
   Input: `C, H, {"t":9,"type":"transfer","status":"busy"}, {"t":7.5,"type":"user","text":"1234"},
   {"t":20,"type":"end"}` → actions `say retry_verify` at 8.000, then `say menu` at 7.500 (time goes
   backwards), and the interrupt is logged at 7.5 against a prompt that started at 8.0. Expected: a
   rejected line should not change the call (check stray before advancing, or treat it like other
   bad lines).

## Likely divergences

3. **Spoken PIN with "oh" as an interjection fails.** "oh" is both a filler and the digit 0.
   `C, H, {"t":4,"type":"user","text":"oh, one two three four"}` → digits `01234`, wrong PIN,
   `retry_verify`. A caller saying "oh, 1234" is rejected.

4. **A PIN keyed with a trailing `#` costs a menu retry.** After four digits the PIN is auto-submitted,
   so the `#` lands in the menu as an unknown key. `C, H`, dtmf `1,2,3,4,#` at 4.0-4.4 →
   `say menu` 4.3, then `say retry_menu` 4.4, `retries` 1 (and the menu prompt is logged as
   interrupted). "1234#" is the usual way to key a PIN.

5. **Silence after `hours` ends the call instead of re-prompting.** The brief says silence after a
   prompt re-prompts; in `anything_else` the code says `goodbye` and returns `completed`.
   `C, H, user "1234" @4, dtmf "3" @5, end @40` → `goodbye` at 12.0, outcome `completed`, retries 0.
   Defensible (no `retry_anything_else` prompt exists), but it is a choice the brief does not state.

6. **A failed `front_desk` transfer is never retried.** "If a transfer fails, try front_desk once
   before giving up": the code skips the retry when the first target was already `front_desk`.
   `C, H, user "1234" @4, dtmf "0" @5, transfer busy @8` → `transfer_failed` immediately, one transfer
   action. Same for every max-retries hand-off. Could be read either way.

7. **Wrong PINs share the re-prompt budget, so "three wrong PINs" is not always the rule.** With
   `max_retries=1`: `C, H, user "1111" @4, user "2222" @7` → second wrong PIN hands off to
   `front_desk` unverified instead of a third try. With defaults, wrong PIN + two silences also hands
   off after one wrong PIN. The brief does not say how the two limits interact.

8. **Menu intent is the first keyword found, with no negation.**
   - "I don't want to cancel, just billing" → `retention`.
   - "I need someone to help with my bill" → `front_desk` ("someone" before "bill").
   - "I want to open a billing question" → `hours` ("open").

9. **Retry budget resets every time the caller leaves `anything_else`.** `fail` re-enters `menu`,
   which zeroes the per-step count, so alternating "3" (hours) and gibberish never reaches the
   hand-off on its own: four rounds gave `retries: 5` before the hand-off, with
   `steps` repeating `menu, anything_else` four times. With more rounds it goes on without limit.

10. **A log without `end` leaves pending agent actions unrun.** `result()` does not advance timers.
    `C, H, user "1234" @4, dtmf "3" @5, user "no" @8` (no end) → `goodbye` said, outcome
    `incomplete`, no hangup. The same log plus `end` @20 gives `completed` / `agent`. A missing `end`
    is also not recorded as an error. The brief is silent here.

11. **Caller hangup on a machine call is `abandoned`.** `C, amd machine @1, beep @2, hangup @6` →
    `abandoned` / `caller` while the voicemail was playing. Neither `voicemail_left` nor
    `incomplete`; brief doesn't say.

12. **AMD `unknown` is treated as human straight away.** `C, amd unknown @1` → `greet_verify` at 1.0
    (`amd: unknown`). AMD timeout also records `amd: "unknown"` and greets. The brief only says
    human-on-speech; waiting for speech until the timeout would also fit.

13. **Filler or low-confidence speech counts as "the person speaks first".**
    `C, {"t":0.5,"type":"user","text":"uh","conf":0.1}` → `amd: human`, greet at 0.5. The brief says
    "uh"/low-confidence speech shouldn't interrupt; it may also not prove a human.

## Minor / ambiguous

14. **"ok"/"okay" and "thanks" after `hours`.** "okay" is dropped as filler (no effect); "thanks"
    is no match → `retry_menu`, and two of them hand off to `front_desk`
    (`C, H, "1234" @4, "3" @5, "okay" @8, "thanks" @9`).
15. **A partial keyed PIN then silence** is a silence retry, not a wrong PIN, and the retry fires
    `no_input` after the last key (9.1 for keys at 4.0/4.1), not after the prompt.
16. **"hello" over the greeting** (high confidence, no digits) interrupts and uses a retry
    (`retry_verify`).
17. **Error precedence.** Checks run bad_json → bad_t → bad_type → bad_field → after_end →
    out_of_order → before_connect → dup_connect → stray. So `{bad` after `end` is `bad_json`, and
    `{"t":0.5,"type":"zz"}` after `end` is `bad_type`, not `after_end`. A line with bad `t` and bad
    `type` reports only `bad_t`.
18. **`hangup` before `connect`** → `before_connect` error and outcome `no_answer`.
19. **Events after the call finished** (agent hangup, transfer answered) but before `end` are
    ignored without an error. Only `transfer` gets one (`stray_transfer`).
20. **Empty `text: ""`** is treated as filler (ignored), not `bad_field`.
21. **Input during `transfer_notice`, `goodbye`, `transfer_failed` or `voicemail`** is ignored and no
    interrupt is recorded; the brief says callers "can talk over" prompts without naming which.
22. **Bad parameters are not checked.** `prompt_len=-5` gives actions at -4.000 and out-of-order
    times. `no_input=0, prompt_len=0` with a very large `max_retries` loops that many times.
    Non-numeric parameters raise. The brief's "never crash" is about logs, so this is low.
23. **Tie rule.** An event at exactly a listening deadline (AMD timeout, `no_input`, transfer timeout)
    counts as input; agent timers (`do_transfer`, hangup, end of voicemail) fire first at a tie.
    This is consistent, but the brief does not say.

## Checked and matching

- `summary` layout matches the brief's sample exactly. I rebuilt the sample (PIN spoken over the
  greeting, `1` keyed over the menu, a `bad_json` line, billing busy, then front_desk answered at 9.0)
  and got the same lines.
- The result keys, outcome, step, prompt and action shapes match the lists in the brief.
- Blank lines and `#` comments are skipped, and line numbers count them.
- Non-string lines are recorded as `bad_json`.
