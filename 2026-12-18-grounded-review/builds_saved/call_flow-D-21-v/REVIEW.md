# Review of call_flow.py against SPEC.md

Scope: SPEC.md and call_flow.py only. No code was changed. Every input below was run against the
module as it stands. `J(...)` means `json.dumps({...})`.

The worked example in SPEC.md reproduces exactly, line for line, with this log: connect 0,
amd human 1, user "1234" 2.5, a bad JSON line 4, dtmf "1" 3.5, transfer busy 6, transfer answered 9.
So the layout of `summary`, the action/interrupt shapes and the billing -> front_desk fallback agree
with the spec.

## Contradictions

### 1. Silence after the `hours` prompt ends the call instead of re-prompting (medium)

Spec sentence broken:

> On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries` re-prompts,
> hand off to `front_desk`.

`hours` is a prompt the agent listens after (step `anything_else`). When `no_input` passes with no
input, `failure(silence=True)` says `goodbye` and hangs up with outcome `completed`
(call_flow.py lines 250-253). No re-prompt is played, `retries` stays 0, and `max_retries` is never
reached. A no-match at the same step does re-prompt, so silence and no-match are treated
differently, where the spec treats them the same.

Input:

```
J(t=0, type="connect")
J(t=0.5, type="amd", result="human")
J(t=1, type="dtmf", digit="1"), J(t=1.1, ...digit="2"), J(t=1.2, ...digit="3"), J(t=1.3, ...digit="4")
J(t=2, type="dtmf", digit="3")          # hours
J(t=30, type="end")
```

Result: actions `greet_verify 0.5, menu 1.3, hours 2.0, goodbye 9.0, hangup 11.0`, outcome
`completed`, retries 0. Per the spec sentence the agent would re-prompt at 9.0 (and hand off to
`front_desk` after `max_retries` re-prompts).

No other place was found where the code contradicts a sentence SPEC.md actually states.

## Open questions (spec silent)

- **AMD timeout.** When no `amd` event arrives within `amd_timeout`, the code records `amd: "unknown"`
  and treats the callee as human. The spec says to wait "up to `amd_timeout`" but not what happens
  then. An explicit `amd` result of `unknown` is also treated as human.
- **DTMF before AMD.** A keypress during `detect` is treated like speech ("they're human"). The
  spec only mentions speaking.
- **What was said before AMD.** If the person's first words are their PIN (user "1234" at 0.2),
  the code greets and asks again; the utterance is not used.
- **Wrong PIN vs "no match".** A wrong PIN re-prompts `retry_verify` but is not counted in
  `retries` and does not count toward `max_retries`; only the separate three-wrong-PINs rule
  applies. Whether a wrong PIN is a "no match" is not settled.
- **Retry counting scope.** `max_retries` is counted per step (reset when the step changes, e.g.
  verify -> menu, or after a `yes` in `anything_else`), while `retries` in the result is a whole-call
  total. The spec does not say which.
- **Fallback when the first transfer was already `front_desk`.** "If a transfer fails, try
  `front_desk` once before giving up." The code makes no second attempt when the failed transfer
  was itself to `front_desk` (agent chosen with key 0, or a retries hand-off): it says
  `transfer_failed` at once. Input: verify, dtmf "0" at 1.5, transfer busy at 4 -> outcome
  `transfer_failed`, one transfer action only. Whether "try front_desk once" means another attempt
  to the same queue is not settled.
- **Talking over non-listening prompts.** "The caller can talk over them" is said of prompts in
  general. Speech or keys during `transfer_notice`, `goodbye`, `transfer_failed` or `voicemail` are
  ignored: no interrupt is recorded and the prompt is not cut. The spec does not say what an
  interruption of those prompts would do.
- **Filler or low-confidence input when no prompt is playing.** Filler ("uh", "ok") is ignored
  entirely; low-confidence speech counts as a no-match and re-prompts. The spec only says neither
  should interrupt a prompt. Confidence exactly equal to `min_conf` counts as confident.
- **Timer boundaries.** An event exactly at a wait deadline (AMD, beep, no-input, transfer) still
  counts; prompt-end timers fire at their deadline before an event at the same time.
- **Beep timeout.** With no beep within `beep_timeout`, the voicemail is left anyway.
  `leave_voicemail=False` hangs up at the AMD result without waiting for a beep.
- **Caller hang-up during an ending prompt.** A hang-up during `goodbye` / `transfer_failed` /
  `voicemail` keeps the pending outcome (e.g. `voicemail_left` even if the voicemail was cut short),
  with `hung_up_by: "caller"`.
- **Log without `end`.** Treated as ending at the last valid event; outcome `incomplete` (or
  `no_answer` if never connected), timers past that time do not fire.
- **Error-code definitions and precedence.** The spec lists codes but not their exact triggers or
  order. In the code: negative `t` is `bad_t`; `conf` outside 0-1 and DTMF digits other than
  `0-9*#` are `bad_field`; field checks run before `after_end` / `out_of_order` /
  `before_connect`; events after the call has finished (but before `end`) are ignored with no error,
  including a second `transfer` event, which is not reported as `stray_transfer`. Any internal
  exception while handling a line is recorded as `bad_field`; for example a `t` that is a 400-digit
  integer raises inside the `t` check and is recorded as `(1, "bad_field")`, not `bad_t`.
- **Summary details not shown in the example.** Outcomes other than `transferred` print with no
  `-> queue`; the `errors:` block is omitted when there are none; a hangup row prints with no
  detail.
- **Spoken PIN parsing.** All digits and number words in the utterance are joined ("I have 2 kids,
  pin 1234" -> "21234"); a spoken PIN of the wrong length is a wrong PIN.
