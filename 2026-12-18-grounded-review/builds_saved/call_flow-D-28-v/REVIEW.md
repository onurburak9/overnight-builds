# Review of call_flow.py against SPEC.md

Scope: I read only SPEC.md and call_flow.py, and ran the inputs below against `run_call`. Every
input is a list of JSON lines with the default parameters (`prompt_len=2`, `no_input=5`,
`max_retries=2`, `transfer_timeout=20`). The spec's own summary example comes out exactly (same
actions, counts and layout) from: connect 0, user "hello" 1.0, user "1234" 2.5, a bad line,
user "billing" 3.5, transfer busy 6.0, transfer answered 9.0, end 9.0.

## Contradictions (most severe first)

### 1. Silence after the `hours` prompt ends the call instead of re-prompting

Spec: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

The code listens after `hours` (step `anything_else`), but in `fire("silence")` (line 204) it
treats silence there as "no": it says `goodbye` and ends the call as `completed`. It does not
re-prompt, and it does not count a retry. The spec gives this rule with no exception for `hours`.

Input:
```
{"t":0,"type":"connect"}
{"t":0.5,"type":"amd","result":"human"}
{"t":1.0,"type":"user","text":"1234"}
{"t":1.5,"type":"dtmf","digit":"3"}
{"t":30,"type":"end"}
```
Got: `hours` at 1.5, then `goodbye` at 8.5, `hangup` at 10.5, outcome `completed`, retries 0.
By the spec's rule, silence at 8.5 should bring a re-prompt and a retry, and after
`max_retries` re-prompts a hand-off to `front_desk`.

(This is a contradiction only if the agent listens after `hours` at all. The code does listen,
since `hours` is in `LISTENING_PROMPTS` and a no-match there gets `retry_menu`, so the silence
rule applies to it.)

### 2. A failed transfer to `front_desk` gives up without the one try at `front_desk`

Spec: "If a transfer fails, try `front_desk` once before giving up."

`transfer_result` (line 289) falls back only when the target was not `front_desk`. So a failed
transfer to `front_desk` (an "agent" choice, or the hand-off after retries run out) gives up at
once.

Input:
```
{"t":0,"type":"connect"}
{"t":0.5,"type":"amd","result":"human"}
{"t":1.0,"type":"dtmf","digit":"1"}
{"t":1.1,"type":"dtmf","digit":"2"}
{"t":1.2,"type":"dtmf","digit":"3"}
{"t":1.3,"type":"dtmf","digit":"4"}
{"t":1.5,"type":"dtmf","digit":"0"}
{"t":4.0,"type":"transfer","status":"busy"}
{"t":30,"type":"end"}
```
Got: one `transfer` to `front_desk` at 3.5, then `transfer_failed` at 4.0 and outcome
`transfer_failed`. Read literally, the sentence covers any failed transfer, so a second transfer
to `front_desk` should come before the agent gives up. If the spec meant "fall back to
front_desk when another queue fails", the code is right. The sentence does not say that, so I
list it here, below finding 1.

## Open questions (spec silent)

- **AMD timeout.** When `amd_timeout` passes with no result, the code sets `amd: "unknown"` and
  treats the callee as human. An `amd` result of `unknown` is also treated as human.
- **Speech before the AMD result.** Any `user` event during detection, even a filler or
  low-confidence speech, marks the callee human. Its text is then discarded and not used as
  input. Keys pressed during detection are ignored.
- **Talking over prompts other than the listening ones.** The spec says "the caller can talk
  over them" about prompts in general. The code records interrupts only on `greet_verify`,
  `retry_verify`, `menu`, `retry_menu` and `hours`. Speech during `transfer_notice`, `goodbye` or
  `transfer_failed` is ignored and not recorded. For example, user "wait actually cancel" at 4.5,
  during a `transfer_notice` that started at 4.0, gives no interrupt, and the billing transfer
  goes ahead.
- **Barge-in edges.** An event counts as an interrupt only strictly inside the prompt, so speech
  at the same instant the prompt starts is not one. Keys also barge in.
- **Low-confidence speech and fillers after a prompt ends.** Low-confidence speech counts as a
  no-match and a retry. Fillers are ignored and do not count. A confidence exactly at `min_conf`
  is accepted. A missing `conf` counts as confident.
- **Wrong PIN versus no match.** A wrong PIN re-prompts with `retry_verify` but adds nothing to
  `retries` or to the `max_retries` count. So, with the defaults, two wrong PINs and then three
  silences give four `retry_verify` prompts before the hand-off.
- **Partial keyed PIN.** A partial PIN at silence, or `#` after fewer digits, counts as a wrong
  PIN, not as silence. After a key, silence is timed from the key, not from the end of the
  prompt. `*` clears the digits and restarts the timer.
- **Spoken PIN parsing.** Digits and number words are joined together, so "one thousand two
  hundred thirty four" reads as `124`.
- **Retry count resets when a step is entered again.** Two menu no-matches, then "hours", then
  two more no-matches give four `retry_menu` prompts with no hand-off, because no-match in
  `anything_else` goes back into `menu` with its counter reset.
- **Menu vocabulary.** The code matches the first keyword it finds: "close my account" goes to
  `hours` (via "close"), and "I don't want billing, I want an agent" goes to `billing`. Spoken
  numbers ("one") in the menu are a no-match.
- **What `anything_else` accepts.** Yes or no words, or a menu choice. "ok" is a filler and is
  ignored there.
- **Error codes for values outside the obvious cases.** A `t` that is a huge integer (for
  example `1` followed by 400 zeros) is recorded as `bad_field`, not `bad_t`, because
  `math.isfinite` overflows inside the catch-all. Negative `t`, a string `t`, valid JSON that is
  not an object (recorded as `bad_json`), and `conf` outside 0 to 1 (`bad_field`) are not defined
  by the spec. On a line that is both malformed and after `end`, the malformed code wins.
- **Effect of a rejected `stray_transfer` line.** Timers are advanced to the stray line's time
  before it is rejected, and `last_t` is not updated. So a stray line can change the outcome, and
  later earlier-timed lines are not flagged `out_of_order`. Example: connect 0, amd human 0.5,
  transfer answered 50 (recorded `stray_transfer`), user "1234" at 1.0, end 60. The whole
  silence, retry and transfer chain runs to t=45.5 and the outcome is `transfer_failed`; the PIN
  at 1.0 is accepted but ignored. The spec says bad lines are recorded. It does not say whether
  they must have no effect.
- **Events after the call is over** (after a hangup, or after the agent hung up) are accepted
  silently and not recorded as errors.
- **No `end` line.** The log is treated as ending at its last accepted event, and the result is
  `incomplete` if the call is still open. With no connect, the outcome is `no_answer` and
  `ended_at` is None.
- **Hangup during the voicemail or the beep wait.** It gives `abandoned` with `hung_up_by:
  "caller"`. During a transfer it also gives `abandoned`. During a closing prompt it keeps the
  closing outcome.
- **`hung_up_by`.** It is None for `transferred`, `incomplete` and `no_answer`, and `"agent"` for
  the outcomes where the agent hangs up.
- **Bad arguments.** `run_call(5)` raises TypeError, and bad keyword values such as
  `amd_timeout=None` would raise too. The spec's "never crash" is about messy logs, and it
  defines `lines` as a list of strings.
- **Summary with times of 100 s or more.** `%6.3f` widens the column, so the table no longer
  lines up.
