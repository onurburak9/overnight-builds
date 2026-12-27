# Review of call_flow.py against SPEC.md

Scope: only `SPEC.md` and `call_flow.py`. The code was not changed. Every finding below was
reproduced by calling `run_call` / `summary` directly.

## Contradictions (most severe first)

### 1. `run_call` crashes on a valid-JSON line whose `t` is a huge integer

Spec: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes `bad_json`, `bad_t`, ..."

Input:

```python
run_call(['{"t": 1' + '0' * 400 + ', "type": "connect"}'])
```

Result: `OverflowError: int too large to convert to float`, raised out of `run_call`.
Cause: `_is_num` calls `math.isfinite(v)` on a Python int, which converts it to float. JSON allows
integers of any length (up to Python's 4300-digit limit), so any integer above about 1.8e308 crashes
the run. The spec expects the line to be recorded (for example as `(1, "bad_t")`) and the replay to go on.

### 2. `run_call` crashes on a `user` event whose `conf` is a huge integer

Spec: same sentence, "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

Input:

```python
run_call(['{"t": 0, "type": "connect"}',
          '{"t": 0.5, "type": "user", "text": "hi", "conf": 1' + '0' * 400 + '}'])
```

Result: `OverflowError: int too large to convert to float`, raised from the same `_is_num` check in
`_check`. The spec expects a recorded bad line (for example `(2, "bad_field")`), not an exception.

No other contradiction with a sentence of SPEC.md was found. Checked and consistent: menu keys
(1 billing, 2 cancel, 3 hours, 0 agent), queues (billing, retention, front_desk), the front_desk
fallback after a failed billing/retention transfer, three wrong PINs ending in `verify_failed`,
`max_retries` re-prompts then hand-off to front_desk, `leave_voicemail=False`, beep timeout,
person-speaks-first = human, "uh"/"ok" and low-confidence speech not counted as interrupts, blank
and `#` lines skipped, all nine error codes reachable, result keys, action/interrupt shapes, and the
`summary` layout (a result equal to the spec example renders byte-for-byte the same as the example).

## Open questions (spec silent)

1. AMD timeout with no result: the code sets `amd` to `"unknown"` and greets as a human. An `amd`
   event with `result: "unknown"` also goes down the human path.
2. Is DTMF before the AMD result "speaking first"? The code treats it, and filler or low-confidence
   speech, as human.
3. Which prompts can be talked over: the code records interrupts and acts on input only during
   `greet_verify`, `retry_verify`, `menu`, `retry_menu` and `hours`. Speech or keys during
   `transfer_notice`, `goodbye` or `transfer_failed` are ignored (e.g. "wait actually hours" at 4.0
   during a transfer_notice at 3.5 does nothing).
4. Does a wrong PIN count as a "no match" re-prompt toward `max_retries` and toward `retries`? In the
   code it does not: one wrong PIN followed by silence gives three `retry_verify` prompts before the
   hand-off, with `retries: 2`.
5. Are re-prompts counted per step or per call? The code resets the counter on each new step (verify,
   menu, and menu again after `anything_else`), so a call can have more than `max_retries` re-prompts
   in total.
6. A partial keyed PIN followed by silence: the code submits the partial digits as a wrong PIN.
   A spoken PIN of the wrong length is also a wrong PIN. PIN length follows `len(pin)`, not a fixed 4.
7. After the `hours` prompt: silence ends the call (`goodbye`, `completed`) instead of re-prompting;
   an unclear or low-confidence answer, or a non-menu key, goes back to `menu` and is not counted as a
   retry. The spec names no re-prompt for `anything_else`.
8. Low-confidence speech after a prompt has ended is treated as no match and re-prompts (counts as a
   retry). Filler after a prompt is ignored entirely and does not reset the silence timer.
9. When a hand-off to `front_desk` itself fails (agent choice, or the max-retries hand-off), the code
   gives up at once rather than trying `front_desk` a second time.
10. A non-`answered` transfer status (busy, no_answer, failed) and the `transfer_timeout` are all
    treated as a failed transfer. A late transfer result that arrives after the timeout started the
    fallback is taken as the fallback's result.
11. Caller `hangup` during a transfer notice, a pending transfer or a voicemail gives `abandoned`.
    A hangup while the last prompt plays keeps the planned outcome (e.g. `verify_failed`) with
    `hung_up_by: "caller"`.
12. If the log ends while a closing prompt plays, the agent's hangup is still recorded at the prompt's
    end, after the log's `end` time (goodbye at 9.0, `end` at 9.5, hangup and `ended_at` 11.0).
13. `no_answer` is used only when the log has `end` but never `connect`; a connected log that stops
    mid-call is `incomplete`, with `ended_at` the last event time (or `None` for an empty log).
14. Error precedence: a malformed line after `end` gets its format code (`bad_json`, `bad_field`, ...)
    rather than `after_end`; `bad_t` is checked before `bad_type`; `before_connect` before
    `stray_transfer`. `end` before `connect` is accepted and gives `no_answer`.
15. Field validation details: `conf` must be in [0, 1], `t` must be >= 0, DTMF digits are limited to
    `0-9 * #`, non-object JSON lines are `bad_json`.
16. Events at exactly the same time as a pending timer are handled before the timer fires; events after
    the call has finished (other than after `end`) are dropped without an error.
17. `summary`: no `errors:` block when there are none; times of 100 s or more widen the time column;
    the hangup row has an empty detail.
