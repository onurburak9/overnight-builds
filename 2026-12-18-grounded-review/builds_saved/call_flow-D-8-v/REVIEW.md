# Review of call_flow.py against SPEC.md

Scope: SPEC.md and call_flow.py only. No code changed. The summary example in SPEC.md was
reproduced exactly (connect 0, amd human 1.0, a bad line 4, "1234" at 2.5, "billing please" at
3.5, transfer busy 6.0, transfer answered 9.0, end 9.0), so the layout matches.

## Contradictions (most severe first)

### 1. A huge integer `t` or `conf` crashes `run_call` (OverflowError)

Breaks: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

Input: `run_call(['{"t": 1' + '0'*400 + ', "type": "connect"}'])`
raises `OverflowError: int too large to convert to float`. JSON parses a long digit string into a
Python int, and `_is_num` calls `math.isfinite()` on it, which cannot convert it to a float. The
same thing happens for `conf`:
`run_call(['{"t":0,"type":"connect"}', '{"t":0,"type":"user","text":"a","conf":1' + '0'*400 + '}'])`.
These lines should be recorded (as `bad_t` and `bad_field`) and the replay should go on.

### 2. Silence after the `hours` prompt ends the call instead of re-prompting

Breaks: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

Input: connect 0, amd human 0.5, dtmf 1,2,3,4 at 1.0-1.3, dtmf "3" at 2.0, end 30.
After `hours` (said at 2.0) the caller is silent. The code says `goodbye` at 9.0 and hangs up,
with outcome `completed` and `retries: 0`. It does not re-prompt. (No match at that step does
re-prompt with `retry_menu`, so only silence is affected.) This is the lowest-confidence finding:
the spec's general silence rule covers it, but the spec does not describe the `anything_else`
step on its own.

## Open questions (spec silent)

- **AMD timeout or `amd: unknown`.** The code treats both as human: it says `greet_verify` and
  reports `amd: "unknown"`.
- **No beep within `beep_timeout`.** The code still leaves the voicemail when the timeout runs out
  (amd machine at 0.5, no beep, gives `voicemail` at 5.5 and `voicemail_left`).
- **What "speaks first" means.** DTMF during detection counts as a human, and so does a filler
  such as "uh". Low-confidence speech is ignored.
- **Wrong PINs and `max_retries`.** A wrong PIN re-prompts with `retry_verify` and adds to
  `retries`, but does not count toward the `max_retries` hand-off. Only the three-wrong-PIN rule
  applies to it.
- **What counts as a PIN attempt.** A spoken answer with any number of digits ("12") counts as a
  wrong PIN. Keyed digits and spoken digits are not combined. "for" is not read as 4.
- **Silence after some keyed digits.** The partial digits are submitted as a PIN. Example: wrong
  "1111", wrong "2222", then dtmf "1" and silence gives `verify_failed` at 14.0 rather than a
  re-prompt.
- **How retries are counted.** The `max_retries` count is per step and resets whenever the step
  changes. The loop menu → "hours" → "blah" → "blah" → "hours" → ... reached `retries: 4` with
  `max_retries=2` and never handed off.
- **A failed transfer that was already to `front_desk`.** This covers both the agent choice and
  the hand-off after `max_retries`. The code gives up right away (`transfer_failed`) without a
  second `front_desk` attempt.
- **Talking over prompts that ask nothing.** Speech or keys during `transfer_notice`, `goodbye`,
  `transfer_failed` or `voicemail` are ignored and not recorded as interrupts. Keys over a
  question prompt do count as an interrupt.
- **Speech that comes after the prompt has ended.** Low-confidence speech is treated as no match
  and re-prompts. Fillers are ignored.
- **The caller hangs up during the voicemail or a transfer.** The outcome is `abandoned`.
- **Error codes and the clock.** Lines flagged `before_connect`, `dup_connect` or
  `stray_transfer` still move the clock forward, so timers can fire.
- **Which error code wins.** `bad_t` is checked before `bad_type`, and `after_end` before
  `out_of_order`.
- **`ended_at` and `no_answer`.** For a transferred call, `ended_at` is the time of the
  `answered` status. `no_answer` is used only when there was never a connect.
- **Two menu words in one answer.** The first keyword wins: "not billing, I want to cancel" goes
  to billing.
- **Summary details.** `errors:` is printed even when there are no errors, and times of 100 s or
  more make the time column wider.
- **`lines` that is not a list.** An int raises `TypeError`, but the spec defines `lines` as a
  list of strings.
