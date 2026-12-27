# Review of call_flow.py against SPEC.md

Scope: only SPEC.md and call_flow.py were read. No code was changed. Every example below was run
against the current module (`run_call` with default parameters unless stated).

The worked example in SPEC.md (the `summary` block) is reproduced exactly: same outcome, counts,
action rows, column layout and error line. A 30,000-case random fuzz of messy logs (bad JSON, bad
fields, out-of-order times, stray events, varied `max_retries` / `leave_voicemail`) raised no
exception, so "never crash" holds for log content.

## Contradictions with SPEC.md (most severe first)

### 1. Speech before the detector answers does not always mean "human"

Spec: "after connect, wait for the answering-machine detector (up to `amd_timeout`; if the person
speaks first, they're human)."

The code drops filler words and low-confidence speech while it waits for the detector, so the call
can then be treated as a machine even though the person spoke first. The spec's carve-out for
"uh" / "ok" / low-confidence speech applies only to interrupting prompts ("the caller can talk over
them, but ... shouldn't interrupt"), and no prompt is playing during detection.

Input:
```
{"t": 0, "type": "connect"}
{"t": 0.5, "type": "user", "text": "hello", "conf": 0.3}
{"t": 1, "type": "amd", "result": "machine"}
{"t": 2, "type": "beep"}
{"t": 30, "type": "end"}
```
Result: `amd` = "machine", `outcome` = "voicemail_left". By the spec the person spoke first, so the
call should be human (`amd` = "human", greeting and PIN flow). The result is the same with
`{"t": 0.5, "type": "user", "text": "uh"}` in place of the low-confidence line.

### 2. Silence after the `hours` prompt hangs up when the spec says to re-prompt

Spec: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

After `hours` the code starts a no-input timer, so it is listening. When that timer runs out it
says `goodbye` and hangs up with `completed`, rather than re-prompting. (SPEC.md never says what the
`anything_else` step does. It only lists the name. The contradiction is with the general silence
rule, which carves out no exception for this step.)

Input:
```
{"t": 0, "type": "connect"}
{"t": 1, "type": "amd", "result": "human"}
{"t": 3.5, "type": "user", "text": "1234"}
{"t": 6, "type": "dtmf", "digit": "3"}
{"t": 30, "type": "end"}
```
Result: actions `hours` at 6.0, `goodbye` at 13.0, hangup at 15.0; `outcome` = "completed",
`retries` = 0. By the spec, silence at 13.0 should produce a re-prompt (`retry_menu`).

### 3. A well-formed line with an oversized number is recorded as `bad_json`

Spec: "record bad lines as `(line_number, code)` with codes `bad_json`, `bad_t`, `bad_type`,
`bad_field`, ..."

If an integer is too large to convert to a float, `math.isfinite` raises `OverflowError`. The
catch-all handler in `run_call` then records the line as `bad_json`, even though the JSON is valid
and the bad value is `t` (which should give `bad_t`) or a field (which should give `bad_field`).
SPEC.md doesn't define the codes. This finding reads them by their names, so it's the mildest of
the three.

Input (line 2 has a 400-digit integer `t`; line 3 has a 400-digit integer `conf`):
```
{"t": 0, "type": "connect"}
{"t": 999...999, "type": "end"}
{"t": 1, "type": "user", "text": "hi", "conf": 999...999}
```
Result: `errors` = `[(2, 'bad_json'), (3, 'bad_json')]`; expected `(2, 'bad_t')` and
`(3, 'bad_field')`. (A float literal such as `1e400` is handled correctly as `bad_t`.)

## Open questions (spec silent)

- **Key presses during detection.** The spec says a person who *speaks* first is human. The code
  treats a `dtmf` press before the detector answers as human too.
- **Empty speech.** A `user` event with `text: ""` and no `conf` counts as real speech in the code.
  It interrupts `greet_verify` (an interrupt is recorded and `retry_verify` is said), and during
  detection it marks the caller as human.
- **AMD `unknown` and AMD timeout.** The spec doesn't say what happens next. The code treats both
  as human, and for the timeout it reports `amd` = "unknown".
- **No beep within `beep_timeout`.** The code leaves the voicemail at the timeout anyway.
- **Hang-up mid-voicemail.** If the caller or machine hangs up during the voicemail flow, the code
  reports `no_answer` (not `voicemail_left`).
- **Wrong PINs versus `max_retries`.** Wrong PINs re-prompt with `retry_verify` and are added to
  `retries`, but they do not count toward the `max_retries` limit. Silences and no-matches have
  their own count. Example: wrong PIN, silence, silence gives three `retry_verify` prompts and the
  call is still in verify. Wrong PINs also re-prompt when `max_retries=0`. The spec doesn't say
  whether a wrong PIN counts as "no match".
- **What counts as a wrong PIN versus no match.** Any speech holding digit words counts as a wrong
  PIN. For example, "oh I forgot" reads "oh" as 0 and becomes a wrong PIN, not a no match.
  "Twelve thirty-four" holds no digits, so it is a no match.
- **`#` after a keyed PIN.** Four keys submit the PIN at once, so a trailing `#` (as in
  "1 2 3 4 #") lands in the menu. There it interrupts `menu` and counts as a no match, which
  re-prompts with `retry_menu`.
- **A PIN parameter that isn't 4 digits.** Keyed entry always submits after 4 keys, so a 5-digit
  `pin` can only be matched by speaking it.
- **Menu vocabulary.** The words that map to each menu choice aren't given in the spec. In the code,
  "close" maps to `hours`, so "close my account" leads to the hours prompt. Speech that names two
  choices counts as no match.
- **`anything_else` replies.** How the code treats yes, no and thanks, and "ok" ignored as filler
  after the prompt, are all the code's own choices.
- **Talking over non-listening prompts.** "The caller can talk over them" gives no rule for
  `transfer_notice`, `goodbye`, `transfer_failed` or `voicemail`. The code ignores input during
  those prompts.
- **Failed fallback when the first target was already `front_desk`.** "Try `front_desk` once"
  doesn't say what to do in this case. The code gives up straight away, with no second try.
- **Retry counting.** The code counts `max_retries` per step and resets the count on reaching the
  menu, on `hours` and on "yes". Repeated hours → yes cycles never hand off.
- **Outcomes and `hung_up_by`.** The mapping for hang-ups during detection, transfer or closing
  prompts, and the `ended_at` / `hung_up_by` values for each ending, are the code's own choices.
- **Events after the call has ended but before `end`.** Examples are user speech after the agent
  hangs up, or a `connect` after a pre-connect hangup. They're silently ignored. After that
  `connect`, later events are logged as `before_connect`.
- **Tie-breaking.** When an event and a timeout land at the same time, the event wins. When an
  event and an agent-scheduled step land at the same time, the step fires first.
- **`summary` column width.** Times of 100 s or more widen the `t` column past 6 characters.
