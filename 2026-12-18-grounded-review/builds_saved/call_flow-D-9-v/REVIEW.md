# Review of call_flow.py against SPEC.md

Scope: only SPEC.md and call_flow.py were read. Inputs below are JSON Lines, one event per line,
run with the default parameters (`prompt_len=2.0`, `no_input=5.0`, `max_retries=2`). The SPEC.md
example log (connect, human, PIN, a bad line 4, billing, busy, answered at 9.0) reproduces the
`summary` layout exactly, so that part is not listed.

## Contradictions (most severe first)

### 1. Silence after the `hours` prompt hangs up instead of re-prompting

SPEC.md: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

`hours` is a prompt, but in the `anything_else` step a silence goes to `goodbye` and hangs up
with outcome `completed` (`reprompt()`, the `if silence: self.goodbye(t, "completed")` branch).
No re-prompt is spoken and the `max_retries` hand-off to `front_desk` can't happen.

Input:
```
{"t": 0, "type": "connect"}
{"t": 0, "type": "amd", "result": "human"}
{"t": 2.5, "type": "user", "text": "1234"}
{"t": 5.0, "type": "user", "text": "hours"}
{"t": 30, "type": "end"}
```
Result: `say hours` at 5.0, then `say goodbye` at 12.0 and `hangup` at 14.0. The outcome is
`completed` and `retries` is 0. Under the quoted sentence, 12.0 should bring a re-prompt, and
after `max_retries` re-prompts a hand-off to `front_desk`.

### 2. The caller can't talk over the `transfer_notice`, `goodbye` or `transfer_failed` prompts

SPEC.md: "Prompts last `prompt_len`; the caller can talk over them, but "uh" / "ok" or
low-confidence speech shouldn't interrupt."

The sentence covers prompts in general. The code accepts input only in its `listen` state. The
prompts said through `handoff()` (`transfer_notice`) and `goodbye()` (`goodbye`,
`transfer_failed`) are said with `interruptible=False` and their own states. Clear,
high-confidence speech over them is dropped: no interrupt is recorded and nothing changes.

Input (talking over `transfer_notice`):
```
{"t": 0, "type": "connect"}
{"t": 0, "type": "amd", "result": "human"}
{"t": 2.5, "type": "user", "text": "1234"}
{"t": 5.0, "type": "user", "text": "billing"}
{"t": 5.5, "type": "user", "text": "wait, actually cancel", "conf": 0.95}
{"t": 10, "type": "transfer", "status": "answered"}
{"t": 10, "type": "end"}
```
Result: `transfer_notice` plays from 5.0 to 7.0. The speech at 5.5 is ignored, so `interrupts`
is `[]`, and the call still goes to `billing` at 7.0.

Input (talking over `goodbye`): the same first four lines, then
`{"t": 7.5, "type": "user", "text": "no"}`,
`{"t": 8.0, "type": "user", "text": "oh wait, billing please"}` and
`{"t": 20, "type": "end"}`.
Result: `goodbye` plays from 7.5 to 9.5. The speech at 8.0 is ignored, so `interrupts` is `[]`,
and the call hangs up at 9.5 as `completed`.

SPEC.md doesn't say what such an interruption should then do. What contradicts it is that the
interruption isn't possible at all.

## Open questions (spec silent)

- **Retry after a front_desk transfer fails.** When the transfer that fails is itself to
  `front_desk` (menu key 0, "agent", or the `max_retries` hand-off), the code gives up at once:
  `transfer_failed` prompt, then hangup. "If a transfer fails, try front_desk once before giving
  up" could be read as also asking for one more `front_desk` try in this case. SPEC.md doesn't
  say which reading it means.
- **Retry count scope.** The `max_retries` count is kept per step, and moving into
  `anything_else` and back into `menu` resets it. A caller can hear `retry_menu` four times
  before the hand-off (menu: blah, blah, hours, blah, blah). Whether the limit is per step or per
  call isn't stated.
- **What `retries` counts.** It also counts the `retry_verify` said after each wrong PIN, which
  doesn't count toward `max_retries`.
- **Partial keyed PIN.** One or more digits followed by silence is tried as a PIN, so it counts
  as a wrong PIN toward the three that end the call, not as silence. The same goes for spoken
  digit strings that aren't 4 digits long.
- **Spoken PIN formats.** "one-two-three-four" (hyphenated) yields no digits and counts as no
  match. "oh" isn't read as zero, and "twelve thirty-four" isn't read as digits.
- **Spoken menu numbers.** Saying "one" or "press 1" in the menu is no match, because the keys
  are taken from DTMF only.
- **Several intents in one utterance.** The first matching word wins: "talk to a person about
  billing" goes to the agent. Words like "open" ("open an account") map to hours, and negations
  aren't handled ("I don't want to cancel" maps to cancel).
- **What counts as speaking first during detect.** DTMF, fillers ("uh") and low-confidence
  speech all make `amd` "human".
- **No AMD result.** An AMD `unknown` result, or no result within `amd_timeout`, is handled like
  a human with `amd` "unknown".
- **No beep.** When the beep doesn't come within `beep_timeout`, the voicemail is left anyway.
- **Hangup during the voicemail.** A hangup during the voicemail, the transfer notice or a
  pending transfer gives `abandoned`.
- **Timer ties.** An event exactly at a timer's deadline beats the timer. At `end`, timers due at
  or before the end time still fire.
- **Late transfer result.** A transfer result that arrives after `transfer_timeout` is applied to
  the `front_desk` fallback transfer, not to the original one.
- **Confidence boundaries.** Confidence exactly equal to `min_conf` counts as confident, and a
  missing `conf` counts as 1.0.
- **Filler coverage.** "uh huh" (with a space) and "o.k." aren't treated as fillers, so they
  interrupt. Fillers are ignored outright after a prompt too, rather than counting as no match.
- **DTMF as an interrupt.** DTMF counts as an interrupt, although the sentence speaks of talking.
- **Error codes for huge numbers.** A `t` or `conf` that is a very large integer (e.g. 1 followed
  by 400 zeros) is recorded as `bad_json`, although the line parses as JSON. SPEC.md lists the
  codes but doesn't define when each applies.
- **Error-code order.** A line after `end` that is also bad JSON gets `bad_json`, not
  `after_end`. Events after the call has ended, other than a transfer (which gets
  `stray_transfer`), are accepted silently.
- **`summary` details.** With no errors, `summary` prints `errors: none`, and a hangup row has an
  empty detail. The example only shows a log with errors.
