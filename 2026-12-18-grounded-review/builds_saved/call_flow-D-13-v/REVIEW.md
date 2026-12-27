# Review of call_flow.py against SPEC.md

Scope: SPEC.md and call_flow.py only. Findings are ordered most severe first. No code changed.
The spec's own summary example was replayed and the code reproduces it exactly, layout included.

## Contradictions

### 1. A large integer in `t` or `conf` crashes `run_call`

Spec: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes `bad_json`, `bad_t`, ..."

`_is_number` calls `math.isfinite(v)` on any int. An int too large for a float raises
`OverflowError`, which nothing catches, so the whole replay dies. The line should be recorded
(as `bad_t` or `bad_field`) instead.

Input (one line, `t` is `1` followed by 400 zeros):

```
{"t": 1000...000, "type": "connect"}
```

Result: `OverflowError: int too large to convert to float`.

Same crash through `conf`:

```
{"t": 0, "type": "connect"}
{"t": 1, "type": "user", "text": "x", "conf": 1000...000}
```

### 2. Silence after the `hours` prompt ends the call instead of re-prompting

Spec: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries` re-prompts, hand off to `front_desk`."

In `fire()`, a `no_input` in phase `anything_else` calls `close(t, "goodbye", "completed")`.
The code marks this as a "Decision", but the spec already covers silence after a prompt: it should
re-prompt. (A no-match in the same step does re-prompt, so the code treats silence and no-match
differently here, which the spec does not.)

Input (defaults):

```
{"t": 0,   "type": "connect"}
{"t": 0.5, "type": "user", "text": "hi"}
{"t": 3,   "type": "dtmf", "digit": "1"}
{"t": 3.1, "type": "dtmf", "digit": "2"}
{"t": 3.2, "type": "dtmf", "digit": "3"}
{"t": 3.3, "type": "dtmf", "digit": "4"}
{"t": 6,   "type": "dtmf", "digit": "3"}
{"t": 30,  "type": "end"}
```

Result: `hours` at 6.0, `goodbye` at 13.0, hangup at 15.0, outcome `completed`, retries 0. A
re-prompt was expected at 13.0.

## Open questions (spec silent)

- **Wrong PIN vs. retry limit.** The spec says three wrong PINs end the call, and separately that
  no match re-prompts up to `max_retries`. It doesn't say whether a wrong PIN counts as a "no match"
  toward `max_retries` or toward `retries`. The code counts wrong PINs only toward the PIN limit
  (with `max_retries=0`, two wrong PINs give two `retry_verify` prompts and `retries: 0`).
- **What the re-prompt counter is.** It isn't said whether `max_retries` counts per step, per call,
  or only consecutive failures. The code counts per step and resets on every step change. Going
  menu -> `anything_else` -> menu starts the count again, so a call can have more than
  `max_retries` menu re-prompts (4 `retry_menu` prompts with the default of 2).
- **Fallback when the failed transfer was already `front_desk`.** "If a transfer fails, try
  `front_desk` once" doesn't say whether a failed `front_desk` transfer is retried once more. The
  code gives up straight away (agent request, busy -> `transfer_failed`).
- **Talking over prompts that don't listen.** `transfer_notice`, `goodbye` and `transfer_failed`
  are prompts, and the spec says the caller can talk over prompts. It doesn't say what talk-over
  does for these. The code ignores the speech and records no interrupt.
- **No AMD verdict in time, or `amd: unknown`.** The code sets `amd` to `unknown` and greets the
  caller as a human.
- **No beep in time.** The code leaves the voicemail anyway.
- **Low-confidence speech after a prompt ends.** The spec only says it must not interrupt. The
  code treats it as a no-match and re-prompts.
- **DTMF during prompts and detection.** The code counts a key press as a barge-in interrupt, and
  as "speaks first" (human) during detection.
- **PIN entry details.**
  - Keyed digits are submitted automatically after `len(pin)` digits, on `#`, or on `no_input`.
  - A partial keyed PIN followed by silence counts as a wrong PIN.
  - A spoken PIN of the wrong length counts as a wrong PIN.
  - Number words ("one") are accepted. Spoken menu digits are not (saying "one" at the menu is a
    no-match).
- **`transfer_timeout`.** The parameter exists but no behaviour is given. The code treats a
  timeout as `no_answer`, which then gets the `front_desk` fallback.
- **Hang-ups at the edges.** A caller hang-up during voicemail, the beep wait or a transfer gives
  `abandoned`. A hang-up during a farewell keeps the farewell's outcome, with `by: caller`.
- **Equal timestamps.** An event at exactly a timer deadline is handled before the timer fires.
  The `end` event fires timers up to and including its own time.
- **Which error code wins.** When a line has more than one problem, the code checks in this order:
  validation, then `after_end`, then `out_of_order`, then `dup_connect` / `before_connect`, then
  `stray_transfer`.
- **Ending without an `end` event.** The outcome is `incomplete`, ended at the last accepted
  event, and timers past that point never fire.
