# Review of call_flow.py against SPEC.md

Reviewer read only SPEC.md and call_flow.py. Each finding below was run against the module. No code was changed. Times are seconds, with the default parameters unless a finding says otherwise. Findings are listed most severe first.

Sanity check: a log built to match the spec's summary example (connect 0, amd human 1, bad JSON on line 4, "1234" at 2.5, "billing" at 3.5, busy at 6, answered at 9) prints exactly the example's summary.

## 1. Crash on huge integers ("never crash"), HIGH
`_is_num` calls `math.isfinite(x)` on a JSON int. A very large int raises `OverflowError`, and nothing catches it.
- `{"t":0,"type":"connect"}` followed by `{"t": 1000…0 (400 zeros), "type":"end"}` raises `OverflowError: int too large to convert to float`. Expected: `bad_t`.
- `{"t":1,"type":"user","text":"x","conf": 1000…0}` crashes the same way. Expected: `bad_field`.
- Related but outside the documented contract: `run_call(5)`, or any other non-iterable `lines`, raises `TypeError`.

## 2. The retry limit can be passed, so `max_retries` is not a cap, MEDIUM-HIGH
Spec: "after `max_retries` re-prompts, hand off to `front_desk`."
- **Wrong PINs re-prompt without counting.** `attempt()` says `retry_verify` but does not add to `retries` or `step_retries`.
  - Log: amd human 1, "1111" at 2, "2222" at 3, "3333" at 4. Result: `retries: 0`, yet the actions show two `retry_verify`.
  - Log: silence until 15, then "1111" at 15 and "2222" at 16. The caller hears four `retry_verify` prompts with `max_retries=2` before the hand-off at 30.
  - `retries` therefore disagrees with the number of retry prompts in `actions`.
- **"hours" resets the counter.** `enter("anything_else")` sets `step_retries = 0`, so a menu → hours → menu loop never hands off.
  - Log: after the PIN, three rounds of "banana", "banana", key 3.
  - Result: `retries: 6` with `max_retries=2`, no hand-off, and the call ends `completed`.
- Counting is per step (verify and menu each get `max_retries`), so a call can reach 2 × `max_retries`. The spec doesn't say whether the limit is per step or per call.

## 3. Silence after the hours prompt ends the call instead of re-prompting, MEDIUM
Spec: "On silence (`no_input` after a prompt) … re-prompt." When `no_input` fires in `anything_else`, the code goes straight to `goodbye` and `completed`.
- Log: PIN, then key 3 at 3, then nothing until 30. Result: `completed`, `retries: 0`, with no `retry_menu`.
- This may well be intended for the "anything else?" question, but the spec doesn't say so.

## 4. A failed transfer to `front_desk` gets no second try, MEDIUM (ambiguous)
Spec: "If a transfer fails, try `front_desk` once before giving up." The code tries the fallback only when the first target was not `front_desk`.
- Log: PIN keyed, key 0 at 2, transfer `failed` at 4.5.
- Result: `transfer_failed` straight away. There is no second `front_desk` attempt.
- The same applies to the hand-off after max retries.

## 5. The machine hanging up during or at the end of the voicemail gives `abandoned`, MEDIUM
`start_vm` schedules the hang-up with `locked=False`, so any `hangup` event wins and the outcome becomes `abandoned`.
- Log: amd machine 1, beep 2, hangup 14, which is exactly when the 12 s voicemail ends.
- Result: `abandoned`, by caller. The voicemail was left in full, and an event at the deadline beats the timer.
- A hang-up partway through is also `abandoned`. The spec doesn't say whether that should be `voicemail_left`.

## 6. A caller who hangs up after hearing the hours gives `abandoned`, LOW-MEDIUM
- Log: PIN, key 3 at 3, hangup at 6, which is during the hours prompt or the "anything else" wait.
- Result: `abandoned`. The caller got what they asked for, so `completed` is arguable. The spec doesn't say.

## 7. Spoken PIN parsing is greedy and doesn't mix with keyed digits, LOW-MEDIUM
- Every number in the utterance is joined together. "my pin is 1234 thanks, account 7" becomes "12347", which is wrong and uses up one of the three PIN tries.
- Keyed digits are dropped when the caller then speaks. Keys 1 and 2, then "three four", is checked as "34", which is wrong.
- Number words such as "twelve thirty-four" match nothing and count as no match.

## 8. Timeouts: AMD timeout counts as human, and voicemail is left with no beep, LOW (ambiguous)
- **No AMD result within `amd_timeout`.** The agent greets as if human, with `amd: "unknown"` (at t=3 for connect 0). An amd `unknown` event does the same.
- **No beep within `beep_timeout`.** The voicemail is still played at 6 and the call ends `voicemail_left` (log: amd machine 1, end 30).
- The spec says only "wait … (up to …)". It doesn't say what happens on timeout.

## 9. A transfer result at the same instant the transfer is placed counts as stray, LOW
`fire_until(t, inclusive=False)` doesn't fire `do_transfer` for an event at the same t.
- Log: key 1 at 3 (`transfer_notice` 3, transfer due 5), then transfer `answered` at 5.
- Result: `stray_transfer`, and the outcome is `incomplete` instead of `transferred -> billing`.

## 10. Speech that is empty, punctuation only, filler or low confidence, LOW
- **`text: ""` or `"?!"` is treated as filler and ignored.** It gives no no-match and no re-prompt, and the no-input timer keeps running.
- **Filler or low-confidence speech during `detect` still counts as "the person speaks first".** For example, `"uh"` at conf 0.1 at t=0.5 gives `amd: human` and greets at once.
- **Low-confidence speech after a prompt has finished counts as a no-match retry.** While the prompt plays it is ignored. This is a reasonable reading.
- **Input during prompts the agent doesn't listen on is dropped silently.** These are `transfer_notice`, `goodbye`, `transfer_failed` and `voicemail`. The spec's "the caller can talk over them" doesn't limit itself to some prompts.

## 11. Steps, ended_at and error details, LOW
- **`voicemail_skipped` steps are `["detect"]` only.** `vm` is never entered (log: amd machine 1, `leave_voicemail=False`).
- **`ended_at` can be `None` for `no_answer`.** A log of just `{"t":5,"type":"hangup"}` gives `before_connect` and `ended_at: None`. `last_t` is never set by lines that were rejected.
- **Error precedence is unspecified.** The code checks `t` before `type`, so `{"type":"zzz"}` gives `bad_t`, not `bad_type`. A parse error beats `after_end`.
- **`digit` given as a number (`5`) is `bad_field`.** Only one-character strings from `0-9*#` are accepted.
- **Events after the agent has hung up are ignored with no error.** The exception is `transfer`, which is logged as `stray_transfer` (log: voicemail done at 14, user at 20 ignored, transfer at 21 is stray).
- **With no `end` event, the last event's time is the end of the log.** Timers due at or before it fire. This is a reasonable reading, but the spec doesn't say.

## 12. Summary layout, LOW
- **Times of 100 s or more push the table out of line.** `%6.3f` gives `105.000  say       voicemail`, one column wider than the header.
- **With no errors, the `errors:` header is left out.** The spec's example always has errors, so it doesn't show what to do here.
- **There is no trailing newline.** The example doesn't show whether one is expected.
