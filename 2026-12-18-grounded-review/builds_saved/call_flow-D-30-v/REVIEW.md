# Review of call_flow.py against SPEC.md

Scope: only SPEC.md and call_flow.py were read. No code was changed.

What was run: the module on the example call from SPEC.md, a few hand-written probes, and a
random fuzz of 30,000 messy logs (with `summary` called on every result).

- The example reproduces the SPEC.md summary exactly, layout included.
- The fuzz found no crash.
- One crash was found by hand. It is finding 1.

## Contradictions (most severe first)

### 1. A huge integer `t` or `conf` crashes `run_call`

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes
`bad_json`, `bad_t`, `bad_type`, `bad_field`, ..."

`_number()` calls `float(value)` without a guard. `json.loads` turns an integer literal too large
for a float (more than about 309 digits) into a Python `int`. `float()` on that int raises
`OverflowError`, and nothing catches it, so the error escapes `run_call`.

Input that shows it:

```python
run_call(['{"t": ' + "9" * 400 + ', "type": "connect"}'])
# OverflowError: int too large to convert to float   (expected: errors [(1, "bad_t")])

run_call(['{"t": 0, "type": "connect"}',
          '{"t": 1, "type": "user", "text": "hi", "conf": ' + "9" * 400 + '}'])
# OverflowError   (expected: errors [(2, "bad_field")])
```

No other place was found where the code contradicts something SPEC.md says.

## Open questions (spec silent)

The code's choices are noted here for reference. SPEC.md does not settle any of these points.

- **A failed transfer that was already to `front_desk`.** "If a transfer fails, try `front_desk`
  once before giving up." The code skips the retry when the failed queue is `front_desk` (key 0,
  or the hand-off after retries) and gives up at once.
  - Example: PIN keyed, then key `0`, then transfer `busy`. Result: `transfer_failed`, with only
    one transfer action.
  - The sentence does not say whether that first try counts as the one `front_desk` try.
- **Which prompts can be talked over.** "the caller can talk over them" names no prompts. The code
  allows barge-in only on `greet_verify`, `retry_verify`, `menu`, `retry_menu` and `hours`.
  - Speech during `transfer_notice`, `goodbye`, `transfer_failed` or `voicemail` is ignored and
    records no interrupt.
  - Example: "billing", then "no wait cancel" 0.5 s later. Result: the transfer still goes to
    `billing`.
- **Keys as interrupts.** A key pressed during a prompt is recorded as an interrupt. The spec only
  speaks of the caller talking.
- **Low-confidence speech after a prompt ends.** The spec says only that it shouldn't interrupt.
  The code treats it as a no-match, which re-prompts and counts as a retry.
- **Fillers after a prompt.** "uh" / "ok" are ignored at all times. They neither count as input nor
  restart the silence timer.
- **What counts toward `max_retries`.** The code counts consecutive re-prompts and resets the count
  whenever the call moves on.
  - So a caller can get more than `max_retries` re-prompts in one call before the hand-off.
  - The `retries` field counts all re-prompts.
- **Wrong PINs and the retry limit.** A wrong PIN re-prompts with `retry_verify`, but it does not
  count as a retry or toward `max_retries`. Only the three-wrong-PIN rule applies to it.
- **Partial or extra spoken digits.** Any digits spoken during verify count as a PIN attempt. For
  example, "one two" is a wrong PIN, not a no-match.
- **Ending the AMD wait.** When the AMD times out, or returns `unknown`, the caller is treated as
  human and `amd` is set to `"unknown"`.
  - Any speech counts as the person speaking first, including "uh" and low-confidence speech.
  - A key press counts too.
- **No beep.** When no beep comes within `beep_timeout`, the voicemail is left anyway at the
  deadline.
- **Hangups.**
  - A hangup during the voicemail or a pending transfer gives `abandoned`.
  - A hangup during `goodbye` or `transfer_failed` keeps that outcome.
- **The end of the log.**
  - An `end` line before `connect` is not an error, and the call is `no_answer`.
  - A log that stops before the call is over is `incomplete`.
  - Events after the call has finished (other than `transfer`) are ignored and not recorded as
    errors.
- **How error codes are chosen.**
  - When several codes apply to one line, the checks run in a fixed order and the line gets the
    first code that fits.
  - Line numbers are 1-based and count blank and comment lines.
  - A negative `t`, or a `t` given as a string, is `bad_t`.
- **Summary layout for long times.** The `t` column is 6 characters wide. Times of 100 s or more
  push their rows out of line.
