# Review of call_flow.py against SPEC.md

Scope: SPEC.md and call_flow.py only. No code was changed. Default parameters are used unless noted.
Inputs are shown as JSON Lines; `L(...)` means one event per line, in order.

Check: the spec's example summary reproduces exactly. Input: connect 0, amd human 1.0,
user "1 2 3 4" at 2.5, a bad line, dtmf 1 at 3.5, transfer busy 6.0, transfer answered 9.0, end 9.5.
The layout, actions, interrupts (2) and errors (`line 4: bad_json`) all match.

## Contradictions (most severe first)

### 1. Utterances made only of "uh" and "ok" interrupt prompts and use up retries

Spec: "Prompts last `prompt_len`; the caller can talk over them, but "uh" / "ok" or low-confidence
speech shouldn't interrupt."

The filler check compares the whole normalised utterance with a fixed set (`FILLERS`), so a
lone `uh` or `ok` is caught. But `uh ok` (from "Uh, ok") is not in the set, so it is treated as real
speech. It interrupts the prompt. Then, because it matches nothing, it also counts as a no-match
re-prompt. The same happens to `um okay` and `ok uh`.

Input:
```
{"t": 0, "type": "connect"}
{"t": 0.5, "type": "amd", "result": "human"}
{"t": 1.0, "type": "user", "text": "Uh, ok"}
{"t": 1.2, "type": "user", "text": "um okay"}
{"t": 20, "type": "end"}
```
Result: `interrupts` = `[{t: 1.0, prompt: greet_verify}, {t: 1.2, prompt: retry_verify}]` and
`retries` = 2. After the next silence, the caller is handed off to `front_desk` (`transfer_notice`
at 8.2, transfer at 10.2). If they were ignored as fillers, there would be no interrupts and no
retries, and the call would still be on `greet_verify`.

### 2. A failed `front_desk` transfer is not retried on `front_desk`

Spec: "If a transfer fails, try `front_desk` once before giving up."

`_transfer_result` falls back only when `self.queue != FRONT_DESK`. A failed transfer to
`front_desk` therefore goes straight to `transfer_failed`. This covers an "agent" menu choice
(key 0) and every retry hand-off. Read literally, the sentence covers every failed transfer, so
one more try on `front_desk` should come first. The module docstring states this exception as a
deliberate choice, but SPEC.md does not make that exception. If the authors meant "fall back to
`front_desk` when a different queue fails", the spec should say so.

Input:
```
{"t": 0, "type": "connect"}
{"t": 0.5, "type": "amd", "result": "human"}
{"t": 1.0, "type": "dtmf", "digit": "1"}
{"t": 1.1, "type": "dtmf", "digit": "2"}
{"t": 1.2, "type": "dtmf", "digit": "3"}
{"t": 1.3, "type": "dtmf", "digit": "4"}
{"t": 2.0, "type": "dtmf", "digit": "0"}
{"t": 5.0, "type": "transfer", "status": "busy"}
{"t": 30, "type": "end"}
```
Result: one `transfer front_desk` at 4.0, then `say transfer_failed` at 5.0, `hangup` at 7.0, and
outcome `transfer_failed`. There is no second `transfer front_desk` action.

## Open questions (spec silent)

- AMD timeout: with no `amd` result by `amd_timeout`, the code sets `amd` to `"unknown"` and
  treats the caller as human. `amd: unknown` is handled the same way.
- Speaking first: low-confidence or empty speech during detection does not count as the person
  speaking first. A filler ("uh") does count, and so does a key press.
- No beep within `beep_timeout`: the code leaves the voicemail anyway.
- Log ends during a closing prompt: the agent's pending hangup is recorded at the prompt's end,
  which can be after the `end` event. For example: machine, beep at 1, `end` at 2. The result is
  `voicemail_left` with `ended_at` 13.0. The same applies to `goodbye` and `transfer_failed`.
- Caller hangup during a closing prompt or a voicemail: the code keeps the decided outcome. A
  hangup during detection, voicemail wait, the transfer notice or a transfer gives `abandoned`.
- Wrong PINs and retries: a wrong PIN re-prompts with `retry_verify` but does not count toward
  `max_retries` or `retries`.
  - A partial keyed PIN followed by silence counts as a wrong PIN.
  - `#` submits early and `*` clears.
  - A spoken PIN is every digit and number word in the utterance joined together, so
    "2 dogs, pin 1234" gives "21234".
- Retry budget: the code counts `max_retries` separately for each step (verify, menu), not for
  the whole call. Leaving and coming back to the menu (hours, then "yes") resets the count.
- Prompts that can't be interrupted: `goodbye`, `transfer_notice`, `transfer_failed` and
  `voicemail` ignore caller input, and no interrupt is recorded. The spec says only that "the
  caller can talk over them".
- Key presses during a prompt: they interrupt and are recorded as interrupts.
- Low-confidence speech after a prompt counts as a no-match and re-prompts. A filler after a
  prompt is ignored.
- Confidence exactly equal to `min_conf` counts as confident.
- The "anything else" step after `hours`: it reuses the `hours` prompt, answers yes/no by word
  lists, and re-prompts with `retry_menu`, moving the call to the `menu` step.
- Menu speech: the first menu word in the utterance wins. "Can someone tell me the hours" goes
  to agent, and "open a billing dispute" goes to hours.
- Which error code applies when:
  - A negative `t` is `bad_t`.
  - An integer `t` too large for a float raises inside validation and is recorded as
    `bad_field` rather than `bad_t` (`{"t": 1e400-as-integer, "type": "end"}` gives
    `(2, "bad_field")`).
  - A valid JSON non-object is `bad_json`.
  - Events after the call is over but before `end` are silently ignored, except `transfer`,
    which is `stray_transfer`.
  - `amd` or `beep` after the decision is made are ignored, not recorded as errors.
  - Any unexpected exception on a line is recorded as `bad_field`.
- Summary layout for times of 100 s or more: `%6.3f` widens the time column, which shifts the
  rest of the line.
