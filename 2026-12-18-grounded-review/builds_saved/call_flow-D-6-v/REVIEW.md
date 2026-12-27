# Review of call_flow.py against SPEC.md

Scope: only SPEC.md and call_flow.py were read. No code was changed. Each finding was checked by
running `run_call` on the input shown. The layout example in SPEC.md was rebuilt as a log (connect
0, amd human 1.0, a bad line 4, PIN spoken 2.5, "billing" 3.5, busy 6.0, answered 9.0) and
`summary` gives exactly the block in SPEC.md.

## Contradictions (most severe first)

### 1. `run_call` crashes on a very large integer `t` or `conf`

Breaks: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

`_valid_t` and `_field_ok` call `math.isfinite()` on the raw JSON number. For an int too large
for a float, this raises `OverflowError`. That happens in the line-checking loop, outside the
`try/except` around `apply()`, so the exception reaches the caller and no result comes back.

- `run_call(['{"t":0,"type":"connect"}', '{"t": 1' + '0'*400 + ', "type": "end"}'])`
  raises `OverflowError: int too large to convert to float`. It should record `(2, "bad_t")`.
- `run_call(['{"t":0,"type":"connect"}', '{"t":0.5,"type":"user","text":"hi","conf": 1' + '0'*400 + '}', '{"t":30,"type":"end"}'])`
  raises the same error. It should record `(2, "bad_field")`.

(`1e400` parses to `inf` and is rejected correctly. Only big integer literals crash.)

### 2. Silence after the hours prompt ends the call instead of re-prompting

Breaks: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

After `hours`, the code goes to step `anything_else`. There, a `no_input` timeout says `goodbye`
and ends the call as `completed`. It does not re-prompt, does not count a retry, and never reaches
the `front_desk` handoff. A no-match in that step replays `menu` and resets the per-step retry
count, which is also not counted as a re-prompt.

- Log: connect 0; amd human 0.5; dtmf 1,2,3,4 at 1.0–1.3; dtmf `3` at 2.0; end 60.
  The result is `completed`, `retries: 0`, and the actions are greet_verify, menu, hours, goodbye,
  hangup. By SPEC.md's general rule, silence after the `hours` prompt should re-prompt.

Severity is lower than #1. SPEC.md names the step `anything_else` but does not describe it, so
this rests on the general silence rule covering every input prompt.

## Open questions (spec silent)

- Whether the original transfer counts as the `front_desk` try. SPEC.md: "If a transfer fails, try
  `front_desk` once before giving up." When the failed transfer was already to `front_desk`
  (an "agent" choice, or the `max_retries` handoff), the code gives up at once with
  `transfer_failed` and does not retry `front_desk`.
- Whether a wrong PIN counts as a re-prompt toward `max_retries`. The code counts wrong PINs
  separately (three end the call) and never adds them to `retries`. So with `max_retries=0`, two
  wrong PINs still get `retry_verify` twice.
- Whether `max_retries` counts per step (verify and menu each get their own count, as in the code)
  or per call.
- What happens when no beep arrives within `beep_timeout`. The code leaves the voicemail anyway.
  What happens on an AMD timeout or `unknown`. The code greets as human and records
  `amd: "unknown"`.
- Whether DTMF, a filler or low-confidence speech during detection counts as the person "speaking
  first". The code treats all three as human.
- Whether the caller can interrupt `transfer_notice`, `goodbye`, `transfer_failed` or `voicemail`.
  The code ignores input during them and records no interrupt.
- How low-confidence speech is handled when no prompt is playing (the code treats it as a
  no-match), and whether `conf == min_conf` counts as low (the code says it does not).
- How spoken input is interpreted. SPEC.md gives no word lists. Examples of the code's choices:
  "oh"/"o" count as 0, so "Oh, 1234" reads as PIN `01234`; "close my account" maps to hours; the
  first intent word wins.
- Whether a partly keyed PIN followed by silence is a wrong PIN (the code says it is) or silence.
- Outcomes for a caller hangup during detection, during the voicemail or while a transfer is
  pending. The code returns `abandoned` for all three.
- Which code wins when a line breaks more than one rule (the code checks `out_of_order` before
  `after_end`). Whether events after the call has ended, or stray `beep`/`amd` events, should be
  recorded as errors. The code drops them silently, except transfers, which become
  `stray_transfer`.
- How the summary lays out times of 100 s or more (the column widens) and what the `errors:`
  section shows when there are no errors (the heading alone).
